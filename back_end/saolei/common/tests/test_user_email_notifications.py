from contextlib import ExitStack
from datetime import timedelta
from html import escape
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core import mail
from django.core.cache import cache
from django.db import transaction
from django.test import override_settings, TestCase
from django.utils import timezone
from django.utils.translation import get_language, override

from accountlink.models import AccountLinkQueue
from accountlink.services import save_verified_account_link, verify_account_link
from accountlink.utils import Platform
from config.text_choices import MS_TextChoices, Tournament_TextChoices
from media.models import Media
from media.services import reject_media, verify_media
from media.utils import MediaFormat, MediaStatus
from msuser.models import UserMS
from tournament.gsc import tasks as gsc_tasks
from tournament.minigsc import tasks as minigsc_tasks
from tournament.models import GSCTournament, MiniGSCTournament, TournamentParticipant, WeeklyEffTournament, WeeklyTournament
from tournament.weekly import tasks as weekly_tasks
from tournament.weekly_eff import tasks as weekly_eff_tasks
from userprofile.models import EmailSentQuota, UserProfile, UserVerifyEdge
from userprofile.utils import EMAIL_NOTIFICATION_FLAGS, EmailNotificationType
from userprofile.verification.services import set_user_verified, start_maintenance_session, submit_graph_update, verify_player
from videomanager.models import ExpandVideoModel, VideoModel
from ..email_notifications.mail import NotificationEmail
from ..email_notifications.services import notification_objects
from ..email_notifications.tasks import enqueue_notification, task_send_user_notification


TASK = 'common.email_notifications.tasks.task_send_user_notification'
TEST_CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'user-email'},
    'saolei_website': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'user-email-sessions'},
}
SUBJECTS = {
    'en': ['Your creation was approved', 'Your creation was rejected', 'Your replay was frozen', 'Your replay was unfrozen', 'Your tournament results are available', 'A player verified you', 'Your account was linked successfully'],
    'zh-cn': ['你的作品已通过审核', '你的作品未通过审核', '你的录像已冻结', '你的录像已解冻', '你参加的比赛已公布结果', '有玩家认证了你', '你的账号已关联成功'],
    'es': ['Tu creación ha sido aprobada', 'Tu creación ha sido rechazada', 'Tu repetición ha sido congelada', 'Tu repetición ha sido descongelada', 'Los resultados de tu torneo están disponibles', 'Un jugador te ha verificado', 'Tu cuenta se ha vinculado correctamente'],
}


