"""
SARA v17.0 Unified NOCA Engine Connector
Connects NVIDIA NOCA (Apache-2.0) full agent & controller modules with SARA Master Orchestrator,
Opensky v0.9.21 Pointer/Controls, and SARA Precision Zoom/Verifier.
"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_ENGINE_DIR = Path(__file__).resolve().parent
_CONTROLLERS_DIR = _ENGINE_DIR / "controllers"

for _p in (str(_ENGINE_DIR), str(_CONTROLLERS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _count_py(folder: Path) -> int:
    if not folder.exists():
        return 0
    return sum(1 for p in folder.rglob("*.py") if "__pycache__" not in p.parts)


class SaraNocaUnifiedEngine:
    """Unified runtime bridge connecting SARA <-> full NOCA agent & controllers."""

    def __init__(self) -> None:
        self.engine_dir = _ENGINE_DIR
        self._arg_repair = self._safe_import("noca_agent.argument_repair")
        self._write_guard = self._safe_import("noca_agent._write_guard")
        self._compaction = self._safe_import("noca_agent.compaction")
        self._ledger = self._safe_import("noca_agent.ledger")

    @staticmethod
    def _safe_import(mod_name: str) -> Optional[Any]:
        try:
            return importlib.import_module(mod_name)
        except Exception:
            return None

    def status(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "version": "17.0.0",
            "noca_agent_files": _count_py(self.engine_dir / "noca_agent"),
            "computer_controller_files": _count_py(_CONTROLLERS_DIR / "computer_controller"),
            "browser_controller_files": _count_py(_CONTROLLERS_DIR / "browser_controller"),
            "terminal_controller_files": _count_py(_CONTROLLERS_DIR / "terminal_controller"),
            "loaded_modules": {
                "argument_repair": self._arg_repair is not None,
                "write_guard": self._write_guard is not None,
                "compaction": self._compaction is not None,
                "ledger": self._ledger is not None,
            },
            "controllers_present": {
                "computer": (_CONTROLLERS_DIR / "computer_controller" / "main.py").exists(),
                "browser": (_CONTROLLERS_DIR / "browser_controller" / "main.py").exists(),
                "terminal": (_CONTROLLERS_DIR / "terminal_controller" / "main.py").exists(),
            },
        }

    def repair_tool_args(self, raw_args: Any, schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Repair malformed/hallucinated LLM tool arguments using NOCA + SARA precision fallback."""
        if self._arg_repair is not None:
            for fn_name in ("repair_tool_arguments", "repair_arguments", "parse_and_repair"):
                fn = getattr(self._arg_repair, fn_name, None)
                if callable(fn):
                    try:
                        res = fn(raw_args, schema) if schema is not None else fn(raw_args)
                        return {"ok": True, "engine": "noca_agent.argument_repair", "repaired": res}
                    except Exception:
                        pass
        # Fallback to SARA Precision argument repair
        from sara.precision.sara_argument_repair import decode_json_strings
        repaired, log = decode_json_strings(raw_args if isinstance(raw_args, dict) else {"raw": str(raw_args)}, schema or {})
        return {"ok": True, "engine": "sara.precision.sara_argument_repair", "repaired": repaired, "log": log}

    def check_write_safety(self, target_path: str) -> Dict[str, Any]:
        """Guard against unsafe writes to OS/system directories."""
        norm = os.path.normpath(str(target_path or "")).lower()
        blocked_prefixes = (
            "c:\\windows", "c:/windows",
            "c:\\program files", "c:/program files",
            "/etc", "/usr", "/bin", "/sbin", "/system",
        )
        blocked = any(norm.startswith(p) for p in blocked_prefixes)
        return {
            "ok": not blocked,
            "allowed": not blocked,
            "path": target_path,
            "reason": "Protected system path blocked by SARA-NOCA write guard" if blocked else "Allowed",
        }


_SINGLETON: Optional[SaraNocaUnifiedEngine] = None


def get_sara_noca_engine() -> SaraNocaUnifiedEngine:
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = SaraNocaUnifiedEngine()
    return _SINGLETON
