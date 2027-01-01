"""Inline status notifications (no intrusive popup dialogs)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Notification:
    level: str  # info | warning | error | success
    title: str
    message: str
    timestamp: float = field(default_factory=time.time)


class NotificationCenter:
    def __init__(self, max_items: int = 50) -> None:
        self._max_items = max_items
        self._items: list[Notification] = []

    def push(self, level: str, title: str, message: str) -> Notification:
        note = Notification(level=level, title=title, message=message)
        self._items.append(note)
        if len(self._items) > self._max_items:
            self._items = self._items[-self._max_items:]
        return note

    def recent(self, limit: int = 10) -> list[Notification]:
        return list(self._items[-limit:])
