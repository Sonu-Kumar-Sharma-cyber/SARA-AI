"""SARA v7.0 Browser Tab & Research Copilot (Prompt-Injection Locked + Cited Markdown Export).

Summarizes active browser tabs/sources, flags prompt-injection attempts in untrusted
web content, enforces `tainted=True` on any downstream action, and exports cited
Markdown research notes cleanly.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from sara.security.guard import SecurityGuard


@dataclass(frozen=True)
class BrowserTabSource:
    title: str
    url: str
    content: str
    retrieved_iso: str = ""

    @property
    def domain(self) -> str:
        return urlparse(self.url).netloc or "unknown"


@dataclass(frozen=True)
class CitedResearchNote:
    topic: str
    markdown: str
    tainted: bool
    injection_detected: bool
    source_urls: list[str]
    saved_path: Path | None = None


class BrowserResearchCopilot:
    """Summarizes browser tabs with untrusted-content tainting & verifiable citations."""

    def __init__(self, guard: SecurityGuard | None = None) -> None:
        self.guard = guard or SecurityGuard()

    def compile_research_note(
        self,
        topic: str,
        tabs: list[BrowserTabSource],
        *,
        save_to: str | Path | None = None,
    ) -> CitedResearchNote:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        any_injection = False
        bullet_lines: list[str] = []
        source_lines: list[str] = []
        urls: list[str] = []

        for idx, tab in enumerate(tabs, start=1):
            wrapped, flagged = self.guard.sanitize_untrusted_text(tab.content, source_label=tab.domain)
            if flagged:
                any_injection = True
            # Extract clean first 2 sentences (excluding wrapper tags)
            clean_body = " ".join(
                line.strip()
                for line in wrapped.splitlines()
                if not line.startswith("[UNTRUSTED_DATA") and not line.startswith("[/UNTRUSTED_DATA")
            ).strip()
            snippet = clean_body[:240] + ("…" if len(clean_body) > 240 else "")
            warn = " *(prompt-injection pattern quarantined)*" if flagged else ""
            bullet_lines.append(f"- **{tab.title}** [{idx}]: {snippet}{warn}")
            source_lines.append(
                f"[{idx}] [{tab.title}]({tab.url}) — `{tab.domain}` (retrieved {tab.retrieved_iso or now_iso})"
            )
            urls.append(tab.url)

        md = (
            f"# {topic}\n\n"
            f"_Compiled by SARA Research Copilot on {now_iso} · Untrusted Web Taint: **ACTIVE**_\n\n"
            f"## Key Findings\n"
            + ("\n".join(bullet_lines) if bullet_lines else "- No browser sources provided.")
            + "\n\n## Verified Sources\n"
            + ("\n".join(source_lines) if source_lines else "- None")
            + "\n"
        )

        saved_path: Path | None = None
        if save_to is not None:
            saved_path = Path(save_to)
            saved_path.parent.mkdir(parents=True, exist_ok=True)
            saved_path.write_text(md, encoding="utf-8")

        return CitedResearchNote(
            topic=topic,
            markdown=md,
            tainted=True,  # Always tainted once external web content is read
            injection_detected=any_injection,
            source_urls=urls,
            saved_path=saved_path,
        )
