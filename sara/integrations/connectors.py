"""SARA v6.0 Direct App Connectors (GitHub, Gmail, Google Calendar, Notion).

All connectors authenticate exclusively via environment variables / OS Credential
Manager (zero hardcoded tokens) and support an injectable HTTP transport so they
are fast, lightweight (stdlib urllib), and 100% unit-testable offline.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


HttpTransport = Callable[[str, str, dict[str, str], dict[str, Any] | None], dict[str, Any]]


def _default_http_json(
    method: str,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return {}
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"items": parsed}


@dataclass
class ConnectorResult:
    ok: bool
    connector: str
    action: str
    data: Any = None
    error: str | None = None


class BaseConnector:
    name: str = "base"
    env_var: str = ""

    def __init__(self, token: str | None = None, transport: HttpTransport | None = None) -> None:
        self._token = token
        self._transport = transport or _default_http_json

    @property
    def token(self) -> str:
        return (self._token if self._token is not None else os.environ.get(self.env_var, "")).strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.token)

    def _require_token(self, action: str) -> ConnectorResult | None:
        if not self.is_configured:
            return ConnectorResult(
                ok=False,
                connector=self.name,
                action=action,
                error=f"{self.name} is not configured. Set {self.env_var} in .env or Settings.",
            )
        return None


class GitHubConnector(BaseConnector):
    name = "github"
    env_var = "GITHUB_TOKEN"
    BASE = "https://api.github.com"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "SARA-Assistant/6.0",
            "Content-Type": "application/json",
        }

    def list_repos(self, limit: int = 10) -> ConnectorResult:
        err = self._require_token("list_repos")
        if err:
            return err
        try:
            url = f"{self.BASE}/user/repos?sort=updated&per_page={max(1, min(limit, 50))}"
            res = self._transport("GET", url, self._headers(), None)
            items = res.get("items", res) if isinstance(res, dict) else res
            return ConnectorResult(True, self.name, "list_repos", data=items)
        except Exception as exc:
            return ConnectorResult(False, self.name, "list_repos", error=str(exc))

    def create_issue(self, owner: str, repo: str, title: str, body: str = "") -> ConnectorResult:
        err = self._require_token("create_issue")
        if err:
            return err
        try:
            url = f"{self.BASE}/repos/{owner}/{repo}/issues"
            res = self._transport("POST", url, self._headers(), {"title": title, "body": body})
            return ConnectorResult(True, self.name, "create_issue", data=res)
        except Exception as exc:
            return ConnectorResult(False, self.name, "create_issue", error=str(exc))


class GmailConnector(BaseConnector):
    name = "gmail"
    env_var = "GMAIL_ACCESS_TOKEN"
    BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def list_messages(self, query: str = "is:unread", max_results: int = 10) -> ConnectorResult:
        err = self._require_token("list_messages")
        if err:
            return err
        try:
            q = urllib.parse.urlencode({"q": query, "maxResults": max(1, min(max_results, 50))})
            res = self._transport("GET", f"{self.BASE}/messages?{q}", self._headers(), None)
            return ConnectorResult(True, self.name, "list_messages", data=res.get("messages", []))
        except Exception as exc:
            return ConnectorResult(False, self.name, "list_messages", error=str(exc))


class GoogleCalendarConnector(BaseConnector):
    name = "calendar"
    env_var = "GCAL_ACCESS_TOKEN"
    BASE = "https://www.googleapis.com/calendar/v3/calendars/primary"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def list_upcoming(self, time_min_iso: str, max_results: int = 10) -> ConnectorResult:
        err = self._require_token("list_upcoming")
        if err:
            return err
        try:
            q = urllib.parse.urlencode({
                "timeMin": time_min_iso,
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": max(1, min(max_results, 50)),
            })
            res = self._transport("GET", f"{self.BASE}/events?{q}", self._headers(), None)
            return ConnectorResult(True, self.name, "list_upcoming", data=res.get("items", []))
        except Exception as exc:
            return ConnectorResult(False, self.name, "list_upcoming", error=str(exc))


class NotionConnector(BaseConnector):
    name = "notion"
    env_var = "NOTION_TOKEN"
    BASE = "https://api.notion.com/v1"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        }

    def search(self, query: str, page_size: int = 10) -> ConnectorResult:
        err = self._require_token("search")
        if err:
            return err
        try:
            res = self._transport(
                "POST",
                f"{self.BASE}/search",
                self._headers(),
                {"query": query, "page_size": max(1, min(page_size, 50))},
            )
            return ConnectorResult(True, self.name, "search", data=res.get("results", []))
        except Exception as exc:
            return ConnectorResult(False, self.name, "search", error=str(exc))


class ConnectorHub:
    """Unified registry for SARA's GitHub, Gmail, Google Calendar, and Notion connectors."""

    def __init__(self, transport: HttpTransport | None = None) -> None:
        self.github = GitHubConnector(transport=transport)
        self.gmail = GmailConnector(transport=transport)
        self.calendar = GoogleCalendarConnector(transport=transport)
        self.notion = NotionConnector(transport=transport)

    def status(self) -> dict[str, dict[str, Any]]:
        return {
            c.name: {"configured": c.is_configured, "env_var": c.env_var}
            for c in (self.github, self.gmail, self.calendar, self.notion)
        }
