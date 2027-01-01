from datetime import timedelta
from html import escape
from unittest.mock import patch

from django.core import mail
from django.db import transaction
from django.test import override_settings, TestCase
from django.utils import timezone

from config.text_choices import Tournament_TextChoices
from msuser.models import UserMS
from tournament.models import GeneralTournament, GSCTournament, MiniGSCTournament, Tournament, TournamentParticipant, WeeklyEffTournament, WeeklyTournament
from userprofile.models import UserProfile
from userprofile.utils import EMAIL_NOTIFICATION_FLAGS, EmailNotificationType
from ..email_notifications.mail import NotificationEmail
from ..email_notifications.services import notification_objects
from ..email_notifications.tasks import task_send_staff_notification, task_send_user_notification

STAFF_TASK = 'common.email_notifications.tasks.task_send_staff_notification'
USER_TASK = 'common.email_notifications.tasks.task_send_user_notification'
KINDS = (
    EmailNotificationType.STAFF_TOURNAMENT_REVIEW, EmailNotificationType.STAFF_TOURNAMENT_CANCELLED,
    EmailNotificationType.USER_TOURNAMENT_APPROVED, EmailNotificationType.USER_TOURNAMENT_CANCELLED,
)
SUBJECTS = {
    'en': ['Tournament application awaiting review', 'Tournament cancelled', 'Your tournament was approved', 'Your tournament was cancelled'],
    'zh-cn': ['新比赛申请待审核', '比赛已取消', '你主办的比赛已通过审核', '你主办的比赛已取消'],
    'es': ['Solicitud de torneo pendiente de revisión', 'Torneo cancelado', 'Tu torneo ha sido aprobado', 'Tu torneo ha sido cancelado'],
}


