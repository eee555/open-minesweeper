from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from html import escape
from unittest.mock import patch

from django.core import mail
from django.db import transaction
from django.test import override_settings, TestCase
from django.utils import timezone
from django.utils.translation import get_language, override
from django_tasks_db.models import DBTaskResult

from accountlink.models import AccountLinkQueue
from accountlink.utils import Platform
from config.text_choices import MS_TextChoices
from identifier.models import Identifier
from identifier.utils import verify_identifier
from media.models import Media
from media.utils import MediaFormat, MediaStatus
from msuser.models import UserMS
from userprofile.models import EmailSentQuota, UserProfile
from userprofile.utils import EmailNotificationType
from videomanager.models import ExpandVideoModel, VideoModel
from ..email_notifications.mail import NotificationEmail
from ..email_notifications.services import DISPLAY_LIMIT, notification_objects
from ..email_notifications.tasks import enqueue_notification, task_send_staff_notification


TASK = 'common.email_notifications.tasks.task_send_staff_notification'


EXPECTED_EMAIL_TEXT = {
    'zh-cn': {
        'subjects': ['作品待审核', '录像已冻结', '录像需要审核', '账号关联申请待审核', '新标识自动审核未通过'],
        'level': '初级', 'mode': '标准', 'format': 'Bilibili 视频', 'language': '西班牙语', 'objects': '待处理对象',
        'more': '仅展示前 {count} 项，其余请到网站查看。',
    },
    'en': {
        'subjects': ['Creation awaiting review', 'Video frozen', 'Video awaiting review', 'Account link awaiting review', 'New identifier failed automatic review'],
        'level': 'Beginner', 'mode': 'Standard', 'format': 'Bilibili video', 'language': 'Spanish', 'objects': 'Pending objects',
        'more': 'Showing the first {count} items. Review the remaining items on the website.',
    },
    'es': {
        'subjects': ['Creación pendiente de revisión', 'Vídeo congelado', 'Vídeo pendiente de revisión', 'Vinculación de cuenta pendiente de revisión', 'Nuevo identificador rechazado en la revisión automática'],
        'level': 'Principiante', 'mode': 'Estándar', 'format': 'Vídeo de Bilibili', 'language': 'Español', 'objects': 'Objetos pendientes',
        'more': 'Se muestran los primeros {count} elementos. Revisa los restantes en el sitio web.',
    },
}


@contextmanager
def mock_enqueue(**kwargs):
    # Task instances are frozen dataclasses; replace the module binding.
    with patch(TASK) as mocked:
        mocked.enqueue.configure_mock(**kwargs)
        yield mocked.enqueue


