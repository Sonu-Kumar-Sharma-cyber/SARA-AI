"""SARA v7.0 Study & Exam Engine (Hinglish Flashcards, Safe Numerical Solver & Weak-Topic Revision)."""
from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass
from typing import Any


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


@dataclass(frozen=True)
class Flashcard:
    topic: str
    question: str
    answer_hinglish: str


class StudyExamEngine:
    """Generates Hinglish flashcards, safe step-by-step numericals, and weak-topic schedules."""

    def __init__(self) -> None:
        self._topic_scores: dict[str, list[bool]] = {}

    @staticmethod
    def generate_flashcards(notes_text: str, *, max_cards: int = 8) -> list[Flashcard]:
        cards: list[Flashcard] = []
        for raw in (notes_text or "").splitlines():
            line = raw.strip(" -•*\t")
            if not line or len(line) < 12:
                continue
            m = re.match(r"^([^:–-]{3,48})\s*[:–-]\s*(.{8,})$", line)
            if m:
                term, desc = m.group(1).strip(), m.group(2).strip()
                cards.append(
                    Flashcard(
                        topic=term,
                        question=f"{term} kya hota hai? Short mein samjhao.",
                        answer_hinglish=f"{term}: {desc}",
                    )
                )
            if len(cards) >= max_cards:
                break
        return cards

    def record_quiz_result(self, topic: str, correct: bool) -> None:
        key = (topic or "general").strip()
        self._topic_scores.setdefault(key, []).append(bool(correct))

    def revision_schedule(self) -> list[dict[str, Any]]:
        """Prioritize weakest topics first for exam revision."""
        plan: list[dict[str, Any]] = []
        for topic, outcomes in self._topic_scores.items():
            acc = sum(1 for x in outcomes if x) / max(1, len(outcomes))
            urgency = "High (Revise Today)" if acc < 0.6 else ("Medium (Revise in 2 days)" if acc < 0.85 else "Low (Quick Recap)")
            plan.append({"topic": topic, "accuracy_pct": round(acc * 100, 1), "attempts": len(outcomes), "priority": urgency})
        plan.sort(key=lambda x: x["accuracy_pct"])
        return plan

    @classmethod
    def solve_numerical(cls, expression: str) -> dict[str, Any]:
        """Safe AST-based arithmetic solver (zero eval) with step-by-step Hinglish explanation."""
        expr = (expression or "").strip()
        if not expr or len(expr) > 120:
            raise ValueError("Expression must be 1..120 characters.")
        tree = ast.parse(expr, mode="eval")
        steps: list[str] = []

        def _eval(node: ast.AST) -> float:
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return float(node.value)
            if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
                val = _SAFE_OPS[type(node.op)](_eval(node.operand))
                return float(val)
            if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
                left = _eval(node.left)
                right = _eval(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 12:
                    raise ValueError("Exponent too large for safe evaluation.")
                val = float(_SAFE_OPS[type(node.op)](left, right))
                steps.append(f"{left:g} {type(node.op).__name__} {right:g} = {val:g}")
                return val
            raise ValueError("Only basic arithmetic numbers and operators are allowed.")

        result = _eval(tree)
        return {
            "expression": expr,
            "result": int(result) if result.is_integer() else round(result, 6),
            "steps": steps,
            "summary_hinglish": f"`{expr}` ka answer **{int(result) if result.is_integer() else round(result, 6)}** hai.",
        }
