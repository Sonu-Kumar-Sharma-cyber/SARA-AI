"""Conversation and task execution context tracking."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Turn:
    role: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class ConversationContext:
    def __init__(self, max_turns: int = 30) -> None:
        self._max_turns = max_turns
        self.turns: list[Turn] = []

    def add(self, role: str, content: str, **metadata: Any) -> None:
        self.turns.append(Turn(role=role, content=content, metadata=metadata))
        if len(self.turns) > self._max_turns:
            self.turns = self.turns[-self._max_turns:]

    def as_messages(self) -> list[dict[str, str]]:
        return [{"role": t.role, "content": t.content} for t in self.turns]

    def clear(self) -> None:
        self.turns.clear()
