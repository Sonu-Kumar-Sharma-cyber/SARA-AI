"""Multi-provider AI interface with error classification and transparent failover."""
from .base import (
    AIProvider,
    ProviderError,
    AuthError,
    RateLimitError,
    NetworkError,
    ServerOutageError,
    TokenUsage,
    ProviderResponse,
    ScriptedProvider,
)
from .registry import ProviderRegistry
from .failover import FailoverRouter, FailoverEvent

__all__ = [
    "AIProvider",
    "ProviderError",
    "AuthError",
    "RateLimitError",
    "NetworkError",
    "ServerOutageError",
    "TokenUsage",
    "ProviderResponse",
    "ScriptedProvider",
    "ProviderRegistry",
    "FailoverRouter",
    "FailoverEvent",
]
