import logging

from bilibili_api import sync
from bilibili_api.user import User
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from django_tasks_db.models import DBTaskResult

from config.text_choices import MS_TextChoices
from identifier.models import Identifier
from msuser.models import UserMS
from userprofile.models import UserProfile
from utils.exceptions import ExceptionToResponse
from utils.parser import MSVideoParser
from utils.ranking_lock import ranking_access
from videomanager.models import VideoModel
from videomanager.services import find_identical_video, set_import_upload_time
from videomanager.utils import calculate_original_hash
from .events import account_linked
from .github.services import unlink_github_account
from .models import AccountBilibili, AccountLinkQueue, AccountMinesweeperGames, AccountWorldOfMinesweeper, PLATFORM_CONFIG, VideoMSGames
from .msgames.client import download_replay as download_msgames_replay, fetch_profile as fetch_msgames_profile, fetch_replays as fetch_msgames_replays
from .msgames.utils import upload_date_upper_bound
from .utils import Platform
from .wom.client import fetch_wom_profile

logger = logging.getLogger('accountlink')

SAOLEI_VIDEO_IMPORT_TASK_PATH = 'accountlink.tasks.task_saolei_video_import'
SAOLEI_VIDEO_IMPORT_BULK_TASK_PATH = 'accountlink.tasks.task_saolei_video_import_bulk'


def is_memorial_admin(user, target) -> bool:
    """纪念账号无法登录，管理员或站长可代操作其已关联的账号。"""
    return user.is_authenticated and user.pk != target.pk and (user.is_staff or user.is_superuser) and target.is_memorial


def link_account(platform: Platform, linkid, user: UserProfile):
    model = PLATFORM_CONFIG[platform]['model']
    linkid = model._meta.pk.to_python(linkid)
    account = model.objects.select_for_update().filter(id=linkid).first()
    if not account:
        try:
            with transaction.atomic():
                account = model.objects.create(id=linkid, parent=user)
        except IntegrityError:
            raise ExceptionToResponse('accountlink', 'collision', status_code=409) from None
    else:
        if account.parent_id != user.pk:
            raise ExceptionToResponse('accountlink', 'collision', status_code=409)
        account.parent = user
        account.save(update_fields=['parent'])
    return account


def delete_account(user: UserProfile, platform: Platform):
    if platform == Platform.MINERACER:
        raise ExceptionToResponse('mineracer', 'unlink_not_supported', status_code=409)
    if platform == Platform.CLASSIC:
        raise ExceptionToResponse('classic', 'unlink_not_supported', status_code=409)
    if platform in PLATFORM_CONFIG:
        PLATFORM_CONFIG[platform]['model'].objects.filter(parent=user).delete()


def update_bilibili_account(account: AccountBilibili):
    bili_user = User(uid=account.id)
    try:
        info = sync(bili_user.get_user_info())
        relation = sync(bili_user.get_relation_info())
        overview = sync(bili_user.get_overview_stat())
    except TimeoutError:
        raise ExceptionToResponse(obj='import', category='timeout')
    except Exception:
        raise ExceptionToResponse(obj='import', category='requestexception')

    official = info.get('official', {})
    account.name = info.get('name', '') or ''
    account.face = info.get('face', '') or ''
    account.sign = info.get('sign', '') or ''
    account.level = info.get('level', 0) or 0
    account.following = relation.get('following', 0) or 0
    account.follower = relation.get('follower', 0) or 0
    account.video_count = overview.get('video', 0) or 0
    account.article_count = overview.get('article', 0) or 0
    account.opus_count = overview.get('opus', 0) or 0
    account.official_title = official.get('title', '') or ''
    account.save(update_fields=[
        'name', 'face', 'sign', 'level',
        'following', 'follower',
        'video_count', 'article_count', 'opus_count',
        'official_title',
    ])


