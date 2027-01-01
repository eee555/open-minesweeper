"""Business events emitted by tournament review and settlement."""

from django.dispatch import Signal

tournament_awarded = Signal()
tournament_state_changed = Signal()
