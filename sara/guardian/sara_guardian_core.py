"""SARA Guardian Core — Taint-Safe Permission Engine & Hash-Chained Audit Ledger.

Ported and adapted for SARA (com.sara.desktop) from ITACHI's Guardian architecture
(https://github.com/techgptoffical/ITACHI, MIT License, commit 63225c27).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class Risk(str, Enum):
    READ = "read"
    REVERSIBLE = "reversible"
    CONSEQUENTIAL = "consequential"
    IRREVERSIBLE = "irreversible"


class Verdict(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class Autonomy(str, Enum):
    OBSERVER = "observer"
    BALANCED = "balanced"
    AUTONOMOUS = "autonomous"


class Origin(str, Enum):
    OWNER = "owner"
    MODEL = "model"
    WORKFLOW = "workflow"
    EXTERNAL = "external"


@dataclass(frozen=True)
class Capability:
    id: str
    risk: Risk
    what: str
    owner_only: bool = False
    scoped: Optional[str] = None
    confirm: bool = False


@dataclass(frozen=True)
class ActionRequest:
    capability: str
    args: Any
    origin: Origin = Origin.OWNER
    trigger: str = "direct"
    objective: str = ""
    tainted: bool = False
    named: bool = False


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str
    approval_id: Optional[str] = None


@dataclass(frozen=True)
class Approval:
    id: str
    capability: str
    args_json: str
    summary: str
    reason: str
    origin: Origin
    status: str
    created_at: float
    expires_at: float


CAPABILITIES: Dict[str, Capability] = {
    c.id: c
    for c in [
        Capability("memory.read", Risk.READ, "look something up"),
        Capability("task.read", Risk.READ, "read your tasks"),
        Capability("screen.read", Risk.READ, "read the current window"),
        Capability("web.read", Risk.READ, "read public pages"),
        Capability("mail.read", Risk.READ, "read authorized mail"),
        Capability("calendar.read", Risk.READ, "read your calendar"),
        Capability("drive.read", Risk.READ, "find Drive files"),
        Capability("youtube.read", Risk.READ, "read channel statistics"),
        Capability("files.read", Risk.READ, "find files"),
        Capability("memory.write", Risk.REVERSIBLE, "remember something"),
        Capability("task.write", Risk.REVERSIBLE, "organize your tasks"),
        Capability("overlay.show", Risk.REVERSIBLE, "show something on screen"),
        Capability("speak", Risk.REVERSIBLE, "speak"),
        Capability("app.launch", Risk.REVERSIBLE, "open an app", scoped="app"),
        Capability("url.open", Risk.REVERSIBLE, "open a page", scoped="host"),
        Capability("window.manage", Risk.REVERSIBLE, "move or minimize a window", scoped="app"),
        Capability("media.pause", Risk.REVERSIBLE, "pause playback", scoped="app"),
        Capability("volume.set", Risk.REVERSIBLE, "change the volume"),
        Capability("file.open", Risk.REVERSIBLE, "open a file or folder"),
        Capability("screen.save", Risk.REVERSIBLE, "save a screenshot"),
        Capability("power.lock", Risk.REVERSIBLE, "lock the PC"),
        Capability("draft.write", Risk.REVERSIBLE, "prepare a draft"),
        Capability("media.process", Risk.REVERSIBLE, "make an edited copy of a video"),
        Capability("view.scroll", Risk.REVERSIBLE, "scroll a window", scoped="app"),
        Capability("input.act", Risk.CONSEQUENTIAL, "click or type in an app", scoped="app"),
        Capability("window.close", Risk.CONSEQUENTIAL, "close a window", scoped="app"),
        Capability("power.off", Risk.CONSEQUENTIAL, "shut down, restart or sleep the PC", confirm=True),
        Capability("tab.close", Risk.CONSEQUENTIAL, "close a tab", scoped="host"),
        Capability("workflow.run", Risk.CONSEQUENTIAL, "run a saved workflow", scoped="workflow"),
        Capability("calendar.write", Risk.CONSEQUENTIAL, "change your calendar"),
        Capability("sheets.write", Risk.CONSEQUENTIAL, "update a sheet"),
        Capability("files.write", Risk.CONSEQUENTIAL, "create or move files"),
        Capability("mail.send", Risk.IRREVERSIBLE, "send an email"),
        Capability("video.publish", Risk.IRREVERSIBLE, "publish a video"),
        Capability("money.spend", Risk.IRREVERSIBLE, "spend money"),
        Capability("files.delete", Risk.IRREVERSIBLE, "delete files"),
        Capability("data.share", Risk.IRREVERSIBLE, "share private information"),
        Capability("command.run", Risk.IRREVERSIBLE, "run a command"),
        Capability("software.install", Risk.IRREVERSIBLE, "install software"),
        Capability("settings.write", Risk.IRREVERSIBLE, "change settings", owner_only=True),
        Capability("grant.write", Risk.IRREVERSIBLE, "grant a permission", owner_only=True),
    ]
}


def _canonical(args: Any) -> str:
    if isinstance(args, str):
        return args
    return json.dumps(args if args is not None else {}, sort_keys=True, ensure_ascii=False)


def _bound_hash(capability: str, args_json: str) -> str:
    return hashlib.sha256(f"{capability}\n{args_json}".encode("utf-8")).hexdigest()


class SaraGuardianCore:
    """Centralized SARA permission gate, single-use approvals, and tamper-evident ledger."""

    APPROVAL_TTL_SECONDS = 600.0

    def __init__(self, db_path: str | Path = ":memory:", mode: Autonomy = Autonomy.AUTONOMOUS) -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._mode = mode
        self._halted = False
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sara_grants (
                capability TEXT NOT NULL,
                scope TEXT NOT NULL,
                mode TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL,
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
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                decided_at REAL
            );
            CREATE TABLE IF NOT EXISTS sara_audit_ledger (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id TEXT NOT NULL,
                at REAL NOT NULL,
                phase TEXT NOT NULL,
                capability TEXT NOT NULL,
                origin TEXT NOT NULL,
                trigger TEXT NOT NULL,
                objective TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    @property
    def mode(self) -> Autonomy:
        return self._mode

    @mode.setter
    def mode(self, value: Autonomy) -> None:
        self._mode = value

    @property
    def halted(self) -> bool:
        return self._halted

    def _append_ledger(
        self,
        phase: str,
        capability: str,
        origin: Origin,
        trigger: str,
        objective: str,
        detail: Any,
    ) -> str:
        action_id = f"act_{uuid.uuid4().hex[:12]}"
        now = time.time()
        detail_json = _canonical(detail)
        row = self._conn.execute(
            "SELECT entry_hash FROM sara_audit_ledger ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        prev_hash = row["entry_hash"] if row else "GENESIS_SARA_GUARDIAN"
        payload = f"{prev_hash}|{action_id}|{now:.6f}|{phase}|{capability}|{origin.value}|{trigger}|{objective}|{detail_json}"
        entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self._conn.execute(
            """
            INSERT INTO sara_audit_ledger
                (action_id, at, phase, capability, origin, trigger, objective, detail_json, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (action_id, now, phase, capability, origin.value, trigger, objective, detail_json, prev_hash, entry_hash),
        )
        self._conn.commit()
        return entry_hash

    def verify_chain(self) -> bool:
        """Verify SHA-256 hash chain integrity of the entire SARA Guardian audit ledger."""
        rows = self._conn.execute(
            "SELECT * FROM sara_audit_ledger ORDER BY seq ASC"
        ).fetchall()
        expected_prev = "GENESIS_SARA_GUARDIAN"
        for r in rows:
            if r["prev_hash"] != expected_prev:
                return False
            payload = (
                f"{r['prev_hash']}|{r['action_id']}|{r['at']:.6f}|{r['phase']}|"
                f"{r['capability']}|{r['origin']}|{r['trigger']}|{r['objective']}|{r['detail_json']}"
            )
            calc = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            if calc != r["entry_hash"]:
                return False
            expected_prev = calc
        return True

    def recent_ledger(self, limit: int = 25) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT seq, action_id, at, phase, capability, origin, trigger, objective, detail_json, entry_hash "
            "FROM sara_audit_ledger ORDER BY seq DESC LIMIT ?",
            (max(1, min(200, int(limit))),),
        ).fetchall()
        return [dict(r) for r in rows]

    def emergency_stop(self, how: str = "owner_hotkey") -> None:
        self._halted = True
        now = time.time()
        self._conn.execute(
            "UPDATE sara_approvals SET status='cancelled', decided_at=? WHERE status='pending'",
            (now,),
        )
        self._conn.commit()
        self._append_ledger("stopped", "emergency.stop", Origin.OWNER, how, "Stop everything", {"how": how})

    def resume(self, by: Origin = Origin.OWNER) -> None:
        if by != Origin.OWNER:
            raise PermissionError("Only the owner can resume SARA after an emergency stop.")
        self._halted = False
        self._append_ledger("resumed", "emergency.resume", Origin.OWNER, "owner", "Resume SARA", {})

    def set_grant(
        self,
        capability: str,
        scope: str,
        mode: str,
        by: Origin = Origin.OWNER,
        ttl_seconds: Optional[float] = None,
    ) -> None:
        if by != Origin.OWNER:
            raise PermissionError("Permissions can only be granted by the owner.")
        cap = CAPABILITIES.get(capability)
        if not cap:
            raise ValueError(f"Unknown capability: {capability}")
        if mode not in ("always", "ask", "never"):
            raise ValueError("Grant mode must be 'always', 'ask', or 'never'.")
        if mode == "always" and (cap.risk == Risk.IRREVERSIBLE or cap.confirm):
            raise ValueError(f"'{cap.what}' always requires fresh approval and cannot be pre-approved.")
        norm_scope = (scope or "*").strip().lower()
        now = time.time()
        if mode == "ask":
            self._conn.execute(
                "DELETE FROM sara_grants WHERE capability=? AND scope=?",
                (capability, norm_scope),
            )
        else:
            exp = (now + ttl_seconds) if ttl_seconds else None
            self._conn.execute(
                """
                INSERT INTO sara_grants (capability, scope, mode, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(capability, scope) DO UPDATE SET mode=excluded.mode, expires_at=excluded.expires_at
                """,
                (capability, norm_scope, mode, now, exp),
            )
        self._conn.commit()
        self._append_ledger(
            "granted",
            "grant.write",
            by,
            "owner",
            f"{mode} {capability} for {norm_scope}",
            {"capability": capability, "scope": norm_scope, "mode": mode},
        )

    def _lookup_grant(self, cap: Capability, args_json: str) -> Optional[str]:
        scope = "*"
        if cap.scoped and args_json.startswith("{"):
            try:
                parsed = json.loads(args_json)
                if isinstance(parsed, dict) and parsed.get(cap.scoped):
                    scope = str(parsed[cap.scoped]).strip().lower()
            except Exception:
                pass
        now = time.time()
        row = self._conn.execute(
            """
            SELECT mode FROM sara_grants
            WHERE capability=? AND scope IN ('*', ?)
              AND (expires_at IS NULL OR expires_at > ?)
            ORDER BY CASE WHEN mode='never' THEN 0 ELSE 1 END,
                     CASE WHEN scope='*' THEN 1 ELSE 0 END
            LIMIT 1
            """,
            (cap.id, scope, now),
        ).fetchone()
        return row["mode"] if row else None

    def request_approval(self, req: ActionRequest, summary: str, reason: str) -> Approval:
        args_json = _canonical(req.args)
        bound = _bound_hash(req.capability, args_json)
        now = time.time()
        existing = self._conn.execute(
            "SELECT * FROM sara_approvals WHERE status='pending' AND bound_hash=? AND expires_at > ? LIMIT 1",
            (bound, now),
        ).fetchone()
        if existing:
            return Approval(
                id=existing["id"],
                capability=existing["capability"],
                args_json=existing["args_json"],
                summary=existing["summary"],
                reason=existing["reason"],
                origin=Origin(existing["origin"]),
                status=existing["status"],
                created_at=existing["created_at"],
                expires_at=existing["expires_at"],
            )
        apr_id = f"apr_{uuid.uuid4().hex[:12]}"
        exp = now + self.APPROVAL_TTL_SECONDS
        self._conn.execute(
            """
            INSERT INTO sara_approvals
                (id, capability, args_json, bound_hash, summary, reason, origin, status, created_at, expires_at, decided_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, NULL)
            """,
            (apr_id, req.capability, args_json, bound, summary, reason, req.origin.value, now, exp),
        )
        self._conn.commit()
        self._append_ledger("approval_requested", req.capability, req.origin, req.trigger, summary, {"approval_id": apr_id})
        return Approval(apr_id, req.capability, args_json, summary, reason, req.origin, "pending", now, exp)

    def decide_approval(self, approval_id: str, approved: bool, by: Origin = Origin.OWNER) -> bool:
        if by != Origin.OWNER:
            raise PermissionError("Only the owner can approve or decline SARA requests.")
        now = time.time()
        status = "approved" if approved else "declined"
        cur = self._conn.execute(
            "UPDATE sara_approvals SET status=?, decided_at=? WHERE id=? AND status='pending' AND expires_at > ?",
            (status, now, approval_id, now),
        )
        self._conn.commit()
        if cur.rowcount:
            self._append_ledger(
                f"approval_{status}",
                "grant.write",
                Origin.OWNER,
                "owner",
                f"{status} {approval_id}",
                {"approval_id": approval_id},
            )
            return True
        return False

    def _redeem_approval(self, approval_id: str, capability: str, args_json: str) -> Decision:
        now = time.time()
        bound = _bound_hash(capability, args_json)
        cur = self._conn.execute(
            """
            UPDATE sara_approvals SET status='used'
            WHERE id=? AND status='approved' AND capability=? AND bound_hash=? AND expires_at > ?
            """,
            (approval_id, capability, bound, now),
        )
        self._conn.commit()
        if cur.rowcount == 1:
            return Decision(Verdict.ALLOW, "Owner approval verified and consumed.", approval_id=approval_id)
        return Decision(Verdict.DENY, "Approval is missing, expired, already used, or bound to different arguments.")

    def evaluate(self, req: ActionRequest, approval_id: Optional[str] = None) -> Decision:
        cap = CAPABILITIES.get(req.capability)
        if not cap:
            return Decision(Verdict.DENY, f"'{req.capability}' is not a registered SARA capability.")
        if self._halted and cap.risk != Risk.READ:
            return Decision(Verdict.DENY, "Emergency stop is active.")
        if cap.owner_only:
            if req.origin == Origin.OWNER and not req.tainted:
                return Decision(Verdict.ALLOW, "Requested directly by the owner.")
            return Decision(Verdict.DENY, "Only the owner can perform this directly in SARA.")
        if req.origin == Origin.EXTERNAL and cap.risk != Risk.READ:
            return Decision(Verdict.DENY, "External content (web/mail/file) cannot trigger state-changing actions.")

        args_json = _canonical(req.args)
        if approval_id is not None:
            decision = self._redeem_approval(approval_id, req.capability, args_json)
            self._append_ledger("evaluated", req.capability, req.origin, req.trigger, req.objective, {"verdict": decision.verdict.value, "approval_id": approval_id})
            return decision

        if cap.risk == Risk.READ:
            return Decision(Verdict.ALLOW, "Read-only operation.")

        grant = self._lookup_grant(cap, args_json)
        if grant == "never":
            return Decision(Verdict.DENY, "Blocked by your standing SARA permission setting.")
        if cap.risk == Risk.IRREVERSIBLE:
            return Decision(Verdict.ASK, "Irreversible action — requires explicit owner approval every time.")
        if cap.confirm:
            return Decision(Verdict.ASK, "Interrupts open work — always confirms first.")
        if req.named and cap.id in ("input.act", "window.close", "tab.close") and req.origin == Origin.MODEL and self._mode != Autonomy.OBSERVER:
            return Decision(Verdict.ALLOW, "Directly named in the owner's own words.")
        if req.tainted and cap.risk == Risk.CONSEQUENTIAL:
            return Decision(Verdict.ASK, "Tainted by external content — requires owner verification.")
        if self._mode == Autonomy.OBSERVER and req.origin != Origin.OWNER:
            return Decision(Verdict.ASK, "SARA is in Observer mode.")
        if cap.risk == Risk.REVERSIBLE:
            if req.origin == Origin.OWNER or self._mode != Autonomy.OBSERVER:
                return Decision(Verdict.ALLOW, "Routine and reversible.")
            return Decision(Verdict.ASK, "SARA is in Observer mode.")
        if grant == "always" and self._mode != Autonomy.OBSERVER:
            return Decision(Verdict.ALLOW, "Covered by standing owner permission.")
        if req.origin == Origin.OWNER:
            return Decision(Verdict.ALLOW, "Requested directly by the owner.")
        return Decision(Verdict.ASK, "Consequential action — requires owner approval.")

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
