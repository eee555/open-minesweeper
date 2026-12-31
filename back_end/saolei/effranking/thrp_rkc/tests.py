from io import StringIO
from pathlib import Path
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings

from config.text_choices import MS_TextChoices
from identifier.models import Identifier
from identifier.services import bind_identifier
from videomanager.models import VideoModel
from .cache import ThrpRKCRankingCache
from ..cache import cache
from ..thrp.cache import ThrpRankingCache
from ..thrp.test_helpers import ThrpTestCase


@override_settings(RATELIMIT_ENABLE=False)
class ThrpRKCRankingTests(ThrpTestCase):
    ranking_type = ThrpRKCRankingCache

    def test_real_rkc_upload_enters_only_its_ranking_and_freeze_removes_it(self):
        path = Path(__file__).resolve().parents[2] / 'common/test_fixtures/video_upload_ranking/expert_rkc.evf'
        identifier = Identifier.objects.create(identifier='Mao Dun (China)', safe=True)
        bind_identifier(identifier, self.user.userms)
        self.user.realname = 'RKC fixture'
        self.user.save(update_fields=['_realname'])
        self.client.force_login(self.user)
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post('/api/common/uploadvideo', {'file': SimpleUploadedFile(path.name, path.read_bytes())})
            self.assertEqual(response.status_code, 200, response.content)
            video = VideoModel.objects.get(pk=response.json()['data']['id'])
            self.assertEqual((video.mode, video.level, video.state), (MS_TextChoices.Mode.RKC, 'e', MS_TextChoices.State.OFFICIAL))
            self.assertEqual((video.timems, video.bv, video.left_ce, video.right_ce, video.double_ce), (271774, 265, 49, 44, 55))
            self.assertAlmostEqual(video.thrp, 265 / 148)
            record = self.record()
            self.assertEqual(record['e']['video_id'], video.id)
            self.assertAlmostEqual(record['e']['value'], 265 / 148)
            self.assertEqual(record['ranks'], {'b': None, 'i': None, 'e': 1, 'sum': 1})
            response = self.client.get('/api/effranking/thrp_rkc/rank', {'stat': 'e'})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()['players'][0]['e']['video_id'], video.id)
            self.assertIsNone(ThrpRankingCache().get_player(self.user.id)['e'])
            self.assertIsNone(ThrpRankingCache().get_player(self.user.id)['e_nf'])
            self.save_video(video, state=MS_TextChoices.State.FROZEN)
            self.assertEqual(self.record()['ranks'], dict.fromkeys(self.ranking.stats))

    def test_rkc_admission_and_cache_only_api_keep_standard_and_nf_separate(self):
        winner = self.create_video(bv=3)
        for mode in (MS_TextChoices.Mode.STD, MS_TextChoices.Mode.RWC):
            self.create_video(bv=4, mode=mode)
        record = self.record()
        self.assertEqual(record['b']['video_id'], winner.id)
        self.assertEqual(record['ranks'], {'b': 1, 'i': None, 'e': None, 'sum': 1})
        self.assertEqual(set(record), {'player_id', 'b', 'i', 'e', 'ranks'})
        with self.assertNumQueries(0):
            response = self.client.get('/api/effranking/thrp_rkc/rank')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(set(response.json()['players'][0]), {'player_id', 'b', 'i', 'e'})
        self.assertEqual(self.client.get('/api/effranking/thrp_rkc/rank', {'stat': 'e_nf'}).status_code, 422)
        self.assertEqual(ThrpRankingCache().get_player(self.user.id)['b']['value'], 2)

    def test_updates_backfill_and_migrate_between_modes_players_and_levels(self):
        backup = self.create_video()
        holder = self.create_video(bv=3)
        self.save_video(holder, left_ce=1)
        self.assertEqual(self.record()['b']['value'], 3)
        self.save_video(holder, mode=MS_TextChoices.Mode.STD)
        self.assertEqual(self.record()['b']['video_id'], backup.id)
        self.assertEqual(ThrpRankingCache().get_player(self.user.id)['b']['video_id'], holder.id)
        other = self.create_user('rkc-moved')
        self.save_video(holder, mode=MS_TextChoices.Mode.RKC, player=other, level='e')
        self.assertIsNone(ThrpRankingCache().get_player(self.user.id)['b'])
        self.assertEqual(self.record(other)['e']['video_id'], holder.id)
        self.assertIsNone(ThrpRankingCache().get_player(other.id)['e_nf'])
        self.save_video(holder, bv=1, left_ce=2)
        self.assertEqual(self.record(other)['e']['value'], 0.5)
        with self.captureOnCommitCallbacks(execute=True):
            holder.delete()
        self.assertFalse(cache.hexists(self.ranking.detail_key, other.id))
        with patch('effranking.thrp.services.best_candidate') as best:
            nonholder = self.create_video(left_ce=4)
            self.save_video(nonholder, state=MS_TextChoices.State.FROZEN)
        best.assert_not_called()

    def test_admin_repairs_rkc_record_without_selecting_standard_videos(self):
        first = self.create_video()
        self.create_video(mode=MS_TextChoices.Mode.STD, bv=6)
        url = '/api/effranking/thrp_rkc/admin/rebuild_record'
        payload = {'player_id': self.user.id, 'stat': 'b'}
        self.assertEqual(self.client.post(url, payload).status_code, 403)
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)
        VideoModel.objects.filter(pk=first.pk).update(bv=6)
        response = self.client.post(url, payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['b']['video_id'], first.id)
        self.assertEqual(response.json()['b']['value'], 3)
        self.assertEqual(self.client.post(url, {**payload, 'stat': 'e_nf'}).status_code, 422)

    def test_rebuild_selects_rkc_and_preserves_standard_records(self):
        standard = self.create_video(mode=MS_TextChoices.Mode.STD, level='e')
        first = self.create_video()
        self.ranking.flush()
        call_command('rebuild_eff_ranks', ranking_name='thrp_rkc', batch_size=1, stdout=StringIO())
        self.assertEqual(self.record()['b']['video_id'], first.id)
        self.assertEqual(ThrpRankingCache().get_player(self.user.id)['e_nf']['video_ids'], [standard.id])

    def test_news_uses_rkc_fields_and_attaches_only_its_sum(self):
        with patch('effranking.news.emit') as emit:
            video = self.create_video(bv=3)
        payload = next(call.args[2] for call in emit.call_args_list if call.args[2]['field'] == 'thrp_rkc:b')
        self.assertEqual(payload['new']['video_id'], video.id)
        self.assertEqual(payload['sum']['field'], 'thrp_rkc:sum')
        self.assertEqual(payload['sum']['new']['value'], 1.5)
        self.assertEqual(payload['sum']['new']['rank'], 1)
