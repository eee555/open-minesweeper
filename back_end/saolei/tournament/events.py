"""Business events emitted by tournament settlement tasks."""

from django.dispatch import Signal

tournament_awarded = Signal()
