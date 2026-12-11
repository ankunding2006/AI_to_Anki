"""Generate a standalone local HTML preview page for rapid card inspection."""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path

from .models import CardType, LintIssue, RenderedCard
from .templates import build_css

_CLOZE_PREVIEW_RE = re.compile(r"\{\{c(\d+)::([\s\S]*?)\}\}(?!\})")
_MATH_SEGMENT_RE = re.compile(r"(\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\))")


def _embed_local_images(html_text: str, media_map: dict[str, Path]) -> str:
    """Inline media assets as base64 data URIs so the preview HTML works as a single file."""
    out = html_text
    for fname, path in media_map.items():
        if fname in out and path.exists():
            ext = path.suffix.lower().lstrip(".") or "png"
            mime = "image/webp" if ext == "webp" else f"image/{ext}"
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            out = out.replace(f'src="{fname}"', f'src="data:{mime};base64,{b64}"')
    return out


def _render_cloze_preview(html_text: str) -> str:
    def _math_cloze_repl(m: re.Match[str]) -> str:
        body = m.group(2)
        ans = body.split("::", 1)[0] if "::" in body else body
        return f"\\color{{#1d70b8}}{{\\boxed{{{ans.strip()}}}}}"

    def _html_cloze_repl(m: re.Match[str]) -> str:
        num = m.group(1)
        body = m.group(2)
        if "::" in body:
            ans, hint = body.split("::", 1)
            return f'<span class="cloze" title="c{num} 提示: {html.escape(hint)}">[c{num}: {ans} ({hint})]</span>'
        return f'<span class="cloze" title="c{num}">[c{num}: {body}]</span>'

    parts: list[str] = []
    last = 0
    for mm in _MATH_SEGMENT_RE.finditer(html_text):
        outside = html_text[last : mm.start()]
        parts.append(_CLOZE_PREVIEW_RE.sub(_html_cloze_repl, outside))
        inside = mm.group(0)
        parts.append(_CLOZE_PREVIEW_RE.sub(_math_cloze_repl, inside))
        last = mm.end()
    parts.append(_CLOZE_PREVIEW_RE.sub(_html_cloze_repl, html_text[last:]))
    return "".join(parts)


def generate_preview_html(
    cards: list[RenderedCard],
    output_path: Path,
    issues: list[LintIssue] | None = None,
    theme: str = "minimal",
) -> Path:
    """Write a self-contained HTML preview file with MathJax CDN and interactive card view."""
    css = build_css(theme)
    issues = issues or []

    media_map: dict[str, Path] = {}
    for c in cards:
        for m in c.media:
            media_map[m.filename] = m.path

    cards_html: list[str] = []
    for idx, card in enumerate(cards, start=1):
        front = _embed_local_images(card.front_html, media_map)
        back = _embed_local_images(card.back_html, media_map)
        extra = _embed_local_images(card.extra_html, media_map)

        if card.spec.card_type == CardType.CLOZE:
            front = _render_cloze_preview(front)

        deck_crumbs = " &rsaquo; ".join(
            f"<span class='prettify-subdeck'>{html.escape(p)}</span>"
            for p in card.spec.deck.split("::")
            if p
        )
        cat_badge = (
            f'<span class="ai-category-badge">{html.escape(card.spec.category)}</span>'
            if card.spec.category
            else ""
        )
        type_label = card.spec.card_type.value
        tags_html = "".join(f'<span class="prettify-tag">#{html.escape(t)}</span>' for t in card.spec.tags)
        extra_block = (
            f'<details class="ai-extra-box" open><summary>解析 / 避坑提示</summary><div>{extra}</div></details>'
            if extra
            else ""
        )
        back_block = (
            f'<hr class="prettify-divider"><div class="prettify-field prettify-field--back">{back}</div>'
            if back
            else ""
        )

        cards_html.append(
            f"""<article class="prettify-flashcard preview-card">
  <div class="prettify-header">
    <div class="prettify-deck">{deck_crumbs}</div>
    <div style="display:flex;gap:6px;align-items:center;">
      {cat_badge}
      <span class="ai-category-badge">#{idx} · {html.escape(card.spec.card_id)} ({type_label})</span>
    </div>
  </div>
  <div class="prettify-field prettify-field--front">{front}</div>
  {back_block}
  {extra_block}
  <div class="prettify-tags">{tags_html}</div>
</article>"""
        )

    issues_html = ""
    if issues:
        rows = "".join(f"<li><code>{html.escape(i.format())}</code></li>" for i in issues)
        issues_html = f'<section class="preview-issues"><h3>质检提示 ({len(issues)})</h3><ul>{rows}</ul></section>'

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI_to_Anki 卡片预览 ({len(cards)} 张)</title>
<style>
{css}
body {{ background: #cfd6d8; margin: 0; padding: 16px; font-family: var(--font-family); }}
.preview-topbar {{ max-width: 44em; margin: 0 auto 14px; background: #fff; padding: 12px 16px; border-radius: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }}
.preview-card {{ margin-bottom: 16px; }}
.preview-issues {{ max-width: 44em; margin: 0 auto 14px; background: #fff8c5; border: 1px solid #d4a72c; border-radius: 8px; padding: 10px 14px; font-size: 13.5px; }}
.preview-btn {{ border: 1px solid #d0d7de; background: #f6f8fa; border-radius: 6px; padding: 5px 10px; cursor: pointer; font-size: 13px; }}
body.dark {{ background: #1c1d1f; color: #eaecef; }}
body.dark .preview-topbar {{ background: #26282b; color: #eaecef; }}
</style>
<script>
window.MathJax = {{
  tex: {{ inlineMath: [['\\\\(', '\\\\)']], displayMath: [['\\\\[', '\\\\]']] }}
}};
</script>
<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body class="card">
<header class="preview-topbar">
  <strong>AI_to_Anki 卡片预览 · 共 {len(cards)} 张</strong>
  <div style="display:flex;gap:8px;">
    <button class="preview-btn" onclick="document.body.classList.toggle('night_mode');document.body.classList.toggle('dark');">切换深色/浅色</button>
  </div>
</header>
{issues_html}
{''.join(cards_html)}
<div id="ai-lightbox" class="ai-lightbox" onclick="this.classList.remove('open')">
  <img id="ai-lightbox-img" src="" alt="zoom">
</div>
<script>
document.querySelectorAll('.preview-card img').forEach(function(img) {{
  img.addEventListener('click', function() {{
    document.getElementById('ai-lightbox-img').src = img.src;
    document.getElementById('ai-lightbox').classList.add('open');
  }});
}});
</script>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(doc, encoding="utf-8")
    return output_path
