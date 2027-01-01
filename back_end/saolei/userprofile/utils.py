from datetime import datetime
from enum import StrEnum

from captcha.models import CaptchaStore
from django.core.exceptions import ValidationError
from django.utils import timezone


HIDDEN_NAME = 'hidden'
NAME_FIELDS = {'realname': '_realname', 'firstname': '_firstname', 'lastname': '_lastname'}


class UserLanguage(StrEnum):
    ZH_CN = 'zh-cn'
    EN = 'en'
    ES = 'es'


class EmailNotificationType(StrEnum):
    STAFF_MEDIA_REVIEW = 'staff_media_review'
    STAFF_VIDEO_FROZEN = 'staff_video_frozen'
    STAFF_VIDEO_PLAIN = 'staff_video_plain'
    STAFF_ACCOUNT_LINK_REVIEW = 'staff_account_link_review'
    STAFF_IDENTIFIER_UNSAFE = 'staff_identifier_unsafe'
    USER_MEDIA_VERIFIED = 'user_media_verified'
    USER_MEDIA_REJECTED = 'user_media_rejected'
    USER_VIDEO_FROZEN = 'user_video_frozen'
    USER_VIDEO_UNFROZEN = 'user_video_unfrozen'
    USER_TOURNAMENT_AWARDED = 'user_tournament_awarded'
    USER_PLAYER_VERIFIED = 'user_player_verified'
    USER_ACCOUNT_LINKED = 'user_account_linked'
    STAFF_TOURNAMENT_REVIEW = 'staff_tournament_review'
    STAFF_TOURNAMENT_CANCELLED = 'staff_tournament_cancelled'
    USER_TOURNAMENT_APPROVED = 'user_tournament_approved'
    USER_TOURNAMENT_CANCELLED = 'user_tournament_cancelled'


EMAIL_NOTIFICATION_FLAGS = {
    EmailNotificationType.STAFF_MEDIA_REVIEW: 1,
    EmailNotificationType.STAFF_VIDEO_FROZEN: 2,
    EmailNotificationType.STAFF_VIDEO_PLAIN: 4,
    EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW: 8,
    EmailNotificationType.STAFF_IDENTIFIER_UNSAFE: 16,
    EmailNotificationType.USER_MEDIA_VERIFIED: 32,
    EmailNotificationType.USER_MEDIA_REJECTED: 64,
    EmailNotificationType.USER_VIDEO_FROZEN: 128,
    EmailNotificationType.USER_VIDEO_UNFROZEN: 256,
    EmailNotificationType.USER_TOURNAMENT_AWARDED: 512,
    EmailNotificationType.USER_PLAYER_VERIFIED: 1024,
    EmailNotificationType.USER_ACCOUNT_LINKED: 2048,
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW: 4096,
    EmailNotificationType.STAFF_TOURNAMENT_CANCELLED: 8192,
    EmailNotificationType.USER_TOURNAMENT_APPROVED: 16384,
    EmailNotificationType.USER_TOURNAMENT_CANCELLED: 32768,
}

STAFF_NOTIFICATION_TYPES = frozenset(kind for kind in EmailNotificationType if kind.value.startswith('staff_'))


def has_identity_access(user) -> bool:
    """实名或玩家认证满足其一即具备身份准入，管理身份本身不算准入。"""
    return user.has_realname() or user.verified


def validate_name(value):
    if value.strip() == HIDDEN_NAME:
        raise ValidationError('The name cannot be the reserved value hidden.', code='reserved')


# 验证验证码
def judge_captcha(captchaStr: str, captchaHashkey):
    if captchaStr and captchaHashkey:
        get_captcha = CaptchaStore.objects.filter(
            hashkey=captchaHashkey).first()
        if get_captcha and get_captcha.response == captchaStr.lower():
            # 图形验证码15分钟有效，get_captcha.expiration是过期时间
            if (get_captcha.expiration - timezone.now()).seconds >= 0:
                CaptchaStore.objects.filter(hashkey=captchaHashkey).delete()
                return True
    CaptchaStore.objects.filter(hashkey=captchaHashkey).delete()
    return False


def count_new_avatar_chance(old: datetime, new: datetime):
    return new.year - old.year


def count_new_signature_chance(old: datetime, new: datetime):
    return 12 * (new.year - old.year) + (new.month - old.month)
