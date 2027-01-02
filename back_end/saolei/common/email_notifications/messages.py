"""English source strings for Django gettext; translations live in common/locale."""

from django.utils.translation import gettext_lazy as _

from userprofile.utils import EmailNotificationType

SUBJECTS = {
    EmailNotificationType.STAFF_MEDIA_REVIEW: _('Creation awaiting review'),
    EmailNotificationType.STAFF_VIDEO_FROZEN: _('Video frozen'),
    EmailNotificationType.STAFF_VIDEO_PLAIN: _('Video awaiting review'),
    EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW: _('Account link awaiting review'),
    EmailNotificationType.STAFF_IDENTIFIER_UNSAFE: _('New identifier failed automatic review'),
    EmailNotificationType.USER_MEDIA_VERIFIED: _('Your creation was approved'),
    EmailNotificationType.USER_MEDIA_REJECTED: _('Your creation was rejected'),
    EmailNotificationType.USER_VIDEO_FROZEN: _('Your replay was frozen'),
    EmailNotificationType.USER_VIDEO_UNFROZEN: _('Your replay was unfrozen'),
    EmailNotificationType.USER_TOURNAMENT_AWARDED: _('Your tournament results are available'),
    EmailNotificationType.USER_PLAYER_VERIFIED: _('A player verified you'),
    EmailNotificationType.USER_ACCOUNT_LINKED: _('Your account was linked successfully'),
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW: _('Tournament application awaiting review'),
    EmailNotificationType.STAFF_TOURNAMENT_CANCELLED: _('Tournament cancelled'),
    EmailNotificationType.USER_TOURNAMENT_APPROVED: _('Your tournament was approved'),
    EmailNotificationType.USER_TOURNAMENT_CANCELLED: _('Your tournament was cancelled'),
}
INTRODUCTIONS = {
    EmailNotificationType.USER_MEDIA_VERIFIED: _('Your submitted creation passed review and is now displayed on the website.'),
    EmailNotificationType.USER_MEDIA_REJECTED: _('Your submitted creation did not pass review. See the reason below.'),
    EmailNotificationType.USER_VIDEO_FROZEN: _('Your replay was frozen. See its details and the freeze reason below.'),
    EmailNotificationType.USER_VIDEO_UNFROZEN: _('Your replay is no longer frozen. Its current review status is shown below.'),
    EmailNotificationType.USER_TOURNAMENT_AWARDED: _('Results for a tournament you participated in are now available. Visit the tournament page for details.'),
    EmailNotificationType.USER_PLAYER_VERIFIED: _('A player has confirmed your identity. See their details below.'),
    EmailNotificationType.USER_ACCOUNT_LINKED: _('The following external account has been linked to your website account.'),
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW: _('A new tournament application is awaiting review. Visit tournament management to review it.'),
    EmailNotificationType.STAFF_TOURNAMENT_CANCELLED: _('The following tournament was cancelled. Visit tournament management for details.'),
    EmailNotificationType.USER_TOURNAMENT_APPROVED: _('Your tournament application passed review. Visit the tournament page for details.'),
    EmailNotificationType.USER_TOURNAMENT_CANCELLED: _('The tournament you host was cancelled. Visit the tournament page for details.'),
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
STATE_NAMES = {
    'a': _('Awaiting review'), 'b': _('Frozen'), 'c': _('Approved'), 'd': _('Identifier mismatch'), 'e': _('Reviewed by an external website'),
}
