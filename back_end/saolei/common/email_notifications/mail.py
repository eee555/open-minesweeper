from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.translation import ngettext, override

from userprofile.utils import EmailNotificationType, STAFF_NOTIFICATION_TYPES
from .messages import INTRODUCTIONS, SUBJECTS
from .services import describe_notification_objects


class NotificationEmail(EmailMultiAlternatives):
    """Plain text and HTML in the recipient's saved language."""

    def __init__(self, notification_type: EmailNotificationType, objects: list, review_path: str, recipient, *, total: int):
        language = recipient.language
        review_url = f'{settings.EMAIL_WEBSITE_URL}/#{review_path}'
        settings_url = f'{settings.EMAIL_WEBSITE_URL}/#/player/{recipient.pk}/settings'
        # Keep the existing API preference while using Django's Chinese locale.
        with override('zh-hans' if language == 'zh-cn' else language):
            title = str(SUBJECTS[notification_type])
            context = {
                'language': language, 'title': title,
                'introduction': str(INTRODUCTIONS.get(notification_type, '')),
                'staff_notification': notification_type in STAFF_NOTIFICATION_TYPES,
                'items': describe_notification_objects(notification_type, objects, settings.EMAIL_WEBSITE_URL),
                'count': total,
                'review_url': review_url, 'settings_url': settings_url, 'more': '',
            }
            shown = len(context['items'])
            if context['count'] > shown:
                context['more'] = ngettext(
                    'Showing the first %(count)d item. Review the remaining items on the website.',
                    'Showing the first %(count)d items. Review the remaining items on the website.',
                    shown,
                ) % {'count': shown}
            body = render_to_string('common/email_notification.txt', context)
            html = render_to_string('common/email_notification.html', context)
        super().__init__(
            subject=title, body=body, from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient.email], headers={'Content-Language': language},
        )
        self.attach_alternative(html, 'text/html')
