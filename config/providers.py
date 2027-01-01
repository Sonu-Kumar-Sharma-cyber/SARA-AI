"""Provider metadata, capabilities, and default endpoints."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    display_name: str
    default_model: str
    env_key: str | None
    base_url: str
    supports_vision: bool = True
    supports_tools: bool = True
    supports_streaming: bool = True
    is_local: bool = False
    models: tuple[str, ...] = field(default_factory=tuple)


DEFAULT_PROVIDERS: dict[str, ProviderConfig] = {
    "gemini": ProviderConfig(
        name="gemini",
        display_name="Google Gemini",
        default_model="gemini-2.5-flash",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"),
    ),
    "openai": ProviderConfig(
        name="openai",
        display_name="OpenAI",
        default_model="gpt-4o",
        env_key="OPENAI_API_KEY",
        base_url="https://api.openai.com/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        models=("gpt-4o", "gpt-4o-mini", "gpt-4.1"),
    ),
    "anthropic": ProviderConfig(
        name="anthropic",
        display_name="Anthropic Claude",
        default_model="claude-3-7-sonnet-latest",
        env_key="ANTHROPIC_API_KEY",
        base_url="https://api.anthropic.com/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        models=("claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"),
    ),
    "deepseek": ProviderConfig(
        name="deepseek",
        display_name="DeepSeek",
        default_model="deepseek-chat",
        env_key="DEEPSEEK_API_KEY",
        base_url="https://api.deepseek.com/v1",
        supports_vision=False,
        supports_tools=True,
        supports_streaming=True,
        models=("deepseek-chat", "deepseek-reasoner"),
    ),
    "openrouter": ProviderConfig(
        name="openrouter",
        display_name="OpenRouter",
        default_model="google/gemini-2.5-flash",
        env_key="OPENROUTER_API_KEY",
        base_url="https://openrouter.ai/api/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        models=("google/gemini-2.5-flash", "openai/gpt-4o", "anthropic/claude-3.7-sonnet"),
    ),
    "ollama": ProviderConfig(
        name="ollama",
        display_name="Ollama (Local)",
        default_model="llama3.2-vision",
        env_key=None,
        base_url="http://127.0.0.1:11434/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        is_local=True,
        models=("llama3.2-vision", "qwen2.5vl", "llama3.1"),
    ),
    "lmstudio": ProviderConfig(
        name="lmstudio",
        display_name="LM Studio (Local)",
        default_model="local-model",
        env_key=None,
        base_url="http://127.0.0.1:1234/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        is_local=True,
        models=("local-model",),
    ),
    "openai_compatible": ProviderConfig(
        name="openai_compatible",
        display_name="OpenAI-Compatible Endpoint",
        default_model="default",
        env_key="OPENAI_COMPATIBLE_API_KEY",
        base_url="http://127.0.0.1:8000/v1",
        supports_vision=True,
        supports_tools=True,
        supports_streaming=True,
        is_local=False,
        models=("default",),
    ),
}
