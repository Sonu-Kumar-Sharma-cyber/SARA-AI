"""End-to-End Text Sanitizer for SARA v9.0.

Fixes visible square-bracket artifacts, `[object Object]`, raw JSON/array dumps,
`<think>...</think>` blocks, internal tool-call tokens, model special tokens,
broken citation wrappers, and unescaped HTML entities across chat, streaming,
research, tool outputs, errors, and voice transcripts — WITHOUT globally
stripping legitimate `[` or `]` in Markdown links, code (`arr[0]`), math
(`[a, b]`), or valid numeric citations (`[1]`, `[1.2]`).
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Tuple

_THINK_BLOCK_RE = re.compile(r"<think>.*?(?:</think>|$)", re.S | re.I)
_TOOL_BLOCK_RE = re.compile(
    r"(?:<tool_call>.*?(?:</tool_call>|$)|<tool_response>.*?(?:</tool_response>|$)|"
    r"\[TOOL_CALL\].*?(?:\[/TOOL_CALL\]|$)|\[INST\].*?(?:\[/INST\]|$))",
    re.S | re.I,
)
_SPECIAL_TOKENS_RE = re.compile(
    r"<\|im_start\|>(?:assistant|user|system)?[ \t]*\n?|<\|(?:im_end|eot_id|start_header_id|end_header_id|assistant|user|system|endoftext|finetune_right_pad_id)\|>|"
    r"</?s>|\[/?SYS\]|\[/?ASSISTANT\]",
    re.I,
)
_PARTIAL_STREAM_TAIL_RE = re.compile(r"(?:<think[^>]*|<\|[a-z_]*|\[TOOL_CALL[^\]]*)$", re.I)
_OBJECT_OBJECT_RE = re.compile(r"(?:\[object Object\](?:\s*,\s*)?)+")
_EMPTY_BRACKETS_RE = re.compile(r"(?<!\w)\[\s*\](?!\s*\()")
_DOUBLE_BRACKET_CITATION_RE = re.compile(r"\[\[(\d+(?:\.\d+)*)\]\]")
_BROKEN_CITATION_WRAPPER_RE = re.compile(r"\[(?:cite|citation|source|ref):\s*([^\]]+)\]", re.I)
_FENCED_CODE_SPLIT_RE = re.compile(r"(```[\s\S]*?```|`[^`\n]+`)")


def _try_unwrap_serialized_structure(text: str) -> str:
    """Convert raw leaked JSON arrays/objects into readable text without touching normal prose."""
    stripped = text.strip()
    if not stripped:
        return text
    if (stripped.startswith("[") and stripped.endswith("]")) or (stripped.startswith("{") and stripped.endswith("}")):
        try:
            parsed = json.loads(stripped)
        except Exception:
            return text
        if isinstance(parsed, list):
            parts = []
            for item in parsed:
                if isinstance(item, dict):
                    if "text" in item:
                        parts.append(str(item["text"]))
                    elif "content" in item:
                        parts.append(str(item["content"]))
                    elif "message" in item:
                        parts.append(str(item["message"]))
                    else:
                        kv = ", ".join(f"{k}: {v}" for k, v in item.items() if v not in (None, ""))
                        if kv:
                            parts.append(kv)
                elif item not in (None, ""):
                    parts.append(str(item))
            return "\n".join(parts) if parts else ""
        if isinstance(parsed, dict):
            for key in ("text", "content", "message", "answer", "error"):
                if key in parsed and isinstance(parsed[key], str):
                    return parsed[key]
    return text


def _clean_non_code_segment(seg: str, *, is_streaming: bool = False) -> str:
    s = _THINK_BLOCK_RE.sub("", seg)
    s = _TOOL_BLOCK_RE.sub("", s)
    s = _SPECIAL_TOKENS_RE.sub("", s)
    if is_streaming:
        s = _PARTIAL_STREAM_TAIL_RE.sub("", s)

    # Remove leaked [object Object]
    s = _OBJECT_OBJECT_RE.sub("", s)

    # Normalize broken double-bracket citations [[1]] -> [1] and [cite: 1] -> [1]
    s = _DOUBLE_BRACKET_CITATION_RE.sub(r"[\1]", s)
    s = _BROKEN_CITATION_WRAPPER_RE.sub(lambda m: f"[{m.group(1).strip()}]", s)

    # Remove orphaned empty [] outside code/links (keep arr[] or []())
    s = _EMPTY_BRACKETS_RE.sub("", s)

    # Decode HTML entities like &amp;, &#39;, &quot;, &lt;, &gt;
    s = html.unescape(s)

    # Collapse excess spaces without destroying newlines or indentation
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s


def sanitize_text(value: Any, *, is_streaming: bool = False) -> str:
    """Sanitize any model/tool/error output for safe, artifact-free display in SARA UI."""
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        raw = _try_unwrap_serialized_structure(json.dumps(value, ensure_ascii=False))
    else:
        raw = _try_unwrap_serialized_structure(str(value))

    # Split around fenced/inline code so code brackets like arr[0], x[i], dict["k"] stay untouched.
    parts = _FENCED_CODE_SPLIT_RE.split(raw)
    cleaned_parts = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            # Inside code block or inline code: only strip [object Object] / special tokens, keep brackets intact.
            cleaned_parts.append(_SPECIAL_TOKENS_RE.sub("", _OBJECT_OBJECT_RE.sub("", part)))
        else:
            cleaned_parts.append(_clean_non_code_segment(part, is_streaming=is_streaming))

    result = "".join(cleaned_parts)
    return result if is_streaming else result.strip()


def sanitize_stream_chunk(accumulated: str, next_chunk: str) -> Tuple[str, str]:
    """Safely append a streaming chunk and return (new_accumulated, display_text)."""
    combined = (accumulated or "") + (next_chunk or "")
    display = sanitize_text(combined, is_streaming=True)
    return combined, display


def sanitize_payload(obj: Any) -> Any:
    """Recursively sanitize string leaves in a response dict/list."""
    if isinstance(obj, str):
        return sanitize_text(obj)
    if isinstance(obj, list):
        return [sanitize_payload(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_payload(v) for k, v in obj.items()}
    return obj