@override_settings(
    EMAIL_SKIP=False, E2E_TEST=False, RATELIMIT_ENABLE=False,
    EMAIL_DAILY_LIMIT=2000, EMAIL_QUOTA_TIME_ZONE='UTC', EMAIL_WEBSITE_URL='https://example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', DEFAULT_FROM_EMAIL='mail@example.com',
)
class StaffEmailNotificationTests(TestCase):
    def setUp(self):
        self.owner = self.user('mail-owner')
        self.staff = self.user('mail-staff', is_staff=True, email_notification_mask=31)
        for target in ('speedranking.services._sync_video', 'effranking.services._sync_video', 'videomanager.cache.cache'):
            replacement = patch(target)
            replacement.start()
            self.addCleanup(replacement.stop)

    @staticmethod
    def user(username, **kwargs):
        return UserProfile.objects.create_user(username=username, email=f'{username}@example.com', userms=UserMS.objects.create(), **kwargs)

    def video(self, state):
        return VideoModel.objects.create(
            player=self.owner, video=ExpandVideoModel.objects.create(identifier='mail-video'),
            file='notifications/test.evf', state=state, software='e', level='b', bv=4, timems=1000,
        )

    def media(self):
        return Media.objects.create(user=self.owner, format=MediaFormat.B_V, suffix='mail-work', created_at=timezone.now())

    def test_request_enqueues_without_rendering_reserving_or_sending(self):
        self.client.force_login(self.owner)
        with patch('common.email_notifications.tasks.NotificationEmail') as message, patch('common.email_notifications.tasks.send_budgeted_email') as send:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post('/api/accountlink/create/', {'platform': Platform.QQ, 'identifier': '123456789'})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(DBTaskResult.objects.filter(task_path=TASK).count(), 1)
            message.assert_not_called()
            send.assert_not_called()
            self.assertFalse(EmailSentQuota.objects.exists())

    def test_enqueue_failure_does_not_turn_committed_request_into_error(self):
        self.client.force_login(self.owner)
        with mock_enqueue(side_effect=RuntimeError('queue unavailable')), self.assertLogs('django.test', level='ERROR'):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post('/api/accountlink/create/', {'platform': Platform.QQ, 'identifier': '123456789'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AccountLinkQueue.objects.filter(userprofile=self.owner).exists())

    def test_rollback_discards_notification(self):
        with mock_enqueue() as queued, self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(ValueError), transaction.atomic():
                Identifier.objects.create(identifier='mail-rollback', safe=False)
                raise ValueError('business rollback')
        queued.assert_not_called()
        self.assertFalse(Identifier.objects.filter(identifier='mail-rollback').exists())

    def test_media_and_unsafe_identifier_creation_only(self):
        with mock_enqueue() as queued, self.captureOnCommitCallbacks(execute=True):
            media = self.media()
            identifier = Identifier.objects.create(identifier='mail-unsafe', safe=False)
            identifier.save(update_fields=['safe'])
            media.save(update_fields=['title'])
        self.assertEqual(queued.call_count, 2)
        queued.assert_any_call('staff_media_review', [media.pk])
        queued.assert_any_call('staff_identifier_unsafe', [identifier.pk])

    def test_both_automatic_identifier_entry_points_notify_once(self):
        with mock_enqueue() as queued, patch('identifier.utils.verify_text', return_value=False), patch('identifier.models.verify_text', return_value=False):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertFalse(verify_identifier('mail-first-entry'))
                self.assertFalse(verify_identifier('mail-first-entry'))
                self.assertFalse(Identifier.verify('mail-second-entry', self.owner.userms))
        self.assertEqual(queued.call_count, 2)

    def test_video_creation_and_real_transitions_only(self):
        with mock_enqueue() as queued, self.captureOnCommitCallbacks(execute=True):
            video = self.video(MS_TextChoices.State.PLAIN)
            video.save(update_fields=['version'])
            video.state = MS_TextChoices.State.FROZEN
            video.save(update_fields=['state'])
            video.save(update_fields=['state'])
        self.assertEqual(queued.call_count, 2)
        queued.assert_any_call('staff_video_plain', [video.pk])
        queued.assert_any_call('staff_video_frozen', [video.pk])

    def test_automatic_verified_link_is_not_mailed(self):
        with mock_enqueue() as queued, self.captureOnCommitCallbacks(execute=True):
            AccountLinkQueue.objects.create(userprofile=self.owner, platform=Platform.GITHUB, identifier='123', verified=True)
        queued.assert_not_called()
        with self.captureOnCommitCallbacks(execute=False):
            link = AccountLinkQueue.objects.create(userprofile=self.owner, platform=Platform.QQ, identifier='123')
        link.verified = True
        link.save(update_fields=['verified'])
        with patch('common.email_notifications.tasks.send_budgeted_email') as send:
            self.assertEqual(task_send_staff_notification.call('staff_account_link_review', [link.pk]), 0)
        send.assert_not_called()

    def test_send_time_state_role_and_subscription_are_respected(self):
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        for updates in ({'email_notification_mask': 0}, {'is_staff': False}, {'is_active': False}):
            with self.subTest(updates=updates):
                UserProfile.objects.filter(pk=self.staff.pk).update(**updates)
                self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 0)
                UserProfile.objects.filter(pk=self.staff.pk).update(email_notification_mask=31, is_staff=True, is_active=True)
        Media.objects.filter(pk=media.pk).update(status=MediaStatus.VERIFIED)
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 0)
        self.assertFalse(EmailSentQuota.objects.exists())

    def test_nonstaff_subscription_saved_by_api_does_not_receive_staff_mail(self):
        self.client.force_login(self.owner)
        response = self.client.patch('/api/userprofile/email-notifications', {
            'changes': [{'type': 'staff_media_review', 'enabled': True}],
        }, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['email_notification_mask'], 1)
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 1)
        self.assertEqual([message.to for message in mail.outbox], [[self.staff.email]])

    def test_one_recipient_failure_does_not_block_the_next(self):
        second = self.user('mail-second-staff', is_staff=True, email_notification_mask=31)
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        with patch('common.email_notifications.tasks.send_budgeted_email', side_effect=[TimeoutError, 1]) as send, self.assertLogs('common.email_notifications.tasks', level='ERROR'):
            self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 1)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args.args[0].to, [second.email])

    def test_email_skip_does_not_enqueue_or_send(self):
        with override_settings(EMAIL_SKIP=True), mock_enqueue() as queued:
            enqueue_notification(EmailNotificationType.STAFF_MEDIA_REVIEW, 1)
            self.assertEqual(task_send_staff_notification.call('staff_media_review', [1]), 0)
        queued.assert_not_called()

    def test_worker_uses_each_recipients_current_saved_language(self):
        second = self.user('mail-staff-es', is_staff=True, email_notification_mask=31, language='es')
        third = self.user('mail-staff-en', is_staff=True, email_notification_mask=31)
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.patch('/api/userprofile/email-notifications', {'language': 'zh-cn'}, content_type='application/json').status_code, 200)
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 3)
        self.assertEqual([message.to for message in mail.outbox], [[self.staff.email], [second.email], [third.email]])
        self.assertEqual([message.subject for message in mail.outbox], ['作品待审核', 'Creación pendiente de revisión', 'Creation awaiting review'])
        self.assertEqual(EmailSentQuota.objects.get().count, 3)

    def test_worker_sends_all_five_types_with_localized_details_and_mime(self):
        self.owner.realname = '公开姓名'
        self.owner.firstname = 'Public'
        self.owner.lastname = 'Name'
        self.owner.save(update_fields=['_realname', '_firstname', '_lastname'])
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
            frozen = self.video(MS_TextChoices.State.FROZEN)
            plain = self.video(MS_TextChoices.State.PLAIN)
            link = AccountLinkQueue.objects.create(userprofile=self.owner, platform=Platform.QQ, identifier='123456789')
            identifier = Identifier.objects.create(identifier='<script>标识 & text</script>', safe=False)
        media.title = '作品 <title> & 内容'
        media.language = 'es'
        media.save(update_fields=['title', 'language'])
        frozen.video.freeze_reason = '需要复核 <reason> & details\n第二行'
        frozen.video.save(update_fields=['freeze_reason'])
        sources = {
            EmailNotificationType.STAFF_MEDIA_REVIEW: (media, '/staff/media', [media.title, media.suffix]),
            EmailNotificationType.STAFF_VIDEO_FROZEN: (frozen, '/staff/video-review?state=b', ['1.000 s', 'mail-video', frozen.video.freeze_reason]),
            EmailNotificationType.STAFF_VIDEO_PLAIN: (plain, '/staff/video-review', ['1.000 s', 'mail-video']),
            EmailNotificationType.STAFF_ACCOUNT_LINK_REVIEW: (link, '/staff/accountlink', ['123456789', 'QQ']),
            EmailNotificationType.STAFF_IDENTIFIER_UNSAFE: (identifier, '/staff/identifier', [identifier.identifier]),
        }
        for language, text in EXPECTED_EMAIL_TEXT.items():
            UserProfile.objects.filter(pk=self.staff.pk).update(language=language)
            for index, (kind, (source, review_path, expected_details)) in enumerate(sources.items()):
                with self.subTest(language=language, kind=kind):
                    self.assertEqual(task_send_staff_notification.call(kind.value, [source.pk]), 1)
                    message = mail.outbox[-1]
                    parsed = BytesParser(policy=policy.default).parsebytes(message.message(policy=policy.SMTP).as_bytes())
                    self.assertEqual(parsed.get_content_type(), 'multipart/alternative')
                    self.assertEqual(parsed['Content-Language'], language)
                    self.assertEqual(parsed['Subject'], text['subjects'][index])
                    self.assertEqual(parsed['To'], self.staff.email)
                    self.assertEqual(parsed['From'], 'mail@example.com')
                    self.assertEqual([part.get_content_type() for part in parsed.iter_parts()], ['text/plain', 'text/html'])
                    for part in parsed.iter_parts():
                        body = part.get_content().replace('\r\n', '\n')
                        self.assertIn(text['subjects'][index], body)
                        self.assertIn(f'#{source.pk}', body)
                        self.assertIn(f'/#{review_path}', body)
                        self.assertIn(f'/#/player/{self.staff.pk}/settings', body)
                        details = list(expected_details)
                        if kind != EmailNotificationType.STAFF_IDENTIFIER_UNSAFE:
                            details.extend([self.owner.username, f'#{self.owner.pk}', '公开姓名', 'Public Name', f'/#/player/{self.owner.pk}'])
                        if kind in (EmailNotificationType.STAFF_VIDEO_FROZEN, EmailNotificationType.STAFF_VIDEO_PLAIN):
                            details.extend([text['level'], text['mode'], '3BV', 'evf', f'/#/video/{source.pk}'])
                        if kind == EmailNotificationType.STAFF_MEDIA_REVIEW:
                            details.extend([text['format'], text['language'], 'UTC'])
                        for value in details:
                            expected = escape(value) if part.get_content_type() == 'text/html' else value
                            self.assertIn(expected, body)
                        for other_language, other_text in EXPECTED_EMAIL_TEXT.items():
                            if other_language != language:
                                self.assertNotIn(other_text['subjects'][index], body)
                    self.assertIn(f'lang="{language}"', parsed.get_body(preferencelist=('html',)).get_content())
        self.assertEqual(len(mail.outbox), 15)
        self.assertEqual(EmailSentQuota.objects.get().count, 15)

    def test_worker_reads_current_work_and_user_details(self):
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        Media.objects.filter(pk=media.pk).update(title='Current work title')
        UserProfile.objects.filter(pk=self.owner.pk).update(username='current-owner', _realname='Current Name')
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 1)
        for content in (mail.outbox[0].body, mail.outbox[0].alternatives[0].content):
            self.assertIn('Current work title', content)
            self.assertIn('current-owner', content)
            self.assertIn('Current Name', content)

    def test_hidden_names_are_not_included_in_mail(self):
        UserProfile.objects.filter(pk=self.owner.pk).update(
            _realname='Private Real Name', _firstname='PrivateFirst', _lastname='PrivateLast', verified=True, hide_realname=True,
        )
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 1)
        for content in (mail.outbox[0].body, mail.outbox[0].alternatives[0].content):
            self.assertIn(self.owner.username, content)
            self.assertIn(f'#{self.owner.pk}', content)
            for private_name in ('Private Real Name', 'PrivateFirst', 'PrivateLast'):
                self.assertNotIn(private_name, content)
            self.assertNotIn(self.owner.email, content)

    def test_details_are_bounded_and_do_not_query_per_object_or_recipient(self):
        Identifier.objects.bulk_create([
            Identifier(identifier=f'mail-batch-{index}', userms=self.owner.userms, safe=False) for index in range(DISPLAY_LIMIT + 1)
        ])
        queryset = Identifier.objects.filter(identifier__startswith='mail-batch-').order_by('pk')
        kind = EmailNotificationType.STAFF_IDENTIFIER_UNSAFE
        objects = notification_objects(queryset, kind)
        self.assertEqual(len(objects), DISPLAY_LIMIT)
        omitted = queryset.last()
        with self.assertNumQueries(0):
            for language, text in EXPECTED_EMAIL_TEXT.items():
                self.staff.language = language
                message = NotificationEmail(kind, objects, '/staff/identifier', self.staff, total=DISPLAY_LIMIT + 1)
                for content in (message.body, message.alternatives[0].content):
                    self.assertIn(f'{text["objects"]}: {DISPLAY_LIMIT + 1}', content)
                    self.assertIn(text['more'].format(count=DISPLAY_LIMIT), content)
                    self.assertIn(self.owner.username, content)
                    self.assertIn('mail-batch-0', content)
                    self.assertNotIn(omitted.identifier, content)

    def test_missing_work_title_language_and_video_bv_are_readable(self):
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
            video = self.video(MS_TextChoices.State.PLAIN)
        VideoModel.objects.filter(pk=video.pk).update(bv=None)
        self.assertEqual(task_send_staff_notification.call('staff_media_review', [media.pk]), 1)
        self.assertEqual(task_send_staff_notification.call('staff_video_plain', [video.pk]), 1)
        self.assertIn('Creation title: No title yet', mail.outbox[0].body)
        self.assertIn('Content language: Unknown', mail.outbox[0].body)
        self.assertIn('3BV: Unknown', mail.outbox[1].body)

    def test_rendering_keeps_recipient_language_and_restores_caller_on_success_or_error(self):
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        objects = notification_objects(Media.objects.filter(pk=media.pk), EmailNotificationType.STAFF_MEDIA_REVIEW)
        self.staff.language = 'zh-cn'
        with override('es'):
            message = NotificationEmail(EmailNotificationType.STAFF_MEDIA_REVIEW, objects, '/staff/media', self.staff, total=1)
            self.assertEqual(get_language(), 'es')
            with patch('common.email_notifications.mail.render_to_string', side_effect=ValueError('template failed')):
                with self.assertRaises(ValueError):
                    NotificationEmail(EmailNotificationType.STAFF_MEDIA_REVIEW, objects, '/staff/media', self.staff, total=1)
            self.assertEqual(get_language(), 'es')
        with override('en'):
            parsed = BytesParser(policy=policy.default).parsebytes(message.message().as_bytes())
            self.assertEqual(parsed['Subject'], '作品待审核')
            self.assertIn('作品标题: 暂无标题', parsed.get_body(preferencelist=('plain',)).get_content())
            self.assertIn('作品标题', parsed.get_body(preferencelist=('html',)).get_content())

    def test_spanish_truncation_uses_native_singular_form(self):
        with self.captureOnCommitCallbacks(execute=False):
            media = self.media()
        objects = notification_objects(Media.objects.filter(pk=media.pk), EmailNotificationType.STAFF_MEDIA_REVIEW)
        self.staff.language = 'es'
        message = NotificationEmail(EmailNotificationType.STAFF_MEDIA_REVIEW, objects, '/staff/media', self.staff, total=2)
        self.assertIn('Se muestra el primer 1 elemento.', message.body)
        self.assertNotIn('Se muestran los primeros', message.body)
