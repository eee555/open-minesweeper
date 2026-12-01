"""English source strings for Django gettext; translations live in common/locale."""

from django.utils.translation import gettext_lazy as _

from userprofile.utils import EmailNotificationType

SUBJECTS = {
    EmailNotificationType.STAFF_MEDIA_REVIEW: _('Media awaiting review'),
    EmailNotificationType.STAFF_VIDEO_FROZEN: _('Video frozen'),
    EmailNotificationType.STAFF_VIDEO_PLAIN: _('Video awaiting review'),
    EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW: _('Account link awaiting review'),
    EmailNotificationType.STAFF_IDENTIFIER_UNSAFE: _('New identifier failed automatic review'),
}
LANGUAGE_NAMES = {'zh-cn': _('Simplified Chinese'), 'en': _('English'), 'es': _('Spanish')}
FORMAT_NAMES = {
    'B_v': _('Bilibili video'), 'B_a': _('Bilibili article'),
    'c_p': _('Saolei post'), 'g_r': _('GitHub repository'),
}
PLATFORM_NAMES = {'q': _('QQ'), 'c': _('Saolei.wang'), 'x': _('95 Classic')}
LEVEL_NAMES = {
    'b': _('Beginner'), 'i': _('Intermediate'), 'e': _('Expert'),
    'c8_8_40': _('8×8 / 40 mines'), 'c16_16_100': _('16×16 / 100 mines'),
    'c16_30_150': _('16×30 / 150 mines'), 'c24_30_200': _('24×30 / 200 mines'),
}
MODE_NAMES = {
    '00': _('Standard'), '01': _('UPK'), '04': _('Win7'), '05': _('Speed NG'), '06': _('Strict NG'),
    '07': _('Weak NG'), '08': _('Quasi NG'), '09': _('Strict guessing'), '10': _('Lucky'), '11': _('Recursive Chord'),
}
