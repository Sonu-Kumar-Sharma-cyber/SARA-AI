"""ITACHI-derived sub-millisecond English/Hindi/Hinglish intent router, date parser & audio cues.

Ported and adapted under the MIT License from the ITACHI project
(https://github.com/techgptoffical/ITACHI, commit 63225c27faaa5bbaa6f00bf1634b80897f3fd97a,
files: src/Itachi.Core/Mind/Intents.cs and assets/sounds/*.wav).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FastIntent:
    """Zero-LLM sub-millisecond intent match."""
    name: str
    lang: str
    slots: dict[str, str] = field(default_factory=dict)
    confidence: float = 1.0


@dataclass(frozen=True)
class ParsedWhen:
    """Parsed date/time expression from English, Hindi, or Hinglish text."""
    at: datetime | None
    remainder: str
    has_time: bool


_WEEKDAYS: list[tuple[tuple[str, ...], int]] = [
    (("monday", "somvar", "somwar", "सोमवार"), 0),
    (("tuesday", "mangalvar", "mangalwar", "मंगलवार"), 1),
    (("wednesday", "budhvar", "budhwar", "बुधवार"), 2),
    (("thursday", "guruvar", "guruwar", "गुरुवार"), 3),
    (("friday", "shukravar", "shukrawar", "शुक्रवार"), 4),
    (("saturday", "shanivar", "shaniwar", "शनिवार"), 5),
    (("sunday", "ravivar", "raviwar", "itvaar", "रविवार"), 6),
]

_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]

_SMALL_NUMS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "ek": 1, "एक": 1,
    "two": 2, "do": 2, "दो": 2,
    "three": 3, "teen": 3, "तीन": 3,
    "four": 4, "char": 4, "चार": 4,
    "five": 5, "paanch": 5, "panch": 5, "पांच": 5, "पाँच": 5,
    "six": 6, "chhe": 6, "seven": 7, "saat": 7, "सात": 7,
    "ten": 10, "das": 10, "दस": 10,
    "fifteen": 15, "pandrah": 15,
    "twenty": 20, "bees": 20,
    "thirty": 30, "tees": 30,
}

_RE_CLOCK = re.compile(
    r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|baje|बजे|o'?clock)\b",
    re.IGNORECASE,
)
_RE_RELATIVE = re.compile(
    r"\b(?:in |after )?(\d+|a|an|one|two|three|four|five|six|seven|ten|"
    r"ek|do|teen|char|paanch|panch|das|एक|दो|तीन|चार|पांच|पाँच|सात|दस)\s+"
    r"(minutes?|mins?|hours?|days?|weeks?|din|hafte|ghante|minat|दिन|हफ्ते|घंटे|मिनट)"
    r"(?!\w)(?:\s+(?:mein|me|baad|में|बाद))?",
    re.IGNORECASE,
)
_RE_ISO = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
_RE_DATE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|"
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b",
    re.IGNORECASE,
)
_RE_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_RE_HINGLISH_HINT = re.compile(
    r"\b(kholo|khol|karo|ruko|bas|chup|wapas|baje|kal|parso|aaj|kitne|kya|abhi|haan|nahi)\b",
    re.IGNORECASE,
)


def detect_language(text: str) -> str:
    if _RE_DEVANAGARI.search(text):
        return "hi"
    if _RE_HINGLISH_HINT.search(text):
        return "hi-Latn"
    return "en"


def parse_number(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    return _SMALL_NUMS.get(token.lower())


def parse_when(text: str, now: datetime | None = None, day_end: time = time(21, 0)) -> ParsedWhen:
    """Parse English, Hindi, or Hinglish dates/times in sub-millisecond time."""
    ref = now or datetime.now()
    today = ref.date()
    rest = text
    day = None
    parsed_time: time | None = None
    exact: datetime | None = None

    def _cut(m: re.Match[str]) -> None:
        nonlocal rest
        rest = rest[: m.start()] + " " + rest[m.end() :]

    c = _RE_CLOCK.search(rest)
    if c:
        h = int(c.group(1))
        if h <= 24:
            minute = int(c.group(2)) if c.group(2) else 0
            half = c.group(3).lower()
            if half.startswith("p") and h < 12:
                h += 12
            elif half.startswith("a") and h == 12:
                h = 0
            elif half in ("baje", "बजे") and h < 9:
                h += 12
            if h < 24 and minute < 60:
                parsed_time = time(h, minute)
                _cut(c)

    m_iso = _RE_ISO.search(rest)
    if m_iso:
        day = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))).date()
        _cut(m_iso)
    else:
        m_date = _RE_DATE.search(rest)
        if m_date:
            dd = int(m_date.group(1) or m_date.group(4))
            mon_str = (m_date.group(2) or m_date.group(3)).lower()[:3]
            mm = _MONTHS.index(mon_str) + 1
            try:
                cand = datetime(ref.year, mm, dd).date()
                if cand < today - timedelta(days=30):
                    cand = datetime(ref.year + 1, mm, dd).date()
                day = cand
                _cut(m_date)
            except ValueError:
                pass
        else:
            m_rel = _RE_RELATIVE.search(rest)
            if m_rel:
                n = parse_number(m_rel.group(1))
                if n is not None:
                    unit = m_rel.group(2).lower()
                    if unit.startswith("mi") or unit.startswith("मि"):
                        exact = ref + timedelta(minutes=n)
                    elif unit.startswith("ho") or unit.startswith("gh") or unit.startswith("घ"):
                        exact = ref + timedelta(hours=n)
                    elif unit.startswith("w") or unit.startswith("haf") or unit.startswith("ह"):
                        day = today + timedelta(days=7 * n)
                    else:
                        day = today + timedelta(days=n)
                    _cut(m_rel)
            else:
                for pattern, offset in (
                    (r"(?<!\w)(day after tomorrow|parso|परसों)(?!\w)", 2),
                    (r"(?<!\w)(tomorrow|tmrw|kal|कल)(?!\w)", 1),
                    (r"(?<!\w)(today|tonight|aaj|आज)(?!\w)", 0),
                ):
                    mw = re.search(pattern, rest, re.IGNORECASE)
                    if mw:
                        day = today + timedelta(days=offset)
                        _cut(mw)
                        break
                if day is None:
                    for words, dow in _WEEKDAYS:
                        mw = re.search(
                            r"(?<!\w)(next\s+)?(" + "|".join(words) + r")(?!\w)",
                            rest,
                            re.IGNORECASE,
                        )
                        if mw:
                            add = (dow - today.weekday() + 7) % 7
                            day = today + timedelta(days=7 if add == 0 else add)
                            _cut(mw)
                            break

    if exact is None and day is None and parsed_time is None:
        return ParsedWhen(at=None, remainder=text.strip(), has_time=False)

    rest = re.sub(r"\s{2,}", " ", rest).strip(" ,.")
    glue = re.compile(r"(^|\s)(by|on|at|before|for|due|till|until|tak|ko|ke liye|तक|को)$|^(तक|को|tak)\s", re.IGNORECASE)
    prev = None
    while prev != rest:
        prev = rest
        rest = glue.sub(" ", rest).strip(" ,.")

    if exact is not None:
        return ParsedWhen(at=exact, remainder=rest, has_time=True)

    target_dt = datetime.combine(day or today, parsed_time or day_end)
    if day is None and target_dt < ref:
        target_dt += timedelta(days=1)
    return ParsedWhen(at=target_dt, remainder=rest, has_time=parsed_time is not None)


_INTENT_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "stop",
        re.compile(
            r"^(stop[.,]? stop.{0,12}|stop talking|stop|stop it|stop everything|abort|freeze|"
            r"ruko|ruk jao|ruk ja|bas|bas karo|रुको|रुक जाओ|बस|बस करो)[.!]*$",
            re.IGNORECASE,
        ),
    ),
    (
        "resume",
        re.compile(r"^(resume|you can continue|start working again|phir se shuru karo)[.!]*$", re.IGNORECASE),
    ),
    (
        "undo",
        re.compile(r"^(undo|undo that|put it back|wapas karo|वापस करो)[.!]*$", re.IGNORECASE),
    ),
    (
        "quiet.off",
        re.compile(
            r"\b(you can (talk|speak)( again)?|unmute|(quiet|silent|dnd|do not disturb) mode off|"
            r"ab bol sakte ho)\b|(अब बोल सकते हो)",
            re.IGNORECASE,
        ),
    ),
    (
        "quiet.on",
        re.compile(
            r"^(please )?(go to |turn on |enable |start )?(?P<mode>quiet|silent|do not disturb|dnd|privacy|recording|meeting|gaming)"
            r"( mode)?( on| karo| please)?[.!]*$|"
            r"^(be quiet|shut up|chup|chup raho|chup ho jao|चुप|चुप रहो)[.!]*$",
            re.IGNORECASE,
        ),
    ),
    (
        "approve",
        re.compile(
            r"^(yes|ok|okay|haan|ha|ji|approved?|go ahead|do it|kar do|karo|कर दो|करो)[.!]*$",
            re.IGNORECASE,
        ),
    ),
    (
        "decline",
        re.compile(
            r"^(no|decline|cancel that|mat karo|nahi|मत करो|नहीं)[.!]*$",
            re.IGNORECASE,
        ),
    ),
    (
        "profile",
        re.compile(
            r"^(switch to |use |turn on |go )?(the )?(?P<profile>eco|power saving|balanced|performance|full power|rtx|turbo)"
            r" (mode|profile)( on| karo)?[.!]*$",
            re.IGNORECASE,
        ),
    ),
    (
        "time",
        re.compile(
            r"^(what('?s| is) (the )?)?(time|date|day)( is it| now| today)?( right now)?\??$|"
            r"^(kitne baje|kya time|time kya|kitna baja)\b.*|"
            r"^(कितने बजे|टाइम क्या|क्या समय|क्या टाइम)",
            re.IGNORECASE,
        ),
    ),
    (
        "settings.open",
        re.compile(
            r"^(open |show |go to )?(your |sara('s)? |the )?(settings|preferences|options)( kholo| khol do)?[.!]*$|"
            r"^(सेटिंग्स?|सेटिंग) (खोलो|खोल दो)[.!]*$",
            re.IGNORECASE,
        ),
    ),
]


def match_fast_intent(text: str) -> FastIntent | None:
    """Match an everyday command in <0.1 ms with zero LLM call; returns None if uncertain."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    for name, rx in _INTENT_RULES:
        m = rx.match(cleaned) if not rx.pattern.startswith(r"\b") else rx.search(cleaned)
        if m:
            slots = {k: v for k, v in m.groupdict().items() if v is not None}
            return FastIntent(name=name, lang=detect_language(cleaned), slots=slots, confidence=1.0)
    return None


def get_itachi_cue_path(cue: str, project_root: Path | None = None) -> Path | None:
    """Resolve an MIT-licensed ITACHI audio cue WAV under assets/sounds/itachi/."""
    root = project_root or Path(__file__).resolve().parents[2]
    candidate = root / "assets" / "sounds" / "itachi" / f"{cue}.wav"
    return candidate if candidate.exists() else None


def play_itachi_cue(cue: str, project_root: Path | None = None) -> bool:
    """Play a tactile ITACHI sound cue asynchronously on Windows (no-op on headless Linux)."""
    wav = get_itachi_cue_path(cue, project_root=project_root)
    if wav is None:
        return False
    if sys.platform == "win32" and not os.environ.get("SARA_HEADLESS"):
        try:
            import winsound
            winsound.PlaySound(str(wav), winsound.SND_FILENAME | winsound.SND_ASYNC)
            return True
        except Exception:
            return False
    return False
