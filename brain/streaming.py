"""Incremental streaming session connecting provider chunks to validated command execution."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from executor.command_dispatcher import DispatchResult
from executor.engine import ExecutionEngine


@dataclass
class StreamSession:
    engine: ExecutionEngine
    executed: list[DispatchResult] = field(default_factory=list)

    def run_chunks(self, chunks: Iterable[str]) -> list[DispatchResult]:
        self.executed = self.engine.execute_stream(chunks)
        return self.executed
