"""Anki Note Type models & mobile-optimized Prettify CSS/HTML templates."""

from __future__ import annotations

from dataclasses import dataclass

# Fixed deterministic model IDs for AI_to_Anki (distinct from anki-prettify & Anki built-ins)
BASIC_MODEL_ID = 1791204101
REVERSE_MODEL_ID = 1791204102
CLOZE_MODEL_ID = 1791204103

BASIC_MODEL_NAME = "AI-Anki Prettify Basic"
REVERSE_MODEL_NAME = "AI-Anki Prettify Reverse"
CLOZE_MODEL_NAME = "AI-Anki Prettify Cloze"


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg_light: str
    card_light: str
    text_light: str
    faint_light: str
    divider_light: str
    tag_bg_light: str
    cloze_light: str
    accent_light: str
    extra_bg_light: str
    code_bg_light: str
    bg_dark: str
    card_dark: str
    text_dark: str
    faint_dark: str
    divider_dark: str
    tag_bg_dark: str
    cloze_dark: str
    accent_dark: str
    extra_bg_dark: str
    code_bg_dark: str


THEMES: dict[str, ThemePalette] = {
    "minimal": ThemePalette(
        name="minimal",
        bg_light="#cfd6d8",
        card_light="#ffffff",
        text_light="#24292f",
        faint_light="#57606a",
        divider_light="#d0d7de",
        tag_bg_light="#eef2f5",
        cloze_light="#1d70b8",
        accent_light="#2a70a2",
        extra_bg_light="#f6f8fa",
        code_bg_light="#f3f5f7",
        bg_dark="#1c1d1f",
        card_dark="#26282b",
        text_dark="#eaecef",
        faint_dark="#a7b0ba",
        divider_dark="#3a3d42",
        tag_bg_dark="#34373c",
        cloze_dark="#7dd3fc",
        accent_dark="#60a5fa",
        extra_bg_dark="#1f2124",
        code_bg_dark="#1a1c1e",
    ),
    "nord": ThemePalette(
        name="nord",
        bg_light="#d8dee9",
        card_light="#eceff4",
        text_light="#2e3440",
        faint_light="#4c566a",
        divider_light="#c8d0df",
        tag_bg_light="#e5e9f0",
        cloze_light="#5e81ac",
        accent_light="#5e81ac",
        extra_bg_light="#e5e9f0",
        code_bg_light="#e5e9f0",
        bg_dark="#242933",
        card_dark="#2e3440",
        text_dark="#eceff4",
        faint_dark="#d8dee9",
        divider_dark="#434c5e",
        tag_bg_dark="#3b4252",
        cloze_dark="#88c0d0",
        accent_dark="#81a1c1",
        extra_bg_dark="#272c36",
        code_bg_dark="#232831",
    ),
    "dracula": ThemePalette(
        name="dracula",
        bg_light="#e4e4ec",
        card_light="#ffffff",
        text_light="#282a36",
        faint_light="#6272a4",
        divider_light="#d8d8e6",
        tag_bg_light="#f1f1f7",
        cloze_light="#7c3aed",
        accent_light="#6272a4",
        extra_bg_light="#f8f8fb",
        code_bg_light="#f3f3f8",
        bg_dark="#1e1f29",
        card_dark="#282a36",
        text_dark="#f8f8f2",
        faint_dark="#bd93f9",
        divider_dark="#44475a",
        tag_bg_dark="#363949",
        cloze_dark="#8be9fd",
        accent_dark="#ff79c6",
        extra_bg_dark="#21222c",
        code_bg_dark="#1b1c24",
    ),
}


