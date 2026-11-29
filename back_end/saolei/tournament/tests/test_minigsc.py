from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command

from config.text_choices import Tournament_TextChoices
from config.tournaments import MiniGSC_Defaults
from identifier.models import Identifier
from tournament.cache import cache, TOURNAMENT_USER_CACHE_KEYS, TournamentCache
from tournament.minigsc.services import refresh_minigsc_scores
from tournament.minigsc.utils import minigsc_encode_best
from tournament.models import MiniGSCParticipant, MiniGSCTournament
from tournament.services import award_tournament_rank_scores, ensure_tournament_users
from .base import (
    MAX_TOURNAMENT_BEST,
    MS_TextChoices,
    timezone,
    Tournament,
    TournamentTestCaseBase,
    TournamentUser,
    VideoModel,
)


class TestMiniGSC(TournamentTestCaseBase):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.mini = MiniGSCTournament.objects.create(
            order=1,
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=1),
            state=Tournament_TextChoices.State.PENDING,
            weight=300,
        )
        update_fields = self.mini.validate()
        self.mini.save(update_fields=update_fields)
        self.mini_cache = TournamentCache()
        self.mini_cache.update_tournament(self.mini)
        self.addCleanup(lambda: self.mini_cache.remove_minigsc_publicize(self.mini.id))

    def _create_participant(self, user=None):
        return MiniGSCParticipant.objects.create(
            user=user or self.user,
            tournament=self.mini,
            token=self.mini.token,
            start_time=self.mini.start_time,
            end_time=self.mini.end_time,
        )

    def test_token_format_and_subclass(self):
        self.assertRegex(self.mini._token, r'^k\d{4}$')
        self.assertEqual(self.mini.subclass, Tournament_TextChoices.Subclass.MINIGSC)
        self.assertEqual(self.mini.weight, 300)
        parent = Tournament.objects.get(id=self.mini.id)
        self.assertIsInstance(parent.select_subclass(), MiniGSCTournament)

    def test_refresh_scores_uses_10_5_3(self):
        self._create_participant()
        beginner_times = [1000 + index * 100 for index in range(11)]
        intermediate_times = [10000 + index * 1000 for index in range(6)]
        expert_times = [40000 + index * 10000 for index in range(4)]
        videos = []
        for level, bv, times in [
            (MS_TextChoices.Level.BEGINNER, MiniGSC_Defaults.B_BV_MIN, beginner_times),
            (MS_TextChoices.Level.INTERMEDIATE, MiniGSC_Defaults.I_BV_MIN, intermediate_times),
            (MS_TextChoices.Level.EXPERT, MiniGSC_Defaults.E_BV_MIN, expert_times),
        ]:
            for timems in times:
                videos.append(self.create_video(level=level, timems=timems, bv=bv))
        self.mini.videos.add(*videos)

        refresh_minigsc_scores(self.mini)

        participant = MiniGSCParticipant.objects.get(tournament=self.mini, user=self.user)
        self.assertEqual(participant.bt10th, beginner_times[9])
        self.assertEqual(participant.bt10sum, sum(beginner_times[:10]))
        self.assertEqual(participant.it5th, intermediate_times[4])
        self.assertEqual(participant.it5sum, sum(intermediate_times[:5]))
        self.assertEqual(participant.et3th, expert_times[2])
        self.assertEqual(participant.et3sum, sum(expert_times[:3]))
        self.assertEqual(participant.t18, sum(beginner_times[:10]) + sum(intermediate_times[:5]) + sum(expert_times[:3]))
        self.assertEqual(participant.bt_videos, [[video.pk, timems] for video, timems in zip(videos[:10], beginner_times[:10])])
        self.assertEqual(participant.it_videos, [[video.pk, timems] for video, timems in zip(videos[11:16], intermediate_times[:5])])
        self.assertEqual(participant.et_videos, [[video.pk, timems] for video, timems in zip(videos[17:20], expert_times[:3])])

    def test_results_api_returns_18_ids_and_scores_without_sums(self):
        participant = self._create_participant()
        participant.bt_videos = [[1, 1000 + index] for index in range(10)]
        participant.it_videos = [[2, 2000 + index] for index in range(5)]
        participant.et_videos = [[3, 3000 + index] for index in range(3)]
        participant.save(update_fields=['bt_videos', 'it_videos', 'et_videos'])
        identifier = Identifier.objects.create(identifier='anonymous-identifier', safe=True)
        anonymous_participant = MiniGSCParticipant.objects.create(
            user=None,
            tournament=self.mini,
            token=self.mini.token,
            arbiter_identifier=identifier,
            start_time=self.mini.start_time,
            end_time=self.mini.end_time,
        )
        self.mini.state = Tournament_TextChoices.State.AWARDED
        self.mini.save(update_fields=['state'])

        response = self.client.get('/api/tournament/minigsc/results', {'tournament_id': self.mini.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)
        results = {result['user_id']: result for result in response.json()}
        result = results[self.user.id]
        self.assertEqual(result['id'], participant.id)
        self.assertEqual(result['user_id'], self.user.id)
        self.assertEqual(result['arbiter_identifier'], None)
        self.assertEqual(result['bt_videos'], participant.bt_videos)
        self.assertEqual(result['it_videos'], participant.it_videos)
        self.assertEqual(result['et_videos'], participant.et_videos)
        self.assertNotIn('bt10sum', result)
        self.assertNotIn('t18', result)
        self.assertEqual(results[0]['id'], anonymous_participant.id)
        self.assertEqual(results[0]['arbiter_identifier'], identifier.identifier)
        self.assertEqual(results[0]['user_id'], 0)

    def test_publicize_flag_is_redis_only_and_public(self):
        participant = self._create_participant()
        self.mini_cache.update_participant(participant)
        self.client.force_login(self.user)

        response = self.client.post('/api/tournament/minigsc/participant/publicize', {
            'tournament_id': self.mini.id,
            'publicize_result': True,
        })
        self.assertEqual(response.status_code, 200)

        public_response = self.client.get('/api/tournament/minigsc/publicize', {
            'tournament_id': self.mini.id,
        })
        self.assertEqual(public_response.status_code, 200)
        self.assertEqual(public_response.json(), [{'user_id': self.user.id, 'publicize_result': True}])
        self.assertFalse(hasattr(MiniGSCParticipant, 'publicize_result'))

    def test_videos_api_requires_host_and_uses_time_cursor(self):
        host = self.create_user('mini_host')
        old_video = self.create_video()
        recent_video = self.create_video()
        self.mini.videos.add(old_video, recent_video)
        VideoModel.objects.filter(pk=old_video.pk).update(upload_time=timezone.now() - timedelta(hours=2))
        VideoModel.objects.filter(pk=recent_video.pk).update(original_hash='a' * 24)
        params = {
            'tournament_id': self.mini.id,
            'since': (timezone.now() - timedelta(hours=1)).isoformat(),
        }

        self.assertEqual(self.client.get('/api/tournament/minigsc/videos', params).status_code, 403)

        self.client.force_login(host)
        with patch.object(MiniGSC_Defaults, 'HOST_ID', host.id):
            response = self.client.get('/api/tournament/minigsc/videos', params)
        self.assertEqual(response.status_code, 200)
        videos = response.json()
        video_ids = [item['id'] for item in videos]
        self.assertIn(recent_video.pk, video_ids)
        self.assertNotIn(old_video.pk, video_ids)
        self.assertEqual(videos[0]['original_hash'], 'a' * 24)

    def test_award_uses_independent_score_fields(self):
        self._create_participant()
        MiniGSCParticipant.objects.filter(tournament=self.mini, user=self.user).update(rank=1)
        ensure_tournament_users(self.mini)
        award_tournament_rank_scores(self.mini)

        tournament_user = TournamentUser.objects.get(user=self.user)
        self.assertEqual(tournament_user.minigsc_total, 300)
        self.assertEqual(tournament_user.gsc_total, 0)
        self.assertEqual(tournament_user.minigsc_best, MAX_TOURNAMENT_BEST)

    def test_refresh_user_stats_repairs_minigsc_best(self):
        self._create_participant()
        refresh_minigsc_scores(self.mini)
        participant = MiniGSCParticipant.objects.get(tournament=self.mini, user=self.user)
        self.mini.state = Tournament_TextChoices.State.AWARDED
        self.mini.save(update_fields=['state'])

        tournament_user = TournamentUser.objects.get(user=self.user)
        tournament_user.minigsc_best = 0
        tournament_user.save(update_fields=['minigsc_best'])
        cache.zadd(TOURNAMENT_USER_CACHE_KEYS['minigsc_best'], {tournament_user.user_id: 0})

        call_command('refresh_tournament_user_stats', stdout=StringIO())

        expected = minigsc_encode_best(participant.t18, self.mini.order)
        tournament_user.refresh_from_db()
        self.assertEqual(tournament_user.minigsc_best, expected)
        self.assertEqual(cache.zscore(TOURNAMENT_USER_CACHE_KEYS['minigsc_best'], tournament_user.user_id), expected)
