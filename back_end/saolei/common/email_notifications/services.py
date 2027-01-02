from datetime import UTC
from functools import partial

from django.utils.translation import get_language, gettext as _

from userprofile.utils import EmailNotificationType
from .messages import FORMAT_NAMES, LANGUAGE_NAMES, LEVEL_NAMES, MODE_NAMES, PLATFORM_NAMES, STATE_NAMES

DISPLAY_LIMIT = 20
USER_FIELDS = ('id', 'username', '_realname', '_firstname', '_lastname', 'verified', 'hide_realname')
TOURNAMENT_HOST_NOTIFICATION_TYPES = frozenset({
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW, EmailNotificationType.STAFF_TOURNAMENT_CANCELLED,
    EmailNotificationType.USER_TOURNAMENT_APPROVED, EmailNotificationType.USER_TOURNAMENT_CANCELLED,
})


def notification_objects(queryset, notification_type, *, limit=DISPLAY_LIMIT):
    """Fetch bounded details with their users once, without replay boards/files."""
    if notification_type in TOURNAMENT_HOST_NOTIFICATION_TYPES:
        detailed = queryset.select_subclasses().prefetch_related('host')
        return list(detailed if limit is None else detailed[:limit])
    if notification_type in (EmailNotificationType.STAFF_MEDIA_REVIEW, EmailNotificationType.USER_MEDIA_VERIFIED, EmailNotificationType.USER_MEDIA_REJECTED):
        related = ('user',)
        fields = ('id', 'title', 'format', 'suffix', 'language', 'created_at', 'submitted_at', 'reject_reason')
        user_path = 'user'
    elif notification_type in (EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW, EmailNotificationType.USER_ACCOUNT_LINKED):
        related = ('userprofile',)
        fields = ('id', 'platform', 'identifier')
        user_path = 'userprofile'
    elif notification_type == EmailNotificationType.STAFF_IDENTIFIER_UNSAFE:
        related = ('userms__parent',)
        fields = ('id', 'identifier', 'userms__id')
        user_path = 'userms__parent'
    elif notification_type == EmailNotificationType.USER_PLAYER_VERIFIED:
        related = ('from_user', 'to_user')
        fields = ('id', *(f'from_user__{field}' for field in USER_FIELDS))
        user_path = 'to_user'
    else:
        related = ('player', 'video')
        fields = ('id', 'state', 'level', 'mode', 'timems', 'bv', 'software', 'version', 'upload_time', 'video__identifier', 'video__freeze_reason')
        user_path = 'player'
    user_fields = [f'{user_path}__{field}' for field in USER_FIELDS]
    detailed = queryset.select_related(*related).only(*fields, *user_fields)
    return list(detailed if limit is None else detailed[:limit])


def _append_detail(fields, label, value, url=''):
    if value is not None and value != '':
        fields.append({'label': str(label), 'value': str(value), 'url': url})


def describe_notification_objects(notification_type, objects, website_url):
    """Build the same localized details for plain text and escaped HTML."""
    items = []
    for obj in objects:
        fields = []
        add = partial(_append_detail, fields)
        if notification_type in (EmailNotificationType.STAFF_MEDIA_REVIEW, EmailNotificationType.USER_MEDIA_VERIFIED, EmailNotificationType.USER_MEDIA_REJECTED):
            user = obj.user
            add(_('Creation title'), obj.title or _('No title yet'))
            add(_('Creation type'), FORMAT_NAMES.get(obj.format, obj.get_format_display()))
            add(_('Source ID'), obj.suffix)
            add(_('Content language'), LANGUAGE_NAMES.get(obj.language, obj.language) or _('Unknown'))
            add(_('Published at'), obj.created_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            add(_('Submitted at'), obj.submitted_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            if notification_type == EmailNotificationType.USER_MEDIA_REJECTED:
                add(_('Rejection reason'), obj.reject_reason or _('No reason provided'))
        elif notification_type in (EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW, EmailNotificationType.USER_ACCOUNT_LINKED):
            user = obj.userprofile
            add(_('Platform to link'), PLATFORM_NAMES.get(obj.platform, obj.get_platform_display()))
            add(_('Target account'), obj.identifier)
        elif notification_type == EmailNotificationType.STAFF_IDENTIFIER_UNSAFE:
            user = getattr(obj.userms, 'parent', None) if obj.userms_id else None
            add(_('Identifier text'), obj.identifier)
        elif notification_type == EmailNotificationType.USER_PLAYER_VERIFIED:
            user = obj.to_user
            verifier = obj.from_user
            add(_('Verified by'), f'{verifier.username} (#{verifier.pk})', f'{website_url}/#/player/{verifier.pk}')
            if not verifier.is_name_hidden:
                name = ' / '.join(part for part in (verifier.realname if verifier.has_realname() else '', ' '.join(filter(None, (verifier.firstname, verifier.lastname)))) if part)
                add(_('Verifier public name'), name)
        elif notification_type == EmailNotificationType.USER_TOURNAMENT_AWARDED or notification_type in TOURNAMENT_HOST_NOTIFICATION_TYPES:
            awarded = notification_type == EmailNotificationType.USER_TOURNAMENT_AWARDED
            user = obj.user if awarded else obj.host
            tournament = obj.tournament if awarded else obj
            names = tournament.name
            language = get_language() or 'en'
            name = names.get('zh-cn' if language == 'zh-hans' else language) or names.get(language.split('-')[0]) or names.get('en') or next(iter(names.values()), f'#{tournament.id}')
            add(_('Tournament'), name, f'{website_url}/#/tournament/{tournament.id}')
            if tournament.start_time is not None:
                add(_('Starts at'), tournament.start_time.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            if tournament.end_time is not None:
                add(_('Ends at'), tournament.end_time.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            if awarded:
                add(_('Your rank'), obj.rank if obj.rank is not None else _('Not ranked'))
        else:
            user = obj.player
            add(_('Level'), LEVEL_NAMES.get(obj.level, obj.level))
            add(_('Mode'), MODE_NAMES.get(obj.mode, obj.mode))
            add(_('Replay status'), STATE_NAMES.get(obj.state, obj.state))
            add(_('Time'), f'{obj.timems // 1000}.{obj.timems % 1000:03d} s')
            add(_('3BV'), obj.bv if obj.bv is not None else _('Unknown'))
            add(_('Replay software'), obj.version or obj.get_software_display())
            add(_('Identifier text'), obj.video.identifier)
            add(_('Uploaded at'), obj.upload_time.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            if notification_type in (EmailNotificationType.STAFF_VIDEO_FROZEN, EmailNotificationType.USER_VIDEO_FROZEN):
                add(_('Freeze reason'), obj.video.freeze_reason)
            add(_('View replay'), f'#{obj.pk}', f'{website_url}/#/video/{obj.pk}')
        if user is not None:
            user_fields = [{'label': _('User'), 'value': f'{user.username} (#{user.pk})', 'url': f'{website_url}/#/player/{user.pk}'}]
            if not user.is_name_hidden:
                names = [user.realname] if user.has_realname() else []
                international_name = ' '.join(part for part in (user.firstname, user.lastname) if part)
                if international_name:
                    names.append(international_name)
                if names:
                    user_fields.append({'label': _('Public name'), 'value': ' / '.join(names), 'url': ''})
            fields = user_fields + fields
        items.append({'id': obj.id if notification_type in TOURNAMENT_HOST_NOTIFICATION_TYPES else obj.pk, 'fields': fields})
    return items
