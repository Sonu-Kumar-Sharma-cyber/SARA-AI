"""Wake-word detector supporting 'Hey SARA', 'Hey Sarah', and Hindi/Hinglish variants."""
from __future__ import annotations

import re

_WAKE_RE = re.compile(r"\b(?:hey|hi|hello|ok(?:ay)?|सुनो|हे)\s+(?:sara|sarah|सारा)\b", re.I)


class WakeWordDetector:
    def detect(self, transcript: str) -> tuple[bool, str]:
        m = _WAKE_RE.search(transcript or "")
        if not m:
            return False, transcript.strip()
        remainder = transcript[m.end():].strip(" ,.:!?-")
        return True, remainder
