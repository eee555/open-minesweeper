from django.test import TestCase

from config.text_choices import MS_TextChoices
from msuser.models import UserMS
from userprofile.models import UserProfile
from videomanager.models import ExpandVideoModel, VideoModel
from .cache import ThrpRankingCache
from ..thrp_rkc.cache import ThrpRKCRankingCache


class ThrpTestCase(TestCase):
    ranking_type = ThrpRankingCache

    def setUp(self):
        self.ranking = self.ranking_type()
        for ranking_type in (ThrpRankingCache, ThrpRKCRankingCache):
            ranking = ranking_type()
            ranking.flush()
            self.addCleanup(ranking.flush)
        self.user = self.create_user('eff')

    def create_user(self, name):
        return UserProfile.objects.create_user(username=name, email=f'{name}@example.com', userms=UserMS.objects.create())

    def create_video(self, **kwargs):
        fields = {'player': self.user, 'video': ExpandVideoModel.objects.create(identifier='eff'), 'file': 'videos/eff.evf', 'software': 'e', 'state': MS_TextChoices.State.OFFICIAL, 'level': 'b', 'mode': self.ranking.mode, 'bv': 2, 'timems': 1000, 'left_ce': 2, 'right_ce': 0, 'flag': 0, 'double_ce': 0}
        fields.update(kwargs)
        with self.captureOnCommitCallbacks(execute=True):
            return VideoModel.objects.create(**fields)

    def save_video(self, video, **fields):
        for name, value in fields.items():
            setattr(video, name, value)
        with self.captureOnCommitCallbacks(execute=True):
            video.save(update_fields=fields)

    def record(self, player=None):
        response = self.client.get(f'/api/effranking/{self.ranking.ranking_name}/player/{(player or self.user).id}')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()
