"""Shared user-facing errors, kept separate to avoid import cycles."""


class AIUnavailable(RuntimeError):
    """Safe Telegram message; logs contain a matching diagnostic reference."""
