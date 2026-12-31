from datetime import datetime

from ninja import Schema


class ThrpVideoRecordOut(Schema):
    value: float
    video_id: int
    upload_time: datetime


class ThrpRecordOut(Schema):
    player_id: int
    b: ThrpVideoRecordOut | None
    i: ThrpVideoRecordOut | None
    e: ThrpVideoRecordOut | None