@override_settings(
    EMAIL_SKIP=False, E2E_TEST=False, RATELIMIT_ENABLE=False, CACHES=TEST_CACHES,
    EMAIL_DAILY_LIMIT=2000, EMAIL_QUOTA_TIME_ZONE='Asia/Shanghai', EMAIL_WEBSITE_URL='https://example.com',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', DEFAULT_FROM_EMAIL='mail@example.com',
)
class UserEmailNotificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = self.user('recipient', email_notification_mask=4095)
        self.other = self.user('other', email_notification_mask=4095)
        self.verifier = self.user('verifier', verified=True)
        for target in ('speedranking.services._sync_video', 'effranking.services._sync_video', 'videomanager.cache.cache'):
            replacement = patch(target)
            replacement.start()
            self.addCleanup(replacement.stop)

    @staticmethod
    def user(username, **kwargs):
        return UserProfile.objects.create_user(username=username, email=f'{username}@example.com', userms=UserMS.objects.create(), **kwargs)

    def media(self, **kwargs):
        return Media.objects.create(user=self.owner, format=MediaFormat.B_V, suffix=f'BV{Media.objects.count()}', title='Work <title> & text', created_at=timezone.now(), **kwargs)

    def video(self, state):
        return VideoModel.objects.create(
            player=self.owner, video=ExpandVideoModel.objects.create(identifier='Player <text>', freeze_reason='Reason <text>'),
            file='notifications/test.evf', state=state, software='e', level='b', bv=4, timems=1234,
        )

    def test_media_results_only_queue_after_commit_and_rollback_discards_them(self):
        approved, rejected, rolled_back = self.media(), self.media(), self.media()
        with patch(TASK) as task, patch('media.services.sync_user_scores'), self.captureOnCommitCallbacks(execute=True):
            with patch('common.email_notifications.tasks.NotificationEmail') as render, patch('common.email_notifications.tasks.send_budgeted_email') as send:
                verify_media(approved.pk, self.verifier.pk)
                reject_media(rejected.pk, self.verifier.pk, 'Missing content')
                with self.assertRaises(ValueError), transaction.atomic():
                    verify_media(rolled_back.pk, self.verifier.pk)
                    raise ValueError('rollback')
                task.enqueue.assert_not_called()
                render.assert_not_called()
                send.assert_not_called()
        self.assertEqual(task.enqueue.call_count, 2)
        task.enqueue.assert_any_call('user_media_verified', [approved.pk])
        task.enqueue.assert_any_call('user_media_rejected', [rejected.pk])
        rolled_back.refresh_from_db()
        self.assertEqual(rolled_back.status, MediaStatus.PENDING)
        self.assertFalse(EmailSentQuota.objects.exists())

    def test_enqueue_failure_does_not_break_successful_moderation(self):
        work = self.media()
        with patch(TASK) as task, self.assertLogs('django.test', level='ERROR'):
            task.enqueue.side_effect = RuntimeError('queue unavailable')
            with self.captureOnCommitCallbacks(execute=True):
                reject_media(work.pk, self.verifier.pk, 'Reason')
        work.refresh_from_db()
        self.assertEqual(work.status, MediaStatus.REJECTED)

    def test_video_freeze_and_unfreeze_only_on_actual_transitions(self):
        with patch(TASK) as task, self.captureOnCommitCallbacks(execute=True):
            video = self.video(MS_TextChoices.State.FROZEN)
            video.save(update_fields=['state'])
            video.state = MS_TextChoices.State.IDENTIFIER
            video.save(update_fields=['state'])
            video.save(update_fields=['version'])
        self.assertEqual(task.enqueue.call_count, 2)
        task.enqueue.assert_any_call('user_video_frozen', [video.pk])
        task.enqueue.assert_any_call('user_video_unfrozen', [video.pk])
        self.assertEqual(task_send_user_notification.call('user_video_frozen', [video.pk]), 0)
        self.assertEqual(task_send_user_notification.call('user_video_unfrozen', [video.pk]), 1)
        self.assertIn('Replay status: Identifier mismatch', mail.outbox[-1].body)
        self.assertNotIn('Freeze reason:', mail.outbox[-1].body)

    def test_manual_and_automatic_account_link_success_are_idempotent(self):
        AccountLinkQueue.objects.create(userprofile=self.owner, platform=Platform.QQ, identifier='123456')
        with patch(TASK) as task, self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(verify_account_link(self.owner.pk, Platform.QQ, '123456', self.verifier.pk)[1])
            self.assertFalse(verify_account_link(self.owner.pk, Platform.QQ, '123456', self.verifier.pk)[1])
            save_verified_account_link(self.owner, Platform.GITHUB, '12345')
            save_verified_account_link(self.owner, Platform.GITHUB, '12345')
        self.assertEqual(task.enqueue.call_count, 2)
        for link in AccountLinkQueue.objects.filter(userprofile=self.owner):
            task.enqueue.assert_any_call('user_account_linked', [link.pk])
        link.verified = False
        link.save(update_fields=['verified'])
        self.assertEqual(task_send_user_notification.call('user_account_linked', [link.pk]), 0)

    def test_each_new_verification_relationship_notifies_even_if_already_verified(self):
        with patch(TASK) as task, self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(verify_player(self.verifier.pk, self.owner.pk)['edge_created'])
            self.assertFalse(verify_player(self.verifier.pk, self.owner.pk)['edge_created'])
            UserProfile.objects.filter(pk=self.other.pk).update(verified=True)
            self.assertTrue(verify_player(self.other.pk, self.owner.pk)['edge_created'])
        self.assertEqual(task.enqueue.call_count, 2)
        task.enqueue.assert_any_call('user_player_verified', [self.owner.pk], verifier_id=self.verifier.pk)
        task.enqueue.assert_any_call('user_player_verified', [self.owner.pk], verifier_id=self.other.pk)
        with patch(TASK) as task, self.captureOnCommitCallbacks(execute=True):
            set_user_verified(self.verifier.pk, self.owner.pk, False)
            set_user_verified(self.verifier.pk, self.owner.pk, True)
        task.enqueue.assert_not_called()

    def test_graph_batch_only_notifies_new_relationships_and_groups_by_verifier(self):
        UserVerifyEdge.objects.create(from_user=self.verifier, to_user=self.owner)
        start_maintenance_session(self.verifier.pk, 60)
        with patch(TASK) as task, self.captureOnCommitCallbacks(execute=True):
            submit_graph_update(self.verifier.pk, {
                'add_edges': [
                    {'from_user_id': self.verifier.pk, 'to_user_id': self.owner.pk},
                    {'from_user_id': self.verifier.pk, 'to_user_id': self.other.pk},
                    {'from_user_id': self.other.pk, 'to_user_id': self.owner.pk},
                ],
            })
        self.assertEqual(task.enqueue.call_count, 2)
        task.enqueue.assert_any_call('user_player_verified', [self.other.pk], verifier_id=self.verifier.pk)
        task.enqueue.assert_any_call('user_player_verified', [self.owner.pk], verifier_id=self.other.pk)

    def test_all_tournament_finish_paths_notify_once_using_base_tournament_id(self):
        cases = [
            (gsc_tasks, GSCTournament, {'order': 900}, '_task_gsc_finish_impl', 'refresh_gsc_scores_and_ranks', 'task_gsc_refresh_best'),
            (minigsc_tasks, MiniGSCTournament, {'order': 901}, '_task_minigsc_finish_impl', 'refresh_minigsc_scores_and_ranks', 'task_minigsc_refresh_best'),
            (weekly_tasks, WeeklyTournament, {'year': 2026, 'week': 49}, '_task_weekly_finish_impl', 'refresh_weekly_scores', 'task_weekly_refresh_best'),
            (weekly_eff_tasks, WeeklyEffTournament, {'year': 2026, 'week': 49}, 'task_weekly_eff_finish', 'refresh_weekly_eff_scores', 'task_weekly_eff_refresh_best'),
        ]
        for module, model, fields, finish_name, refresh_name, best_name in cases:
            with self.subTest(model=model.__name__), ExitStack() as stack:
                tournament = model.objects.create(state=Tournament_TextChoices.State.NORMAL, **fields)
                for name in ('ensure_tournament_users', 'delete_participants_without_videos', 'reveal_videos_for_tournament', 'task_award_tournament', best_name):
                    stack.enter_context(patch.object(module, name))
                stack.enter_context(patch.object(module, refresh_name, return_value={}))
                if hasattr(module, 'refresh_tournament_ranks'):
                    stack.enter_context(patch.object(module, 'refresh_tournament_ranks', return_value=0))
                queued = stack.enter_context(patch(TASK)).enqueue
                finish = getattr(module, finish_name)
                with self.captureOnCommitCallbacks(execute=True):
                    for _ in range(2):
                        if finish_name == 'task_weekly_eff_finish':
                            finish.call(tournament.id)
                        else:
                            finish(tournament.pk)
                queued.assert_called_once_with('user_tournament_awarded', [tournament.id])

    def test_all_user_types_send_only_to_the_owner_in_their_current_language(self):
        approved = self.media(status=MediaStatus.VERIFIED)
        rejected = self.media(status=MediaStatus.REJECTED, reject_reason='Reason <missing> & text')
        frozen, unfrozen = self.video(MS_TextChoices.State.FROZEN), self.video(MS_TextChoices.State.OFFICIAL)
        edge = UserVerifyEdge.objects.create(from_user=self.verifier, to_user=self.owner)
        link = AccountLinkQueue.objects.create(userprofile=self.owner, platform=Platform.GITHUB, identifier='12345', verified=True)
        tournament = GSCTournament.objects.create(order=888, state=Tournament_TextChoices.State.AWARDED, host=self.other)
        TournamentParticipant.objects.create(tournament=tournament, user=self.owner, rank=2)
        sources = [
            ('user_media_verified', [approved.pk], {}, [approved.title, self.owner.username]),
            ('user_media_rejected', [rejected.pk], {}, [rejected.reject_reason]),
            ('user_video_frozen', [frozen.pk], {}, [frozen.video.freeze_reason, frozen.video.identifier, '1.234 s']),
            ('user_video_unfrozen', [unfrozen.pk], {}, [unfrozen.video.identifier, '1.234 s']),
            ('user_tournament_awarded', [tournament.id], {}, [f'/#/tournament/{tournament.id}', '2']),
            ('user_player_verified', [edge.to_user_id], {'verifier_id': self.verifier.pk}, [self.verifier.username, f'/#/player/{self.verifier.pk}']),
            ('user_account_linked', [link.pk], {}, ['GitHub', '12345']),
        ]
        for language, subjects in SUBJECTS.items():
            UserProfile.objects.filter(pk=self.owner.pk).update(language=language)
            for index, (kind, ids, kwargs, details) in enumerate(sources):
                with self.subTest(language=language, kind=kind):
                    self.assertEqual(task_send_user_notification.call(kind, ids, **kwargs), 1)
                    message = mail.outbox[-1]
                    self.assertEqual(message.to, [self.owner.email])
                    self.assertEqual(message.subject, subjects[index])
                    self.assertEqual(message.extra_headers['Content-Language'], language)
                    for content, is_html in ((message.body, False), (message.alternatives[0].content, True)):
                        self.assertNotIn('/#/staff/', content)
                        for detail in [self.owner.username, *details]:
                            self.assertIn(escape(detail) if is_html else detail, content)
        self.assertEqual(EmailSentQuota.objects.get().count, 21)

    def test_tournament_recipients_are_participants_not_host_or_other_subscribers(self):
        now = timezone.now()
        tournament = WeeklyTournament.objects.create(year=2026, week=50, host=self.verifier, state=Tournament_TextChoices.State.AWARDED, start_time=now - timedelta(days=7), end_time=now)
        TournamentParticipant.objects.create(tournament=tournament, user=self.owner, rank=1)
        TournamentParticipant.objects.create(tournament=tournament, user=self.other, rank=None)
        TournamentParticipant.objects.create(tournament=tournament, user=None, rank=2)
        self.assertEqual(task_send_user_notification.call('user_tournament_awarded', [tournament.id]), 2)
        self.assertEqual([message.to for message in mail.outbox], [[self.owner.email], [self.other.email]])
        self.assertIn('Your rank: Not ranked', mail.outbox[-1].body)
        self.assertNotIn('rank_score', mail.outbox[-1].body)
        tournament.state = Tournament_TextChoices.State.CANCELLED
        tournament.save(update_fields=['state'])
        self.assertEqual(task_send_user_notification.call('user_tournament_awarded', [tournament.id]), 0)

    def test_subscription_recipient_state_and_current_resource_state_are_checked(self):
        work = self.media(status=MediaStatus.VERIFIED)
        for updates in ({'email_notification_mask': 0}, {'is_active': False}, {'is_memorial': True, 'is_active': False, 'email': 'memorial@accounts.invalid'}, {'email': ''}, {'email': 'external@accounts.invalid'}):
            with self.subTest(updates=updates):
                UserProfile.objects.filter(pk=self.owner.pk).update(**updates)
                self.assertEqual(task_send_user_notification.call('user_media_verified', [work.pk]), 0)
                UserProfile.objects.filter(pk=self.owner.pk).update(email_notification_mask=4095, is_active=True, is_memorial=False, email=self.owner.email)
        UserProfile.objects.filter(pk=self.owner.pk).update(is_staff=True)
        self.assertEqual(task_send_user_notification.call('user_media_verified', [work.pk]), 1)
        Media.objects.filter(pk=work.pk).update(status=MediaStatus.PENDING)
        self.assertEqual(task_send_user_notification.call('user_media_verified', [work.pk]), 0)
        self.assertEqual(task_send_user_notification.call('staff_media_review', [work.pk]), 0)

    def test_mixed_owners_are_isolated_and_one_delivery_failure_does_not_block_others(self):
        first = self.media(status=MediaStatus.REJECTED, reject_reason='First private reason')
        second = self.media(status=MediaStatus.REJECTED, reject_reason='Second private reason')
        Media.objects.filter(pk=second.pk).update(user=self.other)
        with patch('common.email_notifications.tasks.send_budgeted_email', side_effect=[TimeoutError, 1]) as send, self.assertLogs('common.email_notifications.tasks', level='ERROR'):
            self.assertEqual(task_send_user_notification.call('user_media_rejected', [first.pk, second.pk]), 1)
        self.assertEqual(send.call_count, 2)
        self.assertIn(first.reject_reason, send.call_args_list[0].args[0].body)
        self.assertNotIn(second.reject_reason, send.call_args_list[0].args[0].body)
        self.assertNotIn(first.reject_reason, send.call_args_list[1].args[0].body)

    def test_verifier_privacy_deleted_edge_and_rendering_query_count(self):
        UserProfile.objects.filter(pk=self.verifier.pk).update(verified=True, hide_realname=True, _realname='Private Name')
        edge = UserVerifyEdge.objects.create(from_user=self.verifier, to_user=self.owner)
        kind = EmailNotificationType.USER_PLAYER_VERIFIED
        objects = notification_objects(UserVerifyEdge.objects.filter(pk=edge.pk), kind)
        with self.assertNumQueries(0), override('es'):
            message = NotificationEmail(kind, objects, f'/player/{self.owner.pk}/settings', self.owner, total=1)
            self.assertEqual(get_language(), 'es')
        self.assertIn(self.verifier.username, message.body)
        self.assertNotIn('Private Name', message.body)
        edge.delete()
        self.assertEqual(task_send_user_notification.call(kind.value, [self.owner.pk], verifier_id=self.verifier.pk), 0)

    def test_skip_and_quota_apply_to_user_notifications(self):
        work = self.media(status=MediaStatus.VERIFIED)
        for settings in ({'EMAIL_SKIP': True}, {'E2E_TEST': True}):
            with self.subTest(settings=settings), override_settings(**settings), patch(TASK) as task:
                enqueue_notification(EmailNotificationType.USER_MEDIA_VERIFIED, work.pk)
                self.assertEqual(task_send_user_notification.call('user_media_verified', [work.pk]), 0)
                task.enqueue.assert_not_called()
        EmailSentQuota.objects.create(quota_date=timezone.localdate(timezone=ZoneInfo('Asia/Shanghai')), count=2000)
        self.assertEqual(task_send_user_notification.call('user_media_verified', [work.pk]), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_api_merges_user_bits_preserving_staff_and_high_bits(self):
        mask = (1 << 31) | 31
        UserProfile.objects.filter(pk=self.owner.pk).update(email_notification_mask=mask)
        self.client.force_login(self.owner)
        response = self.client.patch('/api/userprofile/email-notifications', {
            'changes': [{'type': 'user_player_verified', 'enabled': True}],
        }, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['email_notification_mask'], mask | EMAIL_NOTIFICATION_FLAGS[EmailNotificationType.USER_PLAYER_VERIFIED])