@override_settings(
    EMAIL_SKIP=False, E2E_TEST=False, RATELIMIT_ENABLE=False,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', DEFAULT_FROM_EMAIL='mail@example.com',
    EMAIL_WEBSITE_URL='https://example.com', EMAIL_DAILY_LIMIT=2000,
)
class TournamentEmailNotificationTests(TestCase):
    def setUp(self):
        self.host = self.user('tournament-host', email_notification_mask=16384 | 32768)
        self.other = self.user('other-host', email_notification_mask=16384 | 32768)
        self.staff = self.user('tournament-staff', is_staff=True, email_notification_mask=4096 | 8192)
        replacement = patch('tournament.signals.cache')
        replacement.start()
        self.addCleanup(replacement.stop)
        self.client.force_login(self.staff)

    @staticmethod
    def user(username, **kwargs):
        return UserProfile.objects.create_user(username=username, email=f'{username}@example.com', userms=UserMS.objects.create(), **kwargs)

    def tournament(self, model=GeneralTournament, **kwargs):
        now = timezone.now()
        fields = {'host': self.host, 'start_time': now + timedelta(days=2), 'end_time': now + timedelta(days=3)}
        if model is GeneralTournament:
            fields.update(name={'en': 'Custom <title> & text', 'zh-cn': '中文比赛', 'es': 'Torneo propio'}, description={})
        elif model in (GSCTournament, MiniGSCTournament):
            fields['order'] = 901
            fields['subclass'] = Tournament_TextChoices.Subclass.GSC if model is GSCTournament else Tournament_TextChoices.Subclass.MINIGSC
        else:
            fields.update(year=2027, week=1, subclass=Tournament_TextChoices.Subclass.WEEKLY if model is WeeklyTournament else Tournament_TextChoices.Subclass.WEEKLY_EFF)
        fields.update(kwargs)
        return model.objects.create(**fields)

    def test_new_applications_queue_once_with_parent_ids_and_exclude_preset_creation(self):
        with patch(STAFF_TASK) as task, self.captureOnCommitCallbacks(execute=True):
            applications = [self.tournament(model) for model in (GeneralTournament, GSCTournament, MiniGSCTournament)]
            for tournament in applications:
                tournament.save(update_fields=['weight'])
            self.tournament(WeeklyTournament)
            self.tournament(WeeklyEffTournament)
            task.enqueue.assert_not_called()
        self.assertEqual(task.enqueue.call_count, 3)
        for tournament in applications:
            task.enqueue.assert_any_call('staff_tournament_review', [tournament.id])
        self.assertNotEqual(applications[1].id, applications[1].pk)

    def test_approval_is_only_queued_on_successful_state_changes(self):
        for model in (GeneralTournament, GSCTournament, MiniGSCTournament):
            with self.subTest(model=model):
                tournament = self.tournament(model)
                with patch(USER_TASK) as task, self.captureOnCommitCallbacks(execute=True):
                    for _ in range(2):
                        response = self.client.post('/api/tournament/allow', {'id': tournament.id})
                        self.assertEqual(response.status_code, 200, response.content)
                    task.enqueue.assert_not_called()
                task.enqueue.assert_called_once_with('user_tournament_approved', [tournament.id])

    def test_failed_approval_does_not_notify(self):
        tournament = self.tournament(start_time=None)
        with patch(USER_TASK) as task, self.captureOnCommitCallbacks(execute=True):
            self.client.post('/api/tournament/allow', {'id': tournament.id})
        task.enqueue.assert_not_called()

    def test_cancellation_and_rejection_queue_staff_and_host_only_once(self):
        for rejected in (False, True):
            with self.subTest(rejected=rejected):
                tournament = self.tournament(state=Tournament_TextChoices.State.PENDING if rejected else Tournament_TextChoices.State.NORMAL)
                with patch(STAFF_TASK) as staff_task, patch(USER_TASK) as user_task, self.captureOnCommitCallbacks(execute=True):
                    path = '/api/tournament/validate' if rejected else '/api/tournament/cancel'
                    response = self.client.post(path, {'id': tournament.id, 'valid': False})
                    self.assertEqual(response.status_code, 200 if rejected else 202, response.content)
                    response = self.client.post('/api/tournament/cancel', {'id': tournament.id})
                    self.assertEqual(response.status_code, 409, response.content)
                staff_task.enqueue.assert_called_once_with('staff_tournament_cancelled', [tournament.id])
                user_task.enqueue.assert_called_once_with('user_tournament_cancelled', [tournament.id])

    def test_legacy_weekly_cancellation_also_queues_both_notifications(self):
        tournament = self.tournament(WeeklyTournament, state=Tournament_TextChoices.State.NORMAL)
        with patch(STAFF_TASK) as staff_task, patch(USER_TASK) as user_task, self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/api/tournament/weekly/set', {'id': tournament.id, 'state': Tournament_TextChoices.State.CANCELLED})
        self.assertEqual(response.status_code, 200, response.content)
        staff_task.enqueue.assert_called_once_with('staff_tournament_cancelled', [tournament.id])
        user_task.enqueue.assert_called_once_with('user_tournament_cancelled', [tournament.id])

    def test_rollback_discards_application_and_cancellation_notifications(self):
        tournament = self.tournament(state=Tournament_TextChoices.State.NORMAL)
        with patch(STAFF_TASK) as staff_task, patch(USER_TASK) as user_task, self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(ValueError), transaction.atomic():
                self.tournament()
                response = self.client.post('/api/tournament/cancel', {'id': tournament.id})
                self.assertEqual(response.status_code, 202, response.content)
                raise ValueError('rollback')
        staff_task.enqueue.assert_not_called()
        user_task.enqueue.assert_not_called()
        tournament.refresh_from_db()
        self.assertEqual(tournament.state, Tournament_TextChoices.State.NORMAL)

    def test_workers_select_staff_or_host_and_render_all_three_languages(self):
        tournament = self.tournament()
        TournamentParticipant.objects.create(tournament=tournament, user=self.other)
        states = [Tournament_TextChoices.State.PENDING, Tournament_TextChoices.State.CANCELLED, Tournament_TextChoices.State.NORMAL, Tournament_TextChoices.State.CANCELLED]
        for language, subjects in SUBJECTS.items():
            UserProfile.objects.filter(pk__in=[self.host.pk, self.staff.pk]).update(language=language)
            for index, (kind, state) in enumerate(zip(KINDS, states, strict=True)):
                with self.subTest(language=language, kind=kind):
                    Tournament.objects.filter(pk=tournament.id).update(state=state)
                    worker = task_send_staff_notification if index < 2 else task_send_user_notification
                    recipient = self.staff if index < 2 else self.host
                    self.assertEqual(worker.call(kind.value, [tournament.id]), 1)
                    message = mail.outbox[-1]
                    self.assertEqual(message.to, [recipient.email])
                    self.assertEqual(message.subject, subjects[index])
                    self.assertEqual(message.extra_headers['Content-Language'], language)
                    title = tournament.name['zh-cn' if language == 'zh-cn' else language]
                    self.assertIn(title, message.body)
                    self.assertIn(escape(title), message.alternatives[0].content)
                    self.assertIn(f'/#/tournament/{tournament.id}', message.body)
                    self.assertNotIn(self.other.username, message.body)
                    self.assertNotIn('Your rank', message.body)
                    if index < 2:
                        self.assertIn('/#/staff/tournament', message.body)
                    else:
                        self.assertNotIn('/#/staff/', message.body)

    def test_current_state_subscription_role_and_missing_host_are_rechecked(self):
        tournament = self.tournament()
        UserProfile.objects.filter(pk=self.staff.pk).update(is_staff=False)
        self.assertEqual(task_send_staff_notification.call('staff_tournament_review', [tournament.id]), 0)
        UserProfile.objects.filter(pk=self.staff.pk).update(is_staff=True)
        Tournament.objects.filter(pk=tournament.id).update(state=Tournament_TextChoices.State.NORMAL)
        self.assertEqual(task_send_staff_notification.call('staff_tournament_review', [tournament.id]), 0)
        UserProfile.objects.filter(pk=self.host.pk).update(email_notification_mask=0)
        self.assertEqual(task_send_user_notification.call('user_tournament_approved', [tournament.id]), 0)
        UserProfile.objects.filter(pk=self.host.pk).update(email_notification_mask=EMAIL_NOTIFICATION_FLAGS[EmailNotificationType.USER_TOURNAMENT_APPROVED])
        Tournament.objects.filter(pk=tournament.id).update(state=Tournament_TextChoices.State.CANCELLED)
        self.assertEqual(task_send_user_notification.call('user_tournament_approved', [tournament.id]), 0)
        Tournament.objects.filter(pk=tournament.id).update(host=None)
        self.assertEqual(task_send_user_notification.call('user_tournament_cancelled', [tournament.id]), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_tournament_details_are_batched_and_render_without_queries(self):
        tournaments = [self.tournament(model) for model in (GeneralTournament, GSCTournament, MiniGSCTournament, WeeklyTournament, WeeklyEffTournament)]
        kind = EmailNotificationType.STAFF_TOURNAMENT_CANCELLED
        with self.assertNumQueries(2):
            objects = notification_objects(Tournament.objects.filter(id__in=[tournament.id for tournament in tournaments]).order_by('id'), kind)
        with self.assertNumQueries(0):
            message = NotificationEmail(kind, objects, '/staff/tournament', self.staff, total=len(objects))
        self.assertIn('GSC#901', message.body)
        self.assertIn('MiniGSC#901', message.body)
        self.assertIn(f'#{tournaments[1].id}\n', message.body)