def save_verified_account_link(user: UserProfile, platform: Platform, identifier: str):
    """Commit a provider-verified identity, rejecting reassignment and concurrent conflicts."""
    model = PLATFORM_CONFIG[platform]['model']
    try:
        with transaction.atomic():
            UserProfile.objects.select_for_update().get(pk=user.pk)
            collision = AccountLinkQueue.objects.select_for_update().filter(
                platform=platform, identifier=identifier, verified=True,
            ).exclude(userprofile=user).exists()
            account_collision = model.objects.select_for_update().filter(pk=identifier).exclude(parent=user).exists()
            existing_user_account = model.objects.select_for_update().filter(parent=user).exclude(pk=identifier).exists()
            existing_user_link = AccountLinkQueue.objects.select_for_update().filter(
                platform=platform, userprofile=user, verified=True,
            ).exclude(identifier=identifier).exists()
            if collision or account_collision or existing_user_account or existing_user_link:
                raise ExceptionToResponse('accountlink', 'collision', status_code=409)
            account = link_account(platform, identifier, user)
            link, created = AccountLinkQueue.objects.select_for_update().get_or_create(
                platform=platform, userprofile=user,
                defaults={'identifier': identifier, 'verified': True},
            )
            changed = created or not link.verified or link.identifier != identifier
            if not created and changed:
                link.identifier = identifier
                link.verified = True
                link.save(update_fields=['identifier', 'verified'])
            if changed:
                account_linked.send_robust(sender=AccountLinkQueue, instance=link)
            return account
    except IntegrityError:
        raise ExceptionToResponse('accountlink', 'collision', status_code=409) from None


@transaction.atomic
def verify_account_link(user_id: int, platform: str, identifier: str, actor_id: int) -> tuple[UserProfile, bool]:
    user = UserProfile.objects.select_for_update().filter(pk=user_id).first()
    if user is None:
        raise ExceptionToResponse('user', 'not_found', status_code=404)
    if platform == Platform.MINERACER:
        raise ExceptionToResponse('mineracer', 'manual_link_not_supported', status_code=400)
    if platform == Platform.CLASSIC:
        raise ExceptionToResponse('classic', 'manual_link_not_supported', status_code=400)
    if platform == Platform.GITHUB:
        raise ExceptionToResponse('github', 'manual_link_not_supported', status_code=400)
    if platform not in Platform.values:
        raise ExceptionToResponse('platform', 'invalid', status_code=400)
    links = list(AccountLinkQueue.objects.select_for_update().filter(platform=platform, identifier=identifier).order_by('pk'))
    for link in links:
        if link.verified:
            if link.userprofile_id == user.pk:
                return user, False
            raise ExceptionToResponse('accountlink', 'collision', status_code=409)
    link = next((link for link in links if link.userprofile_id == user.pk), None)
    if link is None:
        raise ExceptionToResponse('accountlink', 'not_found', status_code=404)
    link_account(platform, identifier, user)
    link.verified = True
    link.save(update_fields=['verified'])
    account_linked.send_robust(sender=AccountLinkQueue, instance=link)
    return user, True


@transaction.atomic
def unverify_account_link(user_id: int, platform: str, identifier: str):
    user = UserProfile.objects.select_for_update().filter(pk=user_id).first()
    if user is None:
        raise ExceptionToResponse('user', 'not_found', status_code=404)
    if platform == Platform.MINERACER:
        raise ExceptionToResponse('mineracer', 'unlink_not_supported', status_code=409)
    if platform == Platform.CLASSIC:
        raise ExceptionToResponse('classic', 'unlink_not_supported', status_code=409)
    if platform not in Platform.values or not identifier:
        raise ExceptionToResponse('platform', 'invalid', status_code=400)
    link = AccountLinkQueue.objects.select_for_update().filter(userprofile=user, platform=platform, identifier=identifier).first()
    if link is None:
        raise ExceptionToResponse('accountlink', 'not_found', status_code=404)
    if platform == Platform.GITHUB:
        unlink_github_account(user.pk, identifier)
        return
    if link.verified:
        delete_account(user, platform)
    link.delete()


def update_account(platform: Platform, user: UserProfile):
    if platform == Platform.SAOLEI:
        raise ExceptionToResponse('saolei', 'crawling_disabled', status_code=410)
    elif platform == Platform.MSGAMES:
        update_msgames_account(user.account_msgames)
    elif platform == Platform.WOM:
        update_wom_account(user.account_wom)
    elif platform == Platform.BILIBILI:
        update_bilibili_account(user.account_bilibili)
    elif platform == Platform.MINERACER:
        raise ExceptionToResponse('mineracer', 'update_not_supported', status_code=400)
    elif platform == Platform.CLASSIC:
        raise ExceptionToResponse('classic', 'update_not_supported', status_code=400)
    elif platform == Platform.GITHUB:
        raise ExceptionToResponse('github', 'update_not_supported', status_code=400)
    elif platform == Platform.ZHIHU:
        raise ExceptionToResponse('zhihu', 'update_not_supported', status_code=400)


