"""Markdown -> Anki HTML + MathJax + Cloze + Plot rendering pipeline."""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path
from typing import Callable

import markdown as md_lib

from .models import CardSpec, CardType, MediaAsset, RenderedCard

_FENCE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_+-]*)[ \t]*\n([\s\S]*?)```")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_PLOT_LANG_HINT_RE = re.compile(r"\b(matplotlib|plt|schemdraw|networkx)\b")

# Highlight cloze syntax: ==answer== or ==answer::hint== (non-greedy, single or multi-line inside paragraph)
_HIGHLIGHT_CLOZE_RE = re.compile(r"==(?=\S)([\s\S]*?)(?<=\S)==")
_EXISTING_CLOZE_NUM_RE = re.compile(r"\{\{c(\d+)::")
_CLOZE_FULL_RE = re.compile(r"\{\{c(\d+)::([\s\S]*?)\}\}(?!\})")

# Math expressions (processed after code fences and inline code are masked)
_DISPLAY_DOLLAR_RE = re.compile(r"\$\$([\s\S]+?)\$\$")
_DISPLAY_BRACKET_RE = re.compile(r"\\\[([\s\S]+?)\\\]")
# Inline $...$: avoid matching escaped \$, leading space before closing $, or pure currency like $100
_INLINE_DOLLAR_RE = re.compile(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)(?<!\\)\$")
_INLINE_PAREN_RE = re.compile(r"\\\(([\s\S]+?)\\\)")

_TABLE_WRAP_RE = re.compile(r"(<table>[\s\S]*?</table>)")
_ESCAPED_DOLLAR_RE = re.compile(r"\\\$")
_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\n]+)\)")

PlotCallback = Callable[[str, str, int], list[MediaAsset]]
ImageCallback = Callable[[Path], MediaAsset | None]


def _parse_md_image_target(raw_target: str) -> str:
    s = raw_target.strip()
    if s.startswith("<") and ">" in s:
        return s[1 : s.index(">")].strip()
    # Strip optional title: `path/img.png "title"` or `'title'`
    m = re.match(r'^(\S+)\s+(?:"[^"]*"|\'[^\']*\')$', s)
    return m.group(1) if m else s


def _escape_math_html(expr: str) -> str:
    """Escape <, >, & inside MathJax formulas so Anki HTML never eats inequalities or aligned &."""
    return expr.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _sanitize_cloze_braces(inner: str) -> str:
    """Prevent Anki Cloze parser from breaking on nested LaTeX `}}` inside {{c1::...}}."""
    # Replace consecutive `}}` inside cloze body with `} }` (safe in LaTeX math and text)
    fixed = inner
    while "}}" in fixed:
        fixed = fixed.replace("}}", "} }")
    # If inner ends with `}`, closing `}}` of {{c1::...}} would create `}}}` -> add trailing space
    if fixed.endswith("}"):
        fixed = fixed + " "
    return fixed


def _convert_highlight_cloze(text: str) -> str:
    """Convert ==text== / ==text::hint== into {{cN::...}} without colliding with existing {{cM::...}}."""
    existing_nums = [int(n) for n in _EXISTING_CLOZE_NUM_RE.findall(text)]
    next_num = max(existing_nums, default=0) + 1

    def _repl(m: re.Match[str]) -> str:
        nonlocal next_num
        body = m.group(1).strip()
        # Support ==answer::hint==
        if "::" in body:
            ans, hint = body.split("::", 1)
            out = f"{{{{c{next_num}::{_sanitize_cloze_braces(ans.strip())}::{_sanitize_cloze_braces(hint.strip())}}}}}"
        else:
            out = f"{{{{c{next_num}::{_sanitize_cloze_braces(body)}}}}}"
        next_num += 1
        return out

    return _HIGHLIGHT_CLOZE_RE.sub(_repl, text)


def _protect_math_and_code(
    text: str,
    card_id: str,
    plot_cb: PlotCallback | None,
    collected_media: list[MediaAsset],
    source_file: str = "<memory>",
    image_cb: ImageCallback | None = None,
) -> tuple[str, dict[str, str]]:
    """Mask code blocks, inline code, and math expressions before Markdown -> HTML conversion."""
    tokens: dict[str, str] = {}
    counter = 0
    plot_idx = 0

    def _put(rendered_html: str) -> str:
        nonlocal counter
        key = f"AIANKITOKEN{counter}XEND"
        counter += 1
        tokens[key] = rendered_html
        return key

    # 1. Fenced code blocks (including Python plot blocks)
    def _fence_repl(m: re.Match[str]) -> str:
        nonlocal plot_idx
        lang = (m.group(1) or "").strip().lower()
        code = m.group(2).strip("\n")
        is_plot = lang in ("python", "py", "") and bool(_PLOT_LANG_HINT_RE.search(code))
        if is_plot and plot_cb is not None:
            assets = plot_cb(code, card_id, plot_idx)
            plot_idx += 1
            if assets:
                collected_media.extend(assets)
                imgs_html = "".join(
                    f'<div class="ai-plot"><img src="{html.escape(a.filename)}" alt="diagram" loading="lazy"></div>'
                    for a in assets
                )
                return f"\n\n{_put(imgs_html)}\n\n"
        elif is_plot and plot_cb is None:
            plot_idx += 1

        cls = f' class="language-{html.escape(lang)}"' if lang else ""
        escaped = html.escape(code)
        block_html = f'<pre class="ai-code"><code{cls}>{escaped}</code></pre>'
        return f"\n\n{_put(block_html)}\n\n"

    working = _FENCE_BLOCK_RE.sub(_fence_repl, text)

    # 2. Inline code
    def _inline_code_repl(m: re.Match[str]) -> str:
        return _put(f'<code class="ai-inline-code">{html.escape(m.group(1))}</code>')

    working = _INLINE_CODE_RE.sub(_inline_code_repl, working)

    # 2.5 Markdown images ![alt](path_or_url)
    base_dir = Path(source_file).resolve().parent if source_file and source_file != "<memory>" else Path.cwd()

    def _image_repl(m: re.Match[str]) -> str:
        alt = m.group(1).strip()
        target = _parse_md_image_target(m.group(2))
        if target.startswith(("http://", "https://", "data:")):
            tag = f'<div class="ai-plot"><img src="{html.escape(target)}" alt="{html.escape(alt or "image")}" loading="lazy"></div>'
            return _put(tag)
        if image_cb is not None:
            cand = Path(target)
            resolved = cand if cand.is_absolute() else (base_dir / cand)
            if resolved.is_file():
                asset = image_cb(resolved)
                if asset is not None:
                    collected_media.append(asset)
                    tag = f'<div class="ai-plot"><img src="{html.escape(asset.filename)}" alt="{html.escape(alt or resolved.stem)}" loading="lazy"></div>'
                    return _put(tag)
        return m.group(0)

    working = _MD_IMAGE_RE.sub(_image_repl, working)

    # 3. Highlight Cloze syntax (must run BEFORE math extraction so ==$\frac{1}{2}$== works seamlessly!)
    working = _convert_highlight_cloze(working)

    # 4. Display math $$...$$ and \[...\]
    def _display_math_repl(m: re.Match[str]) -> str:
        expr = _escape_math_html(m.group(1).strip())
        return _put(f'<div class="ai-math-block">\\[{expr}\\]</div>')

    working = _DISPLAY_DOLLAR_RE.sub(_display_math_repl, working)
    working = _DISPLAY_BRACKET_RE.sub(_display_math_repl, working)

    # 5. Inline math $...$ and \(...\)
    def _inline_dollar_repl(m: re.Match[str]) -> str:
        raw_inner = m.group(1)
        # Skip obvious currency like "$100" when purely digits/commas/dots
        if re.fullmatch(r"\d[\d,.]*(?:\s*(?:元|美元|USD|RMB))?", raw_inner.strip()):
            return m.group(0)
        expr = _escape_math_html(raw_inner.strip())
        return _put(f"\\({expr}\\)")

    def _inline_paren_repl(m: re.Match[str]) -> str:
        expr = _escape_math_html(m.group(1).strip())
        return _put(f"\\({expr}\\)")

    working = _INLINE_DOLLAR_RE.sub(_inline_dollar_repl, working)
    working = _INLINE_PAREN_RE.sub(_inline_paren_repl, working)

    # Unescape literal \$ outside math
    working = _ESCAPED_DOLLAR_RE.sub("$", working)

    return working, tokens


def _restore_tokens(html_text: str, tokens: dict[str, str]) -> str:
    # Repeat until all nested tokens (if any) are restored
    out = html_text
    for key, val in tokens.items():
        out = out.replace(key, val)
    return out


_TABLE_DELIM_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


def _ensure_blank_line_before_tables(text: str) -> str:
    """Insert a blank line before Markdown pipe tables that immediately follow a prose line."""
    lines = text.splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        if (
            i + 1 < len(lines)
            and "|" in line
            and _TABLE_DELIM_RE.match(lines[i + 1])
            and out
            and out[-1].strip()
            and "|" not in out[-1]
        ):
            out.append("")
        out.append(line)
    return "\n".join(out)


def render_fragment(
    md_text: str,
    card_id: str,
    plot_cb: PlotCallback | None = None,
    collected_media: list[MediaAsset] | None = None,
    source_file: str = "<memory>",
    image_cb: ImageCallback | None = None,
) -> str:
    """Render a Markdown fragment (front, back, or extra) to Anki-safe HTML."""
    if not md_text.strip():
        return ""

    media_list = collected_media if collected_media is not None else []
    masked, tokens = _protect_math_and_code(
        md_text,
        card_id,
        plot_cb,
        media_list,
        source_file=source_file,
        image_cb=image_cb,
    )
    masked = _ensure_blank_line_before_tables(masked)

    # Run Python-Markdown with safe extensions
    rendered = md_lib.markdown(
        masked,
        extensions=["tables", "sane_lists", "nl2br"],
        output_format="html",
    )

    # Wrap tables for horizontal scroll on narrow mobile screens
    rendered = _TABLE_WRAP_RE.sub(r'<div class="ai-table-wrap">\1</div>', rendered)

    # Fix cloze brace collisions safely BEFORE restoring tokens (while inner math is still a safe token)
    # Wait: if we sanitize the restored token value for any cloze wrapper that contains it:
    def _safe_cloze_restore(m: re.Match[str]) -> str:
        num = m.group(1)
        body = _restore_tokens(m.group(2), tokens)
        if "::" in body:
            ans, hint = body.split("::", 1)
            return f"{{{{c{num}::{_sanitize_cloze_braces(ans)}::{_sanitize_cloze_braces(hint)}}}}}"
        return f"{{{{c{num}::{_sanitize_cloze_braces(body)}}}}}"

    rendered = _CLOZE_FULL_RE.sub(_safe_cloze_restore, rendered)
    rendered = _restore_tokens(rendered, tokens)
    return rendered.strip()


def compute_card_hash(card: RenderedCard) -> str:
    """Compute a stable SHA-256 hash of rendered card content and metadata for incremental sync."""
    h = hashlib.sha256()
    h.update(card.spec.card_type.value.encode("utf-8"))
    h.update(b"\x00")
    h.update(card.spec.deck.encode("utf-8"))
    h.update(b"\x00")
    h.update(card.spec.category.encode("utf-8"))
    h.update(b"\x00")
    h.update(",".join(sorted(card.spec.tags)).encode("utf-8"))
    h.update(b"\x00")
    h.update(card.front_html.encode("utf-8"))
    h.update(b"\x00")
    h.update(card.back_html.encode("utf-8"))
    h.update(b"\x00")
    h.update(card.extra_html.encode("utf-8"))
    for m in sorted(card.media, key=lambda x: x.filename):
        h.update(b"\x00")
        h.update(m.filename.encode("utf-8"))
    return h.hexdigest()


def render_card(
    spec: CardSpec,
    plot_cb: PlotCallback | None = None,
    image_cb: ImageCallback | None = None,
) -> RenderedCard:
    """Render a full CardSpec into a RenderedCard."""
    media: list[MediaAsset] = []
    front_html = render_fragment(
        spec.front_md,
        spec.card_id,
        plot_cb=plot_cb,
        collected_media=media,
        source_file=spec.source_file,
        image_cb=image_cb,
    )
    back_html = render_fragment(
        spec.back_md,
        spec.card_id,
        plot_cb=plot_cb,
        collected_media=media,
        source_file=spec.source_file,
        image_cb=image_cb,
    )
    extra_html = render_fragment(
        spec.extra_md,
        spec.card_id,
        plot_cb=plot_cb,
        collected_media=media,
        source_file=spec.source_file,
        image_cb=image_cb,
    )

    rendered = RenderedCard(
        spec=spec,
        front_html=front_html,
        back_html=back_html,
        extra_html=extra_html,
        media=media,
    )
    rendered.content_hash = compute_card_hash(rendered)
    return rendered
