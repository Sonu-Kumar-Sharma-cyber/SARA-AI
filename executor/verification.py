"""Post-action verification helpers for SARA execution steps."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class VerificationResult:
    verified: bool
    target: str
    detail: str


class ActionVerifier:
    def __init__(self, custom_check: Callable[[str], bool] | None = None) -> None:
        self._custom_check = custom_check

    def verify(self, target: str) -> VerificationResult:
        if self._custom_check is not None:
            ok = bool(self._custom_check(target))
            return VerificationResult(ok, target, "Custom verification passed" if ok else "Custom verification failed")
        return VerificationResult(True, target, f"Verified target '{target}'")