def update_wom_account(account: AccountWorldOfMinesweeper):
    data = fetch_wom_profile(account.id)
    for field, value in data.items():
        setattr(account, field, value)
    account.save(update_fields=[*data, 'update_time'])


def update_msgames_account(account: AccountMinesweeperGames):
    data = fetch_msgames_profile(account.id)
    for field, value in data.items():
        setattr(account, field, value)
    account.save(update_fields=[*data, 'update_time'])


def update_msgames_video_list(account: AccountMinesweeperGames) -> list[int]:
    data = fetch_msgames_replays(account.id)
    new_ids = []
    with transaction.atomic():
        account = AccountMinesweeperGames.objects.select_for_update().get(pk=account.pk)
        for info in data:
            key = info['source_key']
            defaults = {field: value for field, value in info.items() if field != 'source_key'}
            video, created = VideoMSGames.objects.update_or_create(user=account, source_key=key, defaults=defaults)
            if created:
                new_ids.append(video.id)
        account.video_update_time = timezone.now()
        account.save(update_fields=['video_update_time'])
    return new_ids


@ranking_access(operation='accountlink.msgames_import')
def msgames_video_import_one(source: VideoMSGames):
    if source.import_video_id:
        return source.import_video
    if not source.can_import:
        raise ExceptionToResponse('file', 'type', status_code=400)
    data = download_msgames_replay(source.url)
    filename = source.filename.rsplit('.', 1)[0] + '.' + source.filename.rsplit('.', 1)[1].lower()
    file = ContentFile(data, filename)
    original_hash = calculate_original_hash(file)
    with transaction.atomic():
        source = VideoMSGames.objects.select_for_update().select_related('user__parent').get(pk=source.pk)
        if source.import_video_id:
            return source.import_video
        if not source.can_import:
            raise ExceptionToResponse('file', 'type', status_code=400)
        source_time = upload_date_upper_bound(source.upload_date) if source.upload_date else None
        collision = find_identical_video(original_hash)
        if collision is not None:
            set_import_upload_time(collision, source_time)
            source.import_video = collision
            source.save(update_fields=['import_video'])
            return collision
        parser = MSVideoParser(file)
        user = source.user.parent
        if not user.userms_id:
            user.userms = UserMS.objects.create()
            user.save(update_fields=['userms'])
        if parser.state == MS_TextChoices.State.OFFICIAL and not Identifier.verify(parser.identifier, user.userms):
            parser.state = MS_TextChoices.State.IDENTIFIER
        video = VideoModel.create_from_parser(parser, user, original_hash=original_hash, upload_time=source_time)
        set_import_upload_time(video, source_time, created=True)
        video.update_redis()
        video.save(update_fields=['upload_time', 'ongoing_tournament'])
        source.import_video = video
        source.save(update_fields=['import_video'])
        return video


def restart_accountlink_task(db_task: DBTaskResult, args: list, kwargs: dict):
    if db_task.task_path in {
        SAOLEI_VIDEO_IMPORT_TASK_PATH, SAOLEI_VIDEO_IMPORT_BULK_TASK_PATH,
        'accountlink.tasks.task_saolei_profile',
    }:
        raise ExceptionToResponse('saolei', 'crawling_disabled', status_code=410)
    return None


def query_account_link_queue_page(
    *, page: int, page_size: int, platform: str = '', verified: bool | None = None, order: str = '',
):
    queue = AccountLinkQueue.objects.all()
    if platform:
        queue = queue.filter(platform=platform)
    if verified is not None:
        queue = queue.filter(verified=verified)
    if order == 'asc':
        queue = queue.order_by('userprofile_id', 'id')
    elif order == 'desc':
        queue = queue.order_by('-userprofile_id', '-id')
    else:
        queue = queue.order_by('id')
    count = queue.count()
    start = (page - 1) * page_size
    return {
        'count': count, 'page': page, 'page_size': page_size,
        'items': list(queue[start:start + page_size]),
    }
