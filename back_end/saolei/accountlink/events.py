"""Business events for actual account-link completions."""

from django.dispatch import Signal

account_linked = Signal()
