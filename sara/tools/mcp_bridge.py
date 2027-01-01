"""SARA v8.0 Local MCP (Model Context Protocol) Host & Permission-Gated Tool Bridge."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from sara.security.guardian_ledger import (
    ActionOrigin,
    ActionOutcome,
    ActionRequest,
    SaraGuardianLedger,
)


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    description: str
    capability_id: str  # Mapped onto SARA_CAPABILITIES for Guardian enforcement
    handler: Callable[[dict[str, Any]], dict[str, Any]]


class SaraMcpHost:
    """JSON-RPC 2.0 compatible local MCP host enforcing SARA Guardian permissions on every call."""

    def __init__(self, guardian: SaraGuardianLedger) -> None:
        self.guardian = guardian
        self._tools: dict[str, McpToolSpec] = {}

    def register_tool(self, spec: McpToolSpec) -> None:
        self._tools[spec.name] = spec

    def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any]:
        req_id = request.get("id")
        method = str(request.get("method", ""))
        params = request.get("params") or {}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {"name": t.name, "description": t.description, "capability": t.capability_id}
                        for t in self._tools.values()
                    ]
                },
            }

        if method == "tools/call":
            name = str(params.get("name", ""))
            args = params.get("arguments") or {}
            spec = self._tools.get(name)
            if spec is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown MCP tool '{name}'"}}

            action_req = ActionRequest(
                capability=spec.capability_id,
                args=args,
                origin=ActionOrigin(str(params.get("origin", "model")).lower()),
                trigger="mcp",
                objective=f"MCP tools/call {name}",
                tainted=bool(params.get("tainted", False)),
            )
            outcome = self.guardian.run_guarded(
                action_req,
                summary=f"MCP tool '{name}'",
                executor=lambda: ActionOutcome(True, "Executed", verified=True, evidence=spec.handler(args)),
                approval_id=params.get("approval_id"),
            )
            if not outcome.ok:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32001 if outcome.denied else -32002,
                        "message": outcome.message,
                        "approval_id": outcome.approval_id,
                    },
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": outcome.evidence}

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unsupported MCP method '{method}'"}}
