"""Secret-redacting structured logging for SARA."""
from __future__ import annotations

import logging
import re
from pathlib import Path

_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(sk-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(sk-ant-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(sk-or-v1-[0-9A-Za-z]{16,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z\-_.=]{16,})", re.IGNORECASE),
    re.compile(r"((?:api[_-]?key|token|password|secret)\s*[=:]\s*['\"]?)([^\s'\",;]{6,})", re.IGNORECASE),
]


def redact_text(text: str) -> str:
    """Redact API keys, bearer tokens, and passwords from log output."""
    result = str(text)
    for pat in _SECRET_PATTERNS:
        if pat.groups == 2:
            result = pat.sub(r"\1[REDACTED]", result)
        else:
            result = pat.sub("[REDACTED]", result)
    return result


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(redact_text(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def get_logger(name: str = "sara", log_file: Path | None = None, level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(getattr(logging, level.upper(), logging.INFO))
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        sh.addFilter(RedactingFilter())
        logger.addHandler(sh)
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setFormatter(fmt)
            fh.addFilter(RedactingFilter())
            logger.addHandler(fh)
    return logger