def build_css(theme_name: str = "minimal") -> str:
    """Return responsive mobile-first Prettify CSS with MathJax scroll, dark-mode plots, and lightbox."""
    t = THEMES.get(theme_name, THEMES["minimal"])
    return f"""/* AI-Anki Prettify ({t.name}) - Mobile & STEM Optimized */
:root {{
  --card-max-width: 44em;
  --font-size-regular: 16px;
  --font-size-small: 13.5px;
  --font-family: "Inter", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}}

.card {{
  background-color: {t.bg_light};
  --text-fg: {t.text_light};
  --text-fg-faint: {t.faint_light};
  --card-bg: {t.card_light};
  --divider: {t.divider_light};
  --tag-bg: {t.tag_bg_light};
  --cloze-fg: {t.cloze_light};
  --accent-fg: {t.accent_light};
  --extra-bg: {t.extra_bg_light};
  --code-bg: {t.code_bg_light};
  margin: 0;
  padding: 8px;
  cursor: default;
}}

.card.night_mode, .nightMode .card {{
  background-color: {t.bg_dark};
  --text-fg: {t.text_dark};
  --text-fg-faint: {t.faint_dark};
  --card-bg: {t.card_dark};
  --divider: {t.divider_dark};
  --tag-bg: {t.tag_bg_dark};
  --cloze-fg: {t.cloze_dark};
  --accent-fg: {t.accent_dark};
  --extra-bg: {t.extra_bg_dark};
  --code-bg: {t.code_bg_dark};
}}

.prettify-flashcard {{
  background-color: var(--card-bg);
  border-radius: 10px;
  border: 1px solid var(--divider);
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.08);
  color: var(--text-fg);
  font-family: var(--font-family);
  font-size: var(--font-size-regular);
  line-height: 1.65;
  margin: 0 auto;
  max-width: var(--card-max-width);
  text-align: left;
  padding: 16px 20px;
  box-sizing: border-box;
  overflow-wrap: break-word;
}}

.mobile .prettify-flashcard {{
  padding: 12px 14px;
  border-radius: 8px;
}}

.prettify-header {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}}

.prettify-deck {{
  color: var(--text-fg-faint);
  font-size: var(--font-size-small);
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
}}

.prettify-subdeck {{
  text-decoration: none;
  border-bottom: 1px dotted var(--divider);
}}

.ai-category-badge {{
  font-size: 12px;
  font-weight: 600;
  color: var(--accent-fg);
  background: var(--tag-bg);
  border: 1px solid var(--divider);
  border-radius: 999px;
  padding: 2px 10px;
  white-space: nowrap;
}}

.prettify-field {{
  margin: 6px 0;
}}

.prettify-field p {{
  margin: 0.45em 0;
}}

.prettify-field ul, .prettify-field ol {{
  margin: 0.45em 0;
  padding-left: 1.4em;
}}

.prettify-field li {{
  margin: 0.25em 0;
}}

.prettify-field--back {{
  font-size: 15.5px;
}}

.prettify-divider {{
  border: none;
  border-bottom: 1.5px dashed var(--divider);
  margin: 14px 0;
}}

.cloze {{
  color: var(--cloze-fg);
  font-weight: 700;
  background: var(--tag-bg);
  padding: 0 4px;
  border-radius: 4px;
}}

/* MathJax mobile-safe horizontal scrolling */
.ai-math-block {{
  overflow-x: auto;
  overflow-y: hidden;
  max-width: 100%;
  padding: 4px 0;
  margin: 6px 0;
  -webkit-overflow-scrolling: touch;
}}

mjx-container[display="true"] {{
  overflow-x: auto;
  overflow-y: hidden;
  max-width: 100%;
}}

/* Code blocks */
.ai-inline-code {{
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.88em;
  background: var(--code-bg);
  padding: 1px 5px;
  border-radius: 4px;
  border: 1px solid var(--divider);
}}

.ai-code {{
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13px;
  line-height: 1.45;
  background: var(--code-bg);
  border: 1px solid var(--divider);
  border-radius: 6px;
  padding: 10px 12px;
  overflow-x: auto;
  white-space: pre;
  margin: 8px 0;
}}

/* Tables */
.ai-table-wrap {{
  width: 100%;
  overflow-x: auto;
  margin: 8px 0;
  -webkit-overflow-scrolling: touch;
}}

table {{
  border-collapse: collapse;
  width: 100%;
  font-size: 14px;
}}

th, td {{
  border: 1px solid var(--divider);
  padding: 6px 9px;
  text-align: left;
}}

thead th {{
  background: var(--extra-bg);
  font-weight: 600;
}}

/* Plot & circuit diagrams: bright pure-white stage even in dark mode */
.ai-plot {{
  background: #ffffff;
  border: 1px solid var(--divider);
  border-radius: 8px;
  padding: 6px;
  margin: 10px auto;
  text-align: center;
}}

.ai-plot img, .prettify-field img {{
  display: block;
  margin: 0 auto;
  max-width: 100%;
  height: auto;
  border-radius: 4px;
  cursor: zoom-in;
}}

/* Extra / Pitfall / Hint box */
.ai-extra-box {{
  margin-top: 12px;
  background: var(--extra-bg);
  border-left: 3.5px solid var(--accent-fg);
  border-radius: 6px;
  padding: 8px 12px;
  font-size: 14px;
}}

.ai-extra-box summary {{
  cursor: pointer;
  font-weight: 600;
  color: var(--accent-fg);
  margin-bottom: 4px;
}}

.prettify-tags {{
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px solid var(--divider);
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}}

.prettify-tag {{
  background: var(--tag-bg);
  color: var(--text-fg-faint);
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
}}

/* Lightbox modal for tapping diagrams on AnkiDroid */
.ai-lightbox {{
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.85);
  z-index: 9999;
  align-items: center;
  justify-content: center;
  padding: 12px;
}}
.ai-lightbox.open {{
  display: flex;
}}
.ai-lightbox img {{
  max-width: 98vw;
  max-height: 92vh;
  background: #ffffff;
  border-radius: 6px;
  padding: 4px;
}}
"""


