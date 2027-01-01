"""SARA Guardian Ledger — Capability Policy, Action-Bound Approvals, Taint Defense & Hash-Chained Audit.

Adapted under the MIT License from the ITACHI project
(https://github.com/techgptoffical/ITACHI, commit 63225c27faaa5bbaa6f00bf1634b80897f3fd97a,
file: src/Itachi.Core/Guardian/Guardian.cs).

Provides a SARA-owned, local SQLite-backed governance boundary:
- 4-tier capability risk model: READ, REVERSIBLE, CONSEQUENTIAL, IRREVERSIBLE
- 3 autonomy modes: OBSERVER, BALANCED (default), AUTONOMOUS (owner-only change)
- Untrusted-content tainting: external content can never authorize consequential/irreversible actions
- Action-bound, single-use, expiring approvals (SHA-256 bound to capability + canonical args)
- Append-only SHA-256 hash-chained audit ledger with tamper detection (`verify_ledger()`)
- Emergency stop that cancels pending approvals, blocks non-read actions, and requires owner resume
- Daily provider request quota guard (default 200/day, INR 0 safety policy)
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable


class RiskTier(str, Enum):
    READ = "read"
    REVERSIBLE = "reversible"
    CONSEQUENTIAL = "consequential"
    IRREVERSIBLE = "irreversible"


class Verdict(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class AutonomyMode(str, Enum):
    OBSERVER = "observer"
    BALANCED = "balanced"
    AUTONOMOUS = "autonomous"


class ActionOrigin(str, Enum):
    OWNER = "owner"
    MODEL = "model"
    WORKFLOW = "workflow"
    EXTERNAL = "external"
    SYSTEM = "system"


@dataclass(frozen=True)
class Capability:
    id: str
    risk: RiskTier
    description: str
    owner_only: bool = False
    scoped_arg: str | None = None
    always_confirm: bool = False


@dataclass(frozen=True)
class ActionRequest:
    capability: str
    args: dict[str, Any] | str
    origin: ActionOrigin
    trigger: str
    objective: str
    tainted: bool = False
    named_by_owner: bool = False


@dataclass(frozen=True)
class GuardianDecision:
    verdict: Verdict
    reason: str
    approval_id: str | None = None


@dataclass(frozen=True)
class ApprovalRecord:
    id: str
    capability: str
    args_json: str
    summary: str
    reason: str
    origin: ActionOrigin
    status: str
    created_ms: int
    expires_ms: int


@dataclass(frozen=True)
class ActionOutcome:
    ok: bool
    message: str
    verified: bool = False
    evidence: dict[str, Any] | None = None
    approval_id: str | None = None
    denied: bool = False


@dataclass(frozen=True)
class LedgerEntry:
    seq: int
    action_id: str
    at_ms: int
    phase: str
    capability: str
    origin: str
    trigger: str
    objective: str
    detail: dict[str, Any]
    prev_hash: str
    entry_hash: str


SARA_CAPABILITIES: dict[str, Capability] = {
    c.id: c
    for c in (
        # Read-only
        Capability("memory.read", RiskTier.READ, "look up SARA memory"),
        Capability("task.read", RiskTier.READ, "read tasks"),
        Capability("screen.read", RiskTier.READ, "read active window context"),
        Capability("web.read", RiskTier.READ, "read public web pages"),
        Capability("mail.read", RiskTier.READ, "read authorized mail"),
        Capability("calendar.read", RiskTier.READ, "read calendar"),
        Capability("drive.read", RiskTier.READ, "find Drive files"),
        Capability("files.read", RiskTier.READ, "find local files"),
        # Reversible
        Capability("memory.write", RiskTier.REVERSIBLE, "save a SARA memory record"),
        Capability("task.write", RiskTier.REVERSIBLE, "create or update tasks"),
        Capability("overlay.show", RiskTier.REVERSIBLE, "display SARA overlay"),
        Capability("speak", RiskTier.REVERSIBLE, "speak a response"),
        Capability("app.launch", RiskTier.REVERSIBLE, "open an application", scoped_arg="app"),
        Capability("url.open", RiskTier.REVERSIBLE, "open a URL", scoped_arg="host"),
        Capability("window.manage", RiskTier.REVERSIBLE, "arrange a window", scoped_arg="app"),
        Capability("media.pause", RiskTier.REVERSIBLE, "pause playback", scoped_arg="app"),
        Capability("volume.set", RiskTier.REVERSIBLE, "adjust system volume"),
        Capability("file.open", RiskTier.REVERSIBLE, "open a file or folder"),
        Capability("screen.save", RiskTier.REVERSIBLE, "save a screenshot"),
        Capability("draft.write", RiskTier.REVERSIBLE, "prepare a draft"),
        Capability("media.process", RiskTier.REVERSIBLE, "export an edited media copy"),
        Capability("view.scroll", RiskTier.REVERSIBLE, "scroll a window", scoped_arg="app"),
        # Consequential
        Capability("input.act", RiskTier.CONSEQUENTIAL, "click or type in an app", scoped_arg="app"),
        Capability("window.close", RiskTier.CONSEQUENTIAL, "close a window", scoped_arg="app"),
        Capability("tab.close", RiskTier.CONSEQUENTIAL, "close a browser tab", scoped_arg="host"),
        Capability("power.off", RiskTier.CONSEQUENTIAL, "shut down, restart, or sleep PC", always_confirm=True),
        Capability("workflow.run", RiskTier.CONSEQUENTIAL, "run a multi-step workflow", scoped_arg="workflow"),
        Capability("calendar.write", RiskTier.CONSEQUENTIAL, "modify calendar events"),
        Capability("files.write", RiskTier.CONSEQUENTIAL, "create or move files"),
        # Irreversible
        Capability("mail.send", RiskTier.IRREVERSIBLE, "send an email"),
        Capability("video.publish", RiskTier.IRREVERSIBLE, "publish a video"),
        Capability("money.spend", RiskTier.IRREVERSIBLE, "spend money or trigger paid API"),
        Capability("files.delete", RiskTier.IRREVERSIBLE, "delete files"),
        Capability("data.share", RiskTier.IRREVERSIBLE, "share private information"),
        Capability("command.run", RiskTier.IRREVERSIBLE, "run a shell command"),
        Capability("software.install", RiskTier.IRREVERSIBLE, "install or upgrade software"),
        Capability("settings.write", RiskTier.IRREVERSIBLE, "change SARA security settings", owner_only=True),
        Capability("grant.write", RiskTier.IRREVERSIBLE, "grant a standing permission", owner_only=True),
    )
}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_args(args: dict[str, Any] | str) -> str:
    if isinstance(args, str):
        return args
    return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _bind_hash(capability: str, canonical_args: str) -> str:
    return _sha256(f"{capability}\n{canonical_args}")


def _chain_hash(prev_hash: str, *parts: Any) -> str:
    hashed_parts = "\n".join(_sha256(str(p)) for p in parts)
    return _sha256(f"{prev_hash}\n{hashed_parts}")


class SaraGuardianLedger:
    """SQLite-backed SARA Guardian with action-bound approvals, tainting & hash-chained ledger."""

    APPROVAL_TTL_MS = 10 * 60 * 1000  # 10 minutes
    DEFAULT_DAILY_QUOTA = 200

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        clock_ms: Callable[[], int] | None = None,
        daily_quota_limit: int = DEFAULT_DAILY_QUOTA,
    ) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._lock = threading.RLock()
        self._halted = False
        self._mode = AutonomyMode.BALANCED
        self._daily_quota_limit = max(0, int(daily_quota_limit))
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sara_grants (
                    capability TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    created_ms INTEGER NOT NULL,
                    expires_ms INTEGER,
                    PRIMARY KEY (capability, scope)
                );
                CREATE TABLE IF NOT EXISTS sara_approvals (
                    id TEXT PRIMARY KEY,
                    capability TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    bound_hash TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_ms INTEGER NOT NULL,
                    expires_ms INTEGER NOT NULL,
                    decided_ms INTEGER
                );
                CREATE TABLE IF NOT EXISTS sara_ledger (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_id TEXT NOT NULL,
                    at_ms INTEGER NOT NULL,
                    phase TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    trigger TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sara_quota_usage (
                    day_utc TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    requests INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day_utc, provider)
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @property
    def halted(self) -> bool:
        return self._halted

    @property
    def mode(self) -> AutonomyMode:
        return self._mode

    def set_mode(self, mode: AutonomyMode, by: ActionOrigin) -> None:
        if by != ActionOrigin.OWNER:
            raise PermissionError("Only the owner can change SARA autonomy mode.")
        with self._lock:
            self._mode = mode
            self._append_ledger(
                action_id=f"act_{secrets.token_hex(6)}",
                phase="configured",
                capability="settings.write",
                origin=by,
                trigger="owner",
                objective=f"Set autonomy mode to {mode.value}",
                detail={"autonomy_mode": mode.value},
            )

    def emergency_stop(self, how: str = "shortcut") -> int:
        """Immediately halt all non-read actions and cancel all pending approvals."""
        with self._lock:
            self._halted = True
            now = self._clock_ms()
            cur = self._conn.execute(
                "UPDATE sara_approvals SET status = 'cancelled', decided_ms = ? WHERE status = 'pending'",
                (now,),
            )
            cancelled = cur.rowcount
            self._append_ledger(
                action_id=f"act_{secrets.token_hex(6)}",
                phase="stopped",
                capability="emergency.stop",
                origin=ActionOrigin.OWNER,
                trigger=how,
                objective="Emergency STOP ALL",
                detail={"how": how, "cancelled_approvals": cancelled},
            )
            self._conn.commit()
            return cancelled

    def resume(self, by: ActionOrigin) -> None:
        if by != ActionOrigin.OWNER:
            raise PermissionError("Only the owner can resume SARA after an emergency stop.")
        with self._lock:
            self._halted = False
            self._append_ledger(
                action_id=f"act_{secrets.token_hex(6)}",
                phase="resumed",
                capability="emergency.resume",
                origin=by,
                trigger="owner",
                objective="Resume after emergency stop",
                detail={},
            )
            self._conn.commit()

    def set_grant(
        self,
        capability: str,
        scope: str,
        mode: str,
        by: ActionOrigin,
        ttl_ms: int | None = None,
    ) -> None:
        if by != ActionOrigin.OWNER:
            raise PermissionError("Only the owner can grant standing permissions.")
        cap = SARA_CAPABILITIES.get(capability)
        if cap is None:
            raise ValueError(f"Unknown capability: {capability}")
        if mode not in ("always", "ask", "never"):
            raise ValueError("Grant mode must be 'always', 'ask', or 'never'.")
        if mode == "always" and (cap.risk == RiskTier.IRREVERSIBLE or cap.always_confirm):
            raise ValueError(f"'{cap.description}' always requires fresh approval and cannot be pre-approved.")
        norm_scope = (scope or "*").strip().lower() or "*"
        now = self._clock_ms()
        expires = (now + ttl_ms) if ttl_ms is not None else None
        with self._lock:
            if mode == "ask":
                self._conn.execute(
                    "DELETE FROM sara_grants WHERE capability = ? AND scope = ?",
                    (capability, norm_scope),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO sara_grants(capability, scope, mode, created_ms, expires_ms)
                    VALUES(?, ?, ?, ?, ?)
                    ON CONFLICT(capability, scope) DO UPDATE SET mode = excluded.mode, expires_ms = excluded.expires_ms
                    """,
                    (capability, norm_scope, mode, now, expires),
                )
            self._append_ledger(
                action_id=f"act_{secrets.token_hex(6)}",
                phase="granted",
                capability="grant.write",
                origin=by,
                trigger="owner",
                objective=f"{mode} {capability} for {norm_scope}",
                detail={"capability": capability, "scope": norm_scope, "mode": mode},
            )
            self._conn.commit()

    def _lookup_grant(self, cap: Capability, args_obj: dict[str, Any] | str) -> str | None:
        scope = "*"
        if cap.scoped_arg and isinstance(args_obj, dict) and cap.scoped_arg in args_obj:
            scope = str(args_obj[cap.scoped_arg]).strip().lower() or "*"
        now = self._clock_ms()
        row = self._conn.execute(
            """
            SELECT mode FROM sara_grants
            WHERE capability = ? AND scope IN ('*', ?)
              AND (expires_ms IS NULL OR expires_ms > ?)
            ORDER BY (mode = 'never') DESC, (scope = '*') ASC
            LIMIT 1
            """,
            (cap.id, scope, now),
        ).fetchone()
        return row["mode"] if row else None

    def evaluate(self, request: ActionRequest, approval_id: str | None = None) -> GuardianDecision:
        cap = SARA_CAPABILITIES.get(request.capability)
        if cap is None:
            return GuardianDecision(Verdict.DENY, f"Unknown capability '{request.capability}'.")
        if self._halted and cap.risk != RiskTier.READ:
            return GuardianDecision(Verdict.DENY, "Emergency stop is active.")
        if cap.owner_only:
            if request.origin == ActionOrigin.OWNER and not request.tainted:
                return GuardianDecision(Verdict.ALLOW, "Owner-direct configuration action.")
            return GuardianDecision(Verdict.DENY, "Only the owner can perform this action directly in SARA.")
        if request.origin == ActionOrigin.EXTERNAL and cap.risk != RiskTier.READ:
            return GuardianDecision(Verdict.DENY, "External untrusted content cannot trigger state-changing actions.")

        canon = _canonical_args(request.args)
        if approval_id is not None:
            return self._redeem_approval(approval_id, request.capability, canon)
        if cap.risk == RiskTier.READ:
            return GuardianDecision(Verdict.ALLOW, "Read-only capability.")

        grant = self._lookup_grant(cap, request.args)
        if grant == "never":
            return GuardianDecision(Verdict.DENY, "Permission disabled in SARA settings.")
        if cap.risk == RiskTier.IRREVERSIBLE:
            return GuardianDecision(Verdict.ASK, "Irreversible action requires fresh owner approval.")
        if cap.always_confirm:
            return GuardianDecision(Verdict.ASK, "Interruptive action always requires confirmation.")
        if (
            request.named_by_owner
            and not request.tainted
            and cap.id in ("input.act", "window.close", "tab.close")
            and request.origin == ActionOrigin.MODEL
            and self._mode != AutonomyMode.OBSERVER
        ):
            return GuardianDecision(Verdict.ALLOW, "Directly named by the owner.")
        if request.tainted and cap.risk == RiskTier.CONSEQUENTIAL:
            return GuardianDecision(Verdict.ASK, "Action follows untrusted external content; explicit approval required.")
        if self._mode == AutonomyMode.OBSERVER and request.origin != ActionOrigin.OWNER:
            return GuardianDecision(Verdict.ASK, "SARA is in Observer mode.")
        if cap.risk == RiskTier.REVERSIBLE:
            if request.origin == ActionOrigin.OWNER or self._mode != AutonomyMode.OBSERVER:
                return GuardianDecision(Verdict.ALLOW, "Routine reversible capability.")
            return GuardianDecision(Verdict.ASK, "SARA is in Observer mode.")
        if grant == "always" and self._mode != AutonomyMode.OBSERVER:
            return GuardianDecision(Verdict.ALLOW, "Covered by standing owner grant.")
        if request.origin == ActionOrigin.OWNER:
            return GuardianDecision(Verdict.ALLOW, "Direct owner command.")
        return GuardianDecision(Verdict.ASK, "Consequential action requires owner approval.")

    def request_approval(self, request: ActionRequest, summary: str, reason: str) -> ApprovalRecord:
        canon = _canonical_args(request.args)
        bound = _bind_hash(request.capability, canon)
        now = self._clock_ms()
        with self._lock:
            existing = self._conn.execute(
                """
                SELECT * FROM sara_approvals
                WHERE status = 'pending' AND bound_hash = ? AND expires_ms > ?
                ORDER BY created_ms DESC LIMIT 1
                """,
                (bound, now),
            ).fetchone()
            if existing:
                return self._row_to_approval(existing)
            apr_id = f"apr_{secrets.token_hex(6)}"
            expires = now + self.APPROVAL_TTL_MS
            self._conn.execute(
                """
                INSERT INTO sara_approvals
                (id, capability, args_json, bound_hash, summary, reason, origin, status, created_ms, expires_ms, decided_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, NULL)
                """,
                (apr_id, request.capability, canon, bound, summary, reason, request.origin.value, now, expires),
            )
            self._conn.commit()
            return ApprovalRecord(
                id=apr_id,
                capability=request.capability,
                args_json=canon,
                summary=summary,
                reason=reason,
                origin=request.origin,
                status="pending",
                created_ms=now,
                expires_ms=expires,
            )

    def decide_approval(self, approval_id: str, approved: bool, by: ActionOrigin) -> ApprovalRecord | None:
        if by != ActionOrigin.OWNER:
            raise PermissionError("Only the owner can approve or decline actions.")
        now = self._clock_ms()
        new_status = "approved" if approved else "declined"
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE sara_approvals
                SET status = ?, decided_ms = ?
                WHERE id = ? AND status = 'pending' AND expires_ms > ?
                """,
                (new_status, now, approval_id, now),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            row = self._conn.execute("SELECT * FROM sara_approvals WHERE id = ?", (approval_id,)).fetchone()
            return self._row_to_approval(row) if row else None

    def _redeem_approval(self, approval_id: str, capability: str, canon_args: str) -> GuardianDecision:
        now = self._clock_ms()
        bound = _bind_hash(capability, canon_args)
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE sara_approvals
                SET status = 'used'
                WHERE id = ? AND status = 'approved' AND capability = ? AND bound_hash = ? AND expires_ms > ?
                """,
                (approval_id, capability, bound, now),
            )
            self._conn.commit()
            if cur.rowcount == 1:
                return GuardianDecision(Verdict.ALLOW, "Redeemed single-use owner approval.", approval_id=approval_id)
            return GuardianDecision(
                Verdict.DENY,
                "Approval is invalid, expired, already used, or does not match exact action arguments.",
            )

    def run_guarded(
        self,
        request: ActionRequest,
        summary: str,
        executor: Callable[[], ActionOutcome],
        *,
        approval_id: str | None = None,
    ) -> ActionOutcome:
        """Full governed execution pipeline: evaluate -> log -> execute -> verify -> log."""
        action_id = f"act_{secrets.token_hex(6)}"
        decision = self.evaluate(request, approval_id=approval_id)
        phase = {"allow": "allowed", "ask": "asked", "deny": "denied"}[decision.verdict.value]
        with self._lock:
            self._append_ledger(
                action_id=action_id,
                phase=phase,
                capability=request.capability,
                origin=request.origin,
                trigger=request.trigger,
                objective=request.objective,
                detail={
                    "args": request.args,
                    "summary": summary,
                    "reason": decision.reason,
                    "tainted": request.tainted,
                    "approval_id": approval_id,
                },
            )
            self._conn.commit()

        if decision.verdict == Verdict.DENY:
            return ActionOutcome(ok=False, message=decision.reason, denied=True)
        if decision.verdict == Verdict.ASK:
            apr = self.request_approval(request, summary=summary, reason=decision.reason)
            return ActionOutcome(ok=False, message=decision.reason, approval_id=apr.id)

        try:
            outcome = executor()
        except Exception as exc:
            outcome = ActionOutcome(ok=False, message=str(exc))

        final_phase = "verified" if (outcome.ok and outcome.verified) else ("done-unverified" if outcome.ok else "failed")
        with self._lock:
            self._append_ledger(
                action_id=action_id,
                phase=final_phase,
                capability=request.capability,
                origin=request.origin,
                trigger=request.trigger,
                objective=request.objective,
                detail={"message": outcome.message, "evidence": outcome.evidence},
            )
            self._conn.commit()
        return outcome

    def consume_provider_quota(self, provider: str, *, day_utc: str | None = None) -> tuple[bool, int, int]:
        """Enforce daily provider request cap (INR 0 default guard). Returns (allowed, used, limit)."""
        day = day_utc or time.strftime("%Y-%m-%d", time.gmtime(self._clock_ms() / 1000))
        prov = (provider or "unknown").strip().lower()
        with self._lock:
            row = self._conn.execute(
                "SELECT requests FROM sara_quota_usage WHERE day_utc = ? AND provider = ?",
                (day, prov),
            ).fetchone()
            current = int(row["requests"]) if row else 0
            if current >= self._daily_quota_limit:
                return False, current, self._daily_quota_limit
            new_count = current + 1
            self._conn.execute(
                """
                INSERT INTO sara_quota_usage(day_utc, provider, requests)
                VALUES(?, ?, ?)
                ON CONFLICT(day_utc, provider) DO UPDATE SET requests = excluded.requests
                """,
                (day, prov, new_count),
            )
            self._conn.commit()
            return True, new_count, self._daily_quota_limit

    def _append_ledger(
        self,
        *,
        action_id: str,
        phase: str,
        capability: str,
        origin: ActionOrigin,
        trigger: str,
        objective: str,
        detail: dict[str, Any],
    ) -> None:
        at_ms = self._clock_ms()
        detail_json = json.dumps(detail, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        row = self._conn.execute("SELECT entry_hash FROM sara_ledger ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = row["entry_hash"] if row else "genesis"
        entry_hash = _chain_hash(
            prev_hash,
            action_id,
            at_ms,
            phase,
            capability,
            origin.value,
            trigger,
            objective,
            detail_json,
        )
        self._conn.execute(
            """
            INSERT INTO sara_ledger
            (action_id, at_ms, phase, capability, origin, trigger, objective, detail_json, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (action_id, at_ms, phase, capability, origin.value, trigger, objective, detail_json, prev_hash, entry_hash),
        )

    def verify_ledger(self) -> int | None:
        """Recompute the entire SHA-256 hash chain. Returns first broken seq, or None if intact."""
        with self._lock:
            rows = self._conn.execute("SELECT * FROM sara_ledger ORDER BY seq ASC").fetchall()
        expected_prev = "genesis"
        for row in rows:
            if row["prev_hash"] != expected_prev:
                return int(row["seq"])
            recomputed = _chain_hash(
                row["prev_hash"],
                row["action_id"],
                row["at_ms"],
                row["phase"],
                row["capability"],
                row["origin"],
                row["trigger"],
                row["objective"],
                row["detail_json"],
            )
            if row["entry_hash"] != recomputed:
                return int(row["seq"])
            expected_prev = row["entry_hash"]
        return None

    def history(self, limit: int = 50) -> list[LedgerEntry]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sara_ledger ORDER BY seq DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [
            LedgerEntry(
                seq=int(r["seq"]),
                action_id=r["action_id"],
                at_ms=int(r["at_ms"]),
                phase=r["phase"],
                capability=r["capability"],
                origin=r["origin"],
                trigger=r["trigger"],
                objective=r["objective"],
                detail=json.loads(r["detail_json"]),
                prev_hash=r["prev_hash"],
                entry_hash=r["entry_hash"],
            )
            for r in rows
        ]

    @staticmethod
    def _row_to_approval(row: sqlite3.Row) -> ApprovalRecord:
        return ApprovalRecord(
            id=row["id"],
            capability=row["capability"],
            args_json=row["args_json"],
            summary=row["summary"],
            reason=row["reason"],
            origin=ActionOrigin(row["origin"]),
            status=row["status"],
            created_ms=int(row["created_ms"]),
            expires_ms=int(row["expires_ms"]),
        )
