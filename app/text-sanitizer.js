/**
 * SARA v9.0 End-to-End Frontend Text Sanitizer (CommonJS + Browser UMD)
 *
 * Fixes visible square-bracket artifacts, `[object Object]`, raw JSON/array
 * dumps, `<think>` blocks, internal tool tokens, model special tokens, broken
 * citation wrappers, and HTML entities (`&amp;`, `&#39;`, etc.) across chat,
 * streaming, research HUD, tool outputs, errors, and voice transcripts —
 * WITHOUT globally stripping legitimate `[` or `]` in Markdown links, code
 * (`arr[0]`), math (`[a, b]`), or valid citations (`[1]`, `[1.2]`).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.SaraTextSanitizer = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const THINK_BLOCK_RE = /<think>[\s\S]*?(?:<\/think>|$)/gi;
  const TOOL_BLOCK_RE =
    /(?:<tool_call>[\s\S]*?(?:<\/tool_call>|$)|<tool_response>[\s\S]*?(?:<\/tool_response>|$)|\[TOOL_CALL\][\s\S]*?(?:\[\/TOOL_CALL\]|$)|\[INST\][\s\S]*?(?:\[\/INST\]|$))/gi;
  const SPECIAL_TOKENS_RE =
    /<\|im_start\|>(?:assistant|user|system)?[ \t]*\n?|<\|(?:im_end|eot_id|start_header_id|end_header_id|assistant|user|system|endoftext|finetune_right_pad_id)\|>|<\/?s>|\[\/?SYS\]|\[\/?ASSISTANT\]/gi;
  const PARTIAL_STREAM_TAIL_RE = /(?:<think[^>]*|<\|[a-z_]*|\[TOOL_CALL[^\]]*)$/i;
  const OBJECT_OBJECT_RE = /(?:\[object Object\](?:\s*,\s*)?)+/g;
  const EMPTY_BRACKETS_RE = /(?<!\w)\[\s*\](?!\s*\()/g;
  const DOUBLE_BRACKET_CITE_RE = /\[\[(\d+(?:\.\d+)*)\]\]/g;
  const BROKEN_CITE_WRAPPER_RE = /\[(?:cite|citation|source|ref):\s*([^\]]+)\]/gi;
  const CODE_SPLIT_RE = /(```[\s\S]*?```|`[^`\n]+`)/g;

  const HTML_ENTITY_MAP = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&#x27;": "'",
    "&apos;": "'",
    "&nbsp;": " ",
  };

  function decodeHtmlEntities(str) {
    return String(str)
      .replace(/&(amp|lt|gt|quot|apos|nbsp|#39|#x27);/gi, (m) => HTML_ENTITY_MAP[m.toLowerCase()] || m)
      .replace(/&#(\d+);/g, (_m, dec) => {
        const code = Number(dec);
        return Number.isFinite(code) && code > 0 && code < 0x10ffff ? String.fromCodePoint(code) : _m;
      })
      .replace(/&#x([0-9a-f]+);/gi, (_m, hex) => {
        const code = parseInt(hex, 16);
        return Number.isFinite(code) && code > 0 && code < 0x10ffff ? String.fromCodePoint(code) : _m;
      });
  }

  function unwrapSerialized(text) {
    const trimmed = String(text || "").trim();
    if (!trimmed) return "";
    if (
      (trimmed.startsWith("[") && trimmed.endsWith("]")) ||
      (trimmed.startsWith("{") && trimmed.endsWith("}"))
    ) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          const parts = [];
          for (const item of parsed) {
            if (item && typeof item === "object") {
              if (typeof item.text === "string") parts.push(item.text);
              else if (typeof item.content === "string") parts.push(item.content);
              else if (typeof item.message === "string") parts.push(item.message);
              else {
                const kv = Object.entries(item)
                  .filter(([, v]) => v !== null && v !== undefined && v !== "")
                  .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`)
                  .join(", ");
                if (kv) parts.push(kv);
              }
            } else if (item !== null && item !== undefined && item !== "") {
              parts.push(String(item));
            }
          }
          return parts.join("\n");
        }
        if (parsed && typeof parsed === "object") {
          for (const k of ["text", "content", "message", "answer", "error"]) {
            if (typeof parsed[k] === "string") return parsed[k];
          }
        }
      } catch (_) {
        return text;
      }
    }
    return text;
  }

  function cleanNonCodeSegment(seg, isStreaming) {
    let s = String(seg || "");
    s = s.replace(THINK_BLOCK_RE, "");
    s = s.replace(TOOL_BLOCK_RE, "");
    s = s.replace(SPECIAL_TOKENS_RE, "");
    if (isStreaming) {
      s = s.replace(PARTIAL_STREAM_TAIL_RE, "");
    }
    s = s.replace(OBJECT_OBJECT_RE, "");
    s = s.replace(DOUBLE_BRACKET_CITE_RE, "[$1]");
    s = s.replace(BROKEN_CITE_WRAPPER_RE, (_m, inner) => `[${String(inner).trim()}]`);
    s = s.replace(EMPTY_BRACKETS_RE, "");
    s = decodeHtmlEntities(s);
    s = s.replace(/[ \t]{2,}/g, " ");
    s = s.replace(/\n{3,}/g, "\n\n");
    return s;
  }

  function sanitizeText(value, options) {
    const opts = options || {};
    const isStreaming = Boolean(opts.isStreaming);
    if (value === null || value === undefined) return "";

    let raw;
    if (typeof value === "object") {
      try {
        raw = unwrapSerialized(JSON.stringify(value));
      } catch (_) {
        raw = "";
      }
    } else {
      raw = unwrapSerialized(String(value));
    }

    const parts = raw.split(CODE_SPLIT_RE);
    const out = parts.map((part, idx) => {
      if (idx % 2 === 1) {
        return part.replace(OBJECT_OBJECT_RE, "").replace(SPECIAL_TOKENS_RE, "");
      }
      return cleanNonCodeSegment(part, isStreaming);
    });

    const joined = out.join("");
    return isStreaming ? joined : joined.trim();
  }

  function sanitizeStreamChunk(accumulated, nextChunk) {
    const combined = String(accumulated || "") + String(nextChunk || "");
    return {
      accumulated: combined,
      display: sanitizeText(combined, { isStreaming: true }),
    };
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  return {
    sanitizeText,
    sanitizeStreamChunk,
    decodeHtmlEntities,
    escapeHtml,
  };
});
