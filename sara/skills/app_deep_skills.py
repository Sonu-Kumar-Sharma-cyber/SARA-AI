"""SARA v8.0 App-Specific Deep Skills (VS Code Line Jump, Assignment Formatter Audit, CSV/Sheet Formula Verifier)."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any


class AppDeepSkills:
    """End-to-end bounded productivity skills beyond merely launching applications."""

    @staticmethod
    def vscode_goto_command(file_path: str | Path, line: int = 1, column: int = 1) -> list[str]:
        """Build a verified VS Code CLI argument vector to open a file at exact file:line:col."""
        p = Path(file_path).resolve()
        return ["code", "--reuse-window", "--goto", f"{p}:{max(1, int(line))}:{max(1, int(column))}"]

    @staticmethod
    def audit_assignment_markdown(text: str) -> dict[str, Any]:
        """Check student assignment / report formatting (title, headings, word count, placeholders)."""
        lines = [l.rstrip() for l in (text or "").splitlines()]
        words = re.findall(r"\b\w+\b", text or "")
        has_h1 = any(l.startswith("# ") for l in lines)
        h2_count = sum(1 for l in lines if l.startswith("## "))
        placeholders = re.findall(r"\[(?:TBD|TODO|Insert [^\]]+|XX)\]", text or "", re.I)
        issues: list[str] = []
        if not has_h1:
            issues.append("Missing main title (# Heading 1).")
        if h2_count < 2:
            issues.append("Add at least 2 section headings (##) for clean structure.")
        if placeholders:
            issues.append(f"Unfilled placeholders found: {', '.join(placeholders[:4])}")
        return {
            "ok": len(issues) == 0,
            "word_count": len(words),
            "heading_count": h2_count + (1 if has_h1 else 0),
            "issues": issues,
        }

    @staticmethod
    def verify_csv_totals(csv_path: str | Path, *, amount_column: str = "Amount") -> dict[str, Any]:
        """Verify numeric integrity, missing values, and column sum in a CSV/sheet export."""
        p = Path(csv_path)
        rows = 0
        total = 0.0
        bad_rows: list[int] = []
        with p.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=2):
                rows += 1
                raw = (row.get(amount_column) or "").strip().replace(",", "").replace("$", "").replace("₹", "")
                try:
                    total += float(raw)
                except ValueError:
                    bad_rows.append(idx)
        return {
            "ok": len(bad_rows) == 0,
            "rows_checked": rows,
            "column": amount_column,
            "sum": round(total, 2),
            "invalid_rows": bad_rows,
        }
