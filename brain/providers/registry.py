"""Builds and manages configured AI providers from SaraSettings."""
from __future__ import annotations

from config.providers import DEFAULT_PROVIDERS
from config.settings import SaraSettings
from .base import AIProvider, AnthropicProvider, GeminiProvider, OpenAICompatibleProvider


class ProviderRegistry:
    def __init__(self, settings: SaraSettings) -> None:
        self.settings = settings
        self._providers: dict[str, AIProvider] = {}
        self._build_all()

    def _build_all(self) -> None:
        for name, cfg in DEFAULT_PROVIDERS.items():
            key = self.settings.api_keys.get(cfg.env_key, "") if cfg.env_key else ""
            model = self.settings.model if name == self.settings.provider else cfg.default_model
            base_url = self.settings.base_urls.get(name, cfg.base_url) or cfg.base_url
            if name == "gemini":
                self._providers[name] = GeminiProvider(cfg, api_key=key, model=model, timeout_s=self.settings.request_timeout_s)
            elif name == "anthropic":
                self._providers[name] = AnthropicProvider(cfg, api_key=key, model=model, timeout_s=self.settings.request_timeout_s)
            else:
                self._providers[name] = OpenAICompatibleProvider(
                    cfg, api_key=key, model=model, base_url=base_url, timeout_s=self.settings.request_timeout_s
                )

    def get(self, name: str) -> AIProvider:
        key = name.strip().lower()
        if key not in self._providers:
            raise KeyError(f"Unknown provider: {name}")
        return self._providers[key]

    def register(self, name: str, provider: AIProvider) -> None:
        self._providers[name.strip().lower()] = provider

    def available_names(self) -> list[str]:
        return list(self._providers.keys())
