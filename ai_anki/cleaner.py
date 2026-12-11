"""Sanitization utilities for NotebookLM / Gemini Markdown outputs."""

from __future__ import annotations

import io
import re
import tokenize

_SPAN_MARKER_RE = re.compile(r"\[span_\d+\]\((?:start|end)_span\)")
_CITE_MARKER_RE = re.compile(
    r"[ \t]*\[\s*cite\s*:\s*\d+(?:\s*[,，\-–]\s*\d+)*\s*\](?!\()",
    re.IGNORECASE,
)
_OUTER_FENCE_CITE_BEFORE_RE = re.compile(
    r"(^|\n)[ \t]*\[\s*cite\s*:\s*\d+(?:\s*[,，\-–]\s*\d+)*\s*\][ \t]*(?=\n?`{4,})",
    re.IGNORECASE,
)
_OUTER_FENCE_CITE_AFTER_RE = re.compile(
    r"(`{4,}[a-zA-Z]*[ \t]*)\[\s*cite\s*:\s*\d+(?:\s*[,，\-–]\s*\d+)*\s*\][ \t]*(?=\n|$)",
    re.IGNORECASE,
)
_SINGLE_OUTER_RE = re.compile(
    r"^(`{4,})(?:markdown|md)?[ \t]*\n([\s\S]*?)\n\1[ \t]*$",
    re.IGNORECASE,
)
_MULTI_OUTER_RE = re.compile(
    r"(^|\n)(`{4,})(?:markdown|md)?[ \t]*\n([\s\S]*?)\n\2(?=[ \t]*(?:\n|$))",
    re.IGNORECASE,
)
_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)[ \t]*\n([\s\S]*?)```")


def unwrap_outer_markdown_fences(raw_text: str) -> str:
    """Unwrap single or multiple 4-backtick outer Markdown fences added by mobile AI apps."""
    text = _SPAN_MARKER_RE.sub("", raw_text.replace("\r\n", "\n").replace("\r", "\n")).strip()
    if not text:
        return ""

    text = _OUTER_FENCE_CITE_BEFORE_RE.sub(r"\1", text)
    text = _OUTER_FENCE_CITE_AFTER_RE.sub(r"\1", text).strip()

    match = _SINGLE_OUTER_RE.match(text)
    if match:
        return match.group(2).strip()

    count = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return ("\n\n" if count > 1 else "") + m.group(3).strip()

    unwrapped = _MULTI_OUTER_RE.sub(_repl, text)
    return unwrapped.strip() if count > 0 else text


def clean_python_code_markers(code: str) -> str:
    """Remove NotebookLM [cite: N] and [span_N] artifacts only inside Python comments and strings."""
    if not code or ("cite" not in code.lower() and "span_" not in code):
        return code

    cleaned = _SPAN_MARKER_RE.sub("", code)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(cleaned).readline))
        out_tokens = []
        changed = False
        for tok in tokens:
            if tok.type in (tokenize.COMMENT, tokenize.STRING):
                new_str = _CITE_MARKER_RE.sub("", tok.string)
                if new_str != tok.string:
                    changed = True
                    tok = tokenize.TokenInfo(tok.type, new_str, tok.start, tok.end, tok.line)
            out_tokens.append(tok)
        if changed:
            cleaned = tokenize.untokenize(out_tokens)
    except tokenize.TokenError:
        pass
    return cleaned


def clean_markdown_text(raw_text: str) -> str:
    """Clean outer fences and NotebookLM/Gemini citation artifacts without corrupting code fences."""
    text = unwrap_outer_markdown_fences(raw_text)
    if not text:
        return ""

    parts: list[str] = []
    last_idx = 0
    for m in _FENCE_RE.finditer(text):
        before = text[last_idx : m.start()]
        parts.append(_CITE_MARKER_RE.sub("", _SPAN_MARKER_RE.sub("", before)))

        lang = (m.group(1) or "").strip()
        code = m.group(2)
        if lang.lower() in ("python", "py", ""):
            code = clean_python_code_markers(code)
        parts.append(f"```{lang}\n{code}```")
        last_idx = m.end()

    tail = text[last_idx:]
    parts.append(_CITE_MARKER_RE.sub("", _SPAN_MARKER_RE.sub("", tail)))
    return "".join(parts).strip()