_COMMON_HEADER_HTML = """<div class="prettify-header">
  <div class="prettify-deck">{{Deck}}</div>
  {{#Category}}<span class="ai-category-badge">{{Category}}</span>{{/Category}}
</div>"""

_COMMON_TAGS_HTML = """{{#Tags}}
<div class="prettify-tags" data-raw-tags="{{Tags}}"></div>
{{/Tags}}"""

_COMMON_JS = """<div id="ai-lightbox" class="ai-lightbox" onclick="this.classList.remove('open')">
  <img id="ai-lightbox-img" src="" alt="zoom">
</div>
<script>
(function() {
  var deckEl = document.querySelector(".prettify-deck");
  if (deckEl && deckEl.textContent) {
    var parts = deckEl.textContent.split("::").filter(Boolean);
    deckEl.innerHTML = parts.map(function(s) {
      return "<span class='prettify-subdeck'>" + s + "</span>";
    }).join(" &rsaquo; ");
  }
  var tagsEl = document.querySelector(".prettify-tags");
  if (tagsEl) {
    var raw = (tagsEl.getAttribute("data-raw-tags") || tagsEl.textContent || "").trim();
    if (raw) {
      tagsEl.innerHTML = raw.split(/\\s+/).filter(Boolean).map(function(t) {
        var leaf = t.split("::").filter(Boolean).pop() || t;
        return "<span class='prettify-tag'>#" + leaf + "</span>";
      }).join("");
    }
  }
  var lb = document.getElementById("ai-lightbox");
  var lbImg = document.getElementById("ai-lightbox-img");
  document.querySelectorAll(".prettify-flashcard img").forEach(function(img) {
    img.addEventListener("click", function(e) {
      e.stopPropagation();
      if (lb && lbImg) {
        lbImg.src = img.src;
        lb.classList.add("open");
      }
    });
  });
})();
</script>"""


BASIC_FRONT_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{Front}}}}</div>
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""

BASIC_BACK_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{Front}}}}</div>
  <hr class="prettify-divider" id="answer" />
  <div class="prettify-field prettify-field--back">{{{{Back}}}}</div>
  {{{{#Extra}}}}
  <details class="ai-extra-box" open>
    <summary>解析 / 避坑提示</summary>
    <div>{{{{Extra}}}}</div>
  </details>
  {{{{/Extra}}}}
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""

REVERSE_FRONT_CARD2_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{Back}}}}</div>
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""

REVERSE_BACK_CARD2_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{Back}}}}</div>
  <hr class="prettify-divider" id="answer" />
  <div class="prettify-field prettify-field--back">{{{{Front}}}}</div>
  {{{{#Extra}}}}
  <details class="ai-extra-box" open>
    <summary>解析 / 避坑提示</summary>
    <div>{{{{Extra}}}}</div>
  </details>
  {{{{/Extra}}}}
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""

CLOZE_FRONT_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{cloze:Text}}}}</div>
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""

CLOZE_BACK_HTML = f"""<div class="prettify-flashcard">
  {_COMMON_HEADER_HTML}
  <div class="prettify-field prettify-field--front">{{{{cloze:Text}}}}</div>
  {{{{#Back Extra}}}}
  <hr class="prettify-divider" id="answer" />
  <div class="ai-extra-box">
    <div>{{{{Back Extra}}}}</div>
  </div>
  {{{{/Back Extra}}}}
  {_COMMON_TAGS_HTML}
</div>
{_COMMON_JS}"""


def get_model_definitions(theme: str = "minimal") -> dict[str, dict]:
    """Return canonical note type schemas shared by genanki and AnkiConnect."""
    css = build_css(theme)
    return {
        "basic": {
            "id": BASIC_MODEL_ID,
            "name": BASIC_MODEL_NAME,
            "is_cloze": False,
            "fields": ["Front", "Back", "Extra", "CardID", "Category"],
            "templates": [
                {"name": "Card 1", "qfmt": BASIC_FRONT_HTML, "afmt": BASIC_BACK_HTML},
            ],
            "css": css,
        },
        "basic_reverse": {
            "id": REVERSE_MODEL_ID,
            "name": REVERSE_MODEL_NAME,
            "is_cloze": False,
            "fields": ["Front", "Back", "Extra", "CardID", "Category"],
            "templates": [
                {"name": "Card 1", "qfmt": BASIC_FRONT_HTML, "afmt": BASIC_BACK_HTML},
                {"name": "Card 2", "qfmt": REVERSE_FRONT_CARD2_HTML, "afmt": REVERSE_BACK_CARD2_HTML},
            ],
            "css": css,
        },
        "cloze": {
            "id": CLOZE_MODEL_ID,
            "name": CLOZE_MODEL_NAME,
            "is_cloze": True,
            "fields": ["Text", "Back Extra", "CardID", "Category"],
            "templates": [
                {"name": "Cloze", "qfmt": CLOZE_FRONT_HTML, "afmt": CLOZE_BACK_HTML},
            ],
            "css": css,
        },
    }
