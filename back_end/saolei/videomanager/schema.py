from ninja import Field, Schema
from ninja.orm import create_schema

from .models import VideoModel
from .utils import encode_board_bitmap, PARSED_VIDEO_FIELDS

VIDEO_INFO_BATCH_LIMIT = 100
PUBLIC_VIDEO_METADATA_FIELDS = ['id', 'player', 'upload_time', 'state']
VIDEO_METADATA_FIELDS = [*PUBLIC_VIDEO_METADATA_FIELDS, 'ongoing_tournament']


class VideoBoardResolvers(Schema):
    @staticmethod
    def resolve_board(video):
        return encode_board_bitmap(video.board)


VideoBoardOut = create_schema(
    VideoModel, name='VideoBoardOut', fields=['level'],
    custom_fields=[('board', str | None, None)], base_class=VideoBoardResolvers,
)


class ParsedVideoResolvers(VideoBoardResolvers):
    @staticmethod
    def resolve_identifier(video):
        return video.video.identifier

    @staticmethod
    def resolve_tournament_identifier(video):
        return video.video.tournament_identifier


ParsedVideoOut = create_schema(
    VideoModel,
    name='ParsedVideoOut',
    fields=['id', 'ongoing_tournament', *PARSED_VIDEO_FIELDS],
    custom_fields=[('board', str | None, None), ('identifier', str, ''), ('tournament_identifier', list[str], [])],
    base_class=ParsedVideoResolvers,
)
VideoMetadataOut = create_schema(VideoModel, name='VideoMetadataOut', fields=VIDEO_METADATA_FIELDS)
PublicVideoMetadataOut = create_schema(VideoModel, name='PublicVideoMetadataOut', fields=PUBLIC_VIDEO_METADATA_FIELDS)
VideoUpdateOut = create_schema(VideoModel, name='VideoUpdateOut', fields=VIDEO_METADATA_FIELDS, optional_fields=VIDEO_METADATA_FIELDS[1:])


class VideoUpdatesOut(Schema):
    next_since: int
    items: list[VideoUpdateOut]


class VideoLatestUpdatesOut(VideoUpdatesOut):
    since_index: int


VideoBaseOut = create_schema(
    VideoModel,
    fields=[
        'id', 'player',
        'software', 'level', 'mode', 'state',
        'cl', 'ce', 'right_ce', 'flag', 'timems', 'bv',
        'upload_time', 'end_time',
    ],
    custom_fields=[('cl', int | None, None), ('ce', int | None, None)],
)

VideoFullOut = create_schema(
    VideoModel,
    fields=[
        'id', 'player', 'software', 'level', 'mode', 'state',
        'timems', 'bv', 'path', 'flag', 'op', 'isl',
        'board', 'version', 'cpath', 'epath', 'ebspw', 'etpw',
        'upload_time', 'end_time', 'file_size',
        'left', 'right', 'double', 'cl', 'left_ce', 'right_ce', 'double_ce', 'ce',
        'cell0', 'cell1', 'cell2', 'cell3', 'cell4', 'cell5', 'cell6', 'cell7', 'cell8',
    ],
    custom_fields=[
        ('board', str | None, None),
        ('video__identifier', str, Field('', alias='video.identifier')),
        ('cl', int | None, None), ('ce', int | None, None),
    ],
    base_class=VideoBoardResolvers,
)

VideoQueryItemOut = create_schema(
    VideoModel,
    name='VideoQueryItemOut',
    fields=['id', 'upload_time', 'state', 'ongoing_tournament'],
    custom_fields=[('player_id', int, ...), ('player__realname', str, ...)],
)


class VideoQueryOut(Schema):
    videos: list[VideoQueryItemOut]
