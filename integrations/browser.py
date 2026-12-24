"""SARA v2.5 Browser Automation via Playwright / Chrome CDP (DOM-level, zero visual guessing)."""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from executor.command_parser import CommandRecord

SENSITIVE_FIELD_HINTS = ("password", "passwd", "pwd", "cvv", "card", "secret", "token", "otp")


@dataclass
class BrowserActionResult:
    ok: bool
    action: str
    message: str
    data: dict[str, Any] = field(default_factory=dict)


class BrowserController:
    """Connects to Chrome CDP (127.0.0.1:9222) or managed Playwright context; falls back cleanly if unavailable."""

    def __init__(self, cdp_url: str = "http://127.0.0.1:9222", headless: bool = False) -> None:
        self.cdp_url = cdp_url
        self.headless = headless
        self._pw = None
        self._browser = None
        self._page = None

    @staticmethod
    def playwright_available() -> bool:
        return importlib.util.find_spec("playwright") is not None

    def open_url(self, url: str) -> CommandRecord:
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        return CommandRecord("open", {"url": url})

    def search(self, query: str, engine: str = "google") -> CommandRecord:
        q = quote_plus(query.strip())
        if engine == "youtube":
            return CommandRecord("open", {"url": f"https://www.youtube.com/results?search_query={q}"})
        return CommandRecord("open", {"url": f"https://www.google.com/search?q={q}"})

    def next_tab(self) -> CommandRecord:
        return CommandRecord("hotkey", {"keys": ["CTRL", "TAB"]})

    def close_tab(self) -> CommandRecord:
        return CommandRecord("hotkey", {"keys": ["CTRL", "W"]})

    def _ensure_page(self) -> Any:
        if self._page is not None:
            return self._page
        if not self.playwright_available():
            raise RuntimeError("Playwright is not installed (`pip install playwright && playwright install chromium`).")
        from playwright.sync_api import sync_playwright  # type: ignore
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.connect_over_cdp(self.cdp_url)
            ctx = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
        except Exception:
            self._browser = self._pw.chromium.launch(headless=self.headless)
            ctx = self._browser.new_context(accept_downloads=True)
        self._page = ctx.pages[0] if ctx.pages else ctx.new_page()
        return self._page

    def execute(self, action: str, **kwargs: Any) -> BrowserActionResult:
        act = action.strip().lower()
        # Safety check: never read or log password/payment fields
        if act == "fill_form":
            fields = kwargs.get("fields", {})
            for k in fields:
                if any(h in str(k).lower() for h in SENSITIVE_FIELD_HINTS):
                    return BrowserActionResult(False, act, f"Blocked filling sensitive credential field '{k}' automatically.")

        if not self.playwright_available():
            if act in ("navigate", "search"):
                url = kwargs.get("url") or (
                    f"https://www.google.com/search?q={quote_plus(str(kwargs.get('query', '')))}"
                )
                return BrowserActionResult(
                    False, act,
                    f"Playwright/CDP unavailable; fall back to default browser open({url}).",
                    data={"fallback_url": url},
                )
            return BrowserActionResult(False, act, "Playwright is not installed; install with `pip install playwright`.")

        try:
            page = self._ensure_page()
            if act == "navigate":
                url = str(kwargs["url"])
                if not url.startswith(("http://", "https://")):
                    url = f"https://{url}"
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
                return BrowserActionResult(True, act, f"Navigated to {page.url}", data={"title": page.title(), "url": page.url})
            if act == "search":
                q = quote_plus(str(kwargs["query"]))
                engine = str(kwargs.get("engine", "google")).lower()
                url = f"https://www.youtube.com/results?search_query={q}" if engine == "youtube" else f"https://www.google.com/search?q={q}"
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
                return BrowserActionResult(True, act, f"Searched {engine} for '{kwargs['query']}'", data={"url": page.url})
            if act == "click_selector":
                sel = str(kwargs["selector"])
                page.locator(sel).first.click(timeout=8000)
                return BrowserActionResult(True, act, f"Clicked '{sel}'")
            if act == "fill_form":
                for sel, val in dict(kwargs.get("fields", {})).items():
                    page.locator(str(sel)).first.fill(str(val), timeout=8000)
                return BrowserActionResult(True, act, f"Filled {len(kwargs.get('fields', {}))} form field(s)")
            if act == "extract_page_text":
                txt = page.inner_text("body")[:8000]
                return BrowserActionResult(True, act, "Extracted page text", data={"text": txt, "url": page.url})
            if act == "download_file":
                dest_dir = Path(kwargs.get("dest_dir", Path.home() / "Downloads"))
                dest_dir.mkdir(parents=True, exist_ok=True)
                with page.expect_download(timeout=30000) as dl_info:
                    page.locator(str(kwargs["selector"])).first.click(timeout=8000)
                dl = dl_info.value
                out = dest_dir / dl.suggested_filename
                dl.save_as(str(out))
                return BrowserActionResult(True, act, f"Downloaded to {out}", data={"path": str(out)})
            if act == "switch_tab":
                idx = int(kwargs.get("index", 0))
                pages = page.context.pages
                if 0 <= idx < len(pages):
                    self._page = pages[idx]
                    self._page.bring_to_front()
                    return BrowserActionResult(True, act, f"Switched to tab {idx}")
                return BrowserActionResult(False, act, f"Tab index {idx} out of range")
            if act == "close_tab":
                page.close()
                self._page = None
                return BrowserActionResult(True, act, "Closed active tab")
            if act == "screenshot":
                out = Path(kwargs.get("path", "browser_shot.png"))
                page.screenshot(path=str(out))
                return BrowserActionResult(True, act, f"Saved browser screenshot to {out}", data={"path": str(out)})
            return BrowserActionResult(False, act, f"Unsupported browser action: {act}")
        except Exception as exc:
            return BrowserActionResult(False, act, f"Browser action '{act}' failed: {exc}")

    def close(self) -> None:
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._page = None
        self._browser = None
        self._pw = None
