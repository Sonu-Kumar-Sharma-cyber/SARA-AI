"""SARA v8.0 Interactive Coding Mentor & Resume/Interview Prep Assistant."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


class InteractiveCodingMentor:
    """Provides step-by-step Hinglish loop dry-runs and practice viva/interview questions."""

    @staticmethod
    def dry_run_for_loop(start: int, stop: int, step: int = 1, *, accumulator: str = "sum") -> dict[str, Any]:
        if step == 0 or abs(stop - start) > 50:
            raise ValueError("Keep dry-run range within 50 iterations with non-zero step.")
        trace: list[dict[str, Any]] = []
        acc = 0
        for idx, i in enumerate(range(start, stop, step), start=1):
            acc += i
            trace.append({"iteration": idx, "i": i, accumulator: acc})
        return {
            "iterations": len(trace),
            "trace": trace,
            "summary_hinglish": f"Loop {len(trace)} baar chala; final {accumulator} = {acc}.",
        }

    @staticmethod
    def viva_questions(topic: str) -> list[dict[str, str]]:
        t = (topic or "Java").strip()
        return [
            {"q": f"{t} mein sabse common runtime error kya hota hai aur usse kaise prevent karte hain?", "level": "core"},
            {"q": f"Real project mein aapne {t} kahan use kiya aur uska trade-off kya tha?", "level": "applied"},
            {"q": f"{t} ke performance ko 8 GB RAM system par kaise optimize karoge?", "level": "systems"},
        ]


class ResumeInterviewAssistant:
    """Generates resume impact bullets from local Git history and scores mock interview answers."""

    @staticmethod
    def resume_bullets_from_git(repo_path: str | Path, *, limit: int = 5) -> list[str]:
        res = subprocess.run(
            ["git", "-C", str(repo_path), "log", f"-{max(1, int(limit))}", "--pretty=format:%s"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if res.returncode != 0:
            return []
        bullets: list[str] = []
        for msg in res.stdout.splitlines():
            clean = msg.strip()
            if clean:
                bullets.append(f"Engineered & delivered: {clean}")
        return bullets

    @staticmethod
    def evaluate_mock_answer(answer: str, expected_keywords: list[str]) -> dict[str, Any]:
        low = (answer or "").lower()
        hit = [kw for kw in expected_keywords if kw.lower() in low]
        missing = [kw for kw in expected_keywords if kw.lower() not in low]
        score = round((len(hit) / max(1, len(expected_keywords))) * 100)
        feedback = (
            "Strong structured answer!"
            if score >= 80
            else f"Achha start hai — agle attempt mein {', '.join(missing[:3])} bhi mention karo."
        )
        return {"score_pct": score, "matched": hit, "missing": missing, "feedback_hinglish": feedback}
