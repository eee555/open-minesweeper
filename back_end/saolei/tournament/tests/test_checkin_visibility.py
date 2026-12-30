from datetime import timedelta

from django.utils import timezone

from config.text_choices import MS_TextChoices
from identifier.models import Identifier
from tournament.models import WeeklyParticipant
from .base import TournamentTestCaseBase


class TestCheckinVisibility(TournamentTestCaseBase):
    def test_historical_uploads_check_in_without_becoming_hidden(self):
        participant = self.create_cached_gsc_participant()
        participant.end_time = timezone.now() - timedelta(minutes=10)
        identifier = Identifier.objects.create(identifier='Player G12345', safe=True)
        participant.arbiter_identifier = identifier
        participant.save(update_fields=['end_time', 'arbiter_identifier'])
        self.tournament_cache.update_participant(participant)
        for software in (MS_TextChoices.Software.EVF, MS_TextChoices.Software.AVF):
            with self.subTest(software=software):
                video = self.create_video(software=software, identifier=identifier.identifier, upload_time=participant.end_time)
                video.refresh_from_db()
                self.assertFalse(video.ongoing_tournament)
                self.assertTrue(self.tournament.videos.filter(pk=video.pk).exists())

    def test_another_active_session_still_hides_a_historical_upload(self):
        ended = self.create_cached_gsc_participant()
        ended.end_time = timezone.now() - timedelta(minutes=10)
        ended.save(update_fields=['end_time'])
        self.tournament_cache.update_participant(ended)
        weekly = self.create_weekly_tournament()
        active = WeeklyParticipant.objects.create(user=self.user, tournament=weekly, start_time=weekly.start_time, end_time=weekly.end_time)
        self.tournament_cache.update_participant(active)
        video = self.create_video(tournament_identifier=[ended.token, active.token], upload_time=ended.end_time)
        video.refresh_from_db()
        self.assertTrue(video.ongoing_tournament)
        self.assertEqual(set(video.tournaments.values_list('id', flat=True)), {self.tournament.id, weekly.id})

    def test_a_reset_registration_no_longer_accepts_historical_uploads(self):
        participant = self.create_cached_gsc_participant()
        upload_time = participant.start_time + timedelta(minutes=1)
        token = participant.token
        with self.captureOnCommitCallbacks(execute=True):
            participant.delete()
        video = self.create_video(tournament_identifier=[token], upload_time=upload_time)
        self.assertFalse(video.ongoing_tournament)
        self.assertFalse(video.tournaments.exists())
