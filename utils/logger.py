"""Safe structured logging that redacts sensitive credentials."""

from __future__ import annotations

import logging
import re
import sys

_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(gsk_[0-9A-Za-z]{20,})"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(
        r"((?:api_key|client_secret|GEMINI_API_KEY|GROQ_API_KEY|AMADEUS_CLIENT_SECRET)\s*[:=]\s*['\"]?)([^'\"\s,&]+)",
        re.IGNORECASE,
    ),
]


def redact_secrets(message: str) -> str:
    """Mask API keys, bearer tokens, and secrets before writing log output."""
    sanitized = str(message)
    sanitized = _SECRET_PATTERNS[0].sub("[REDACTED_API_KEY]", sanitized)
    sanitized = _SECRET_PATTERNS[1].sub("[REDACTED_GROQ_KEY]", sanitized)
    sanitized = _SECRET_PATTERNS[2].sub(r"\1[REDACTED_TOKEN]", sanitized)
    sanitized = _SECRET_PATTERNS[3].sub(r"\1[REDACTED]", sanitized)
    return sanitized


class _RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        raw = super().format(record)
        return redact_secrets(raw)


def get_logger(name: str) -> logging.Logger:
    """Create or return a configured logger that writes to stderr (safe for stdio MCP)."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = _RedactingFormatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
