"""Business events emitted after a successful moderation write."""

from django.dispatch import Signal

media_reviewed = Signal()
