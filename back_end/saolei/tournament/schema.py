from typing import Any

from django.utils import timezone
from ninja import Field, Schema
from ninja.orm import create_schema

from .models import Tournament, TournamentParticipant


class ParticipantOutBase(Schema):
    @staticmethod
    def resolve_user_id(obj) -> int:
        return obj.user_id or 0

    @staticmethod
    def resolve_token(obj) -> str:
        return obj.token if obj.start_time <= timezone.now() else ''

    @staticmethod
    def resolve_display_name(obj) -> str:
        return obj.display_name or ''


TournamentOut = create_schema(
    Tournament,
    fields=['id', 'start_time', 'end_time', 'state', 'subclass', 'weight'],
    custom_fields=[('host_id', int | None, None), ('data', Any, {}), ('allow_arbiter', bool, ...), ('live_update', bool, ...)],
)

TournamentParticipantOut = create_schema(
    TournamentParticipant,
    fields=['id', 'token', 'start_time', 'end_time', 'display_name'],
    custom_fields=[
        ('user_id', int, 0), ('tournament_id', int, 0), ('has_videos', bool, False), ('display_name', str, ''),
        ('arbiter_identifier__identifier', str | None, Field(None, alias='arbiter_identifier.identifier')),
    ],
    base_class=ParticipantOutBase,
)
