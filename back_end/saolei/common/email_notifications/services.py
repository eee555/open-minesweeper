from datetime import UTC
from functools import partial

from django.utils.translation import gettext as _

from userprofile.utils import EmailNotificationType
from .messages import FORMAT_NAMES, LANGUAGE_NAMES, LEVEL_NAMES, MODE_NAMES, PLATFORM_NAMES

DISPLAY_LIMIT = 20
USER_FIELDS = ('id', 'username', '_realname', '_firstname', '_lastname', 'verified', 'hide_realname')


def notification_objects(queryset, notification_type):
    """Fetch bounded details with their users once, without replay boards/files."""
    if notification_type == EmailNotificationType.STAFF_MEDIA_REVIEW:
        related = ('user',)
        fields = ('id', 'title', 'format', 'suffix', 'language', 'created_at', 'submitted_at')
        user_path = 'user'
    elif notification_type == EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW:
        related = ('userprofile',)
        fields = ('id', 'platform', 'identifier')
        user_path = 'userprofile'
    elif notification_type == EmailNotificationType.STAFF_IDENTIFIER_UNSAFE:
        related = ('userms__parent',)
        fields = ('id', 'identifier', 'userms__id')
        user_path = 'userms__parent'
    else:
        related = ('player', 'video')
        fields = ('id', 'level', 'mode', 'timems', 'bv', 'software', 'version', 'upload_time', 'video__identifier', 'video__freeze_reason')
        user_path = 'player'
    user_fields = [f'{user_path}__{field}' for field in USER_FIELDS]
    return list(queryset.select_related(*related).only(*fields, *user_fields)[:DISPLAY_LIMIT])


def _append_detail(fields, label, value, url=''):
    if value is not None and value != '':
        fields.append({'label': str(label), 'value': str(value), 'url': url})


def describe_notification_objects(notification_type, objects, website_url):
    """Build the same localized details for plain text and escaped HTML."""
    items = []
    for obj in objects:
        fields = []
        add = partial(_append_detail, fields)
        if notification_type == EmailNotificationType.STAFF_MEDIA_REVIEW:
            user = obj.user
            add(_('Work title'), obj.title or _('No title yet'))
            add(_('Work type'), FORMAT_NAMES.get(obj.format, obj.get_format_display()))
            add(_('Source ID'), obj.suffix)
            add(_('Content language'), LANGUAGE_NAMES.get(obj.language, obj.language) or _('Unknown'))
            add(_('Published at'), obj.created_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            add(_('Submitted at'), obj.submitted_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
        elif notification_type == EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW:
            user = obj.userprofile
            add(_('Platform to link'), PLATFORM_NAMES.get(obj.platform, obj.get_platform_display()))
            add(_('Target account'), obj.identifier)
        elif notification_type == EmailNotificationType.STAFF_IDENTIFIER_UNSAFE:
            user = getattr(obj.userms, 'parent', None) if obj.userms_id else None
            add(_('Identifier text'), obj.identifier)
        else:
            user = obj.player
            add(_('Level'), LEVEL_NAMES.get(obj.level, obj.level))
            add(_('Mode'), MODE_NAMES.get(obj.mode, obj.mode))
            add(_('Time'), f'{obj.timems // 1000}.{obj.timems % 1000:03d} s')
            add(_('3BV'), obj.bv if obj.bv is not None else _('Unknown'))
            add(_('Replay software'), obj.version or obj.get_software_display())
            add(_('Identifier text'), obj.video.identifier)
            add(_('Uploaded at'), obj.upload_time.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S UTC'))
            if notification_type == EmailNotificationType.STAFF_VIDEO_FROZEN:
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
        items.append({'id': obj.pk, 'fields': fields})
    return items
