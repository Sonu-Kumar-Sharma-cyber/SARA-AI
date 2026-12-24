"""Top-level streaming command execution engine."""
from __future__ import annotations

from typing import Iterable

from .command_dispatcher import CommandDispatcher, DispatchResult
from .command_parser import StreamingCommandParser


class ExecutionEngine:
    """Consumes streamed text chunks, parses validated JSON commands, and executes incrementally."""

    def __init__(self, dispatcher: CommandDispatcher | None = None) -> None:
        self.dispatcher = dispatcher or CommandDispatcher()
        self.parser = StreamingCommandParser()

    def execute_stream(self, chunks: Iterable[str]) -> list[DispatchResult]:
        results: list[DispatchResult] = []
        self.parser.reset()
        for chunk in chunks:
            if self.dispatcher.cancellation.is_cancelled:
                break
            commands = self.parser.feed(chunk)
            for cmd in commands:
                res = self.dispatcher.dispatch(cmd)
                results.append(res)
                if cmd.command == "done" or self.dispatcher.cancellation.is_cancelled:
                    return results
        return results
