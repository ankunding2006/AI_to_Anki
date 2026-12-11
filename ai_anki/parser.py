"""Fault-tolerant Markdown flashcard parser."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterable

from .cleaner import clean_markdown_text
from .models import CardSpec, CardType

_FRONTMATTER_RE = re.compile(r"^---\s*\n([\s\S]*?)\n---\s*(?:\n|$)")
_DECK_H1_RE = re.compile(r"^#\s+(?:牌组|Deck)\s*[:：]\s*(.+)$", re.IGNORECASE)
_PLAIN_H1_RE = re.compile(r"^#\s+([^#\n].*)$")
_H2_RE = re.compile(r"^##\s+(.+)$")
_H2_ID_RE = re.compile(r"^\[([A-Za-z0-9_.:-]+)\]\s*(.+)$")
_FENCE_LINE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

_CLOZE_HINT_RE = re.compile(r"\{\{c\d+::|==(?=\S)[\s\S]*?(?<=\S)==")

# Metadata line patterns
_META_PREFIX_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(?:类型|卡型|分类|标签|牌组|type|kind|category|tags?|deck)(?:\*\*)?\s*[:：]", re.IGNORECASE)

# Section markers inside a card
_FRONT_LABEL_RE = re.compile(
    r"^(?:###\s*|(?:\*\*)?(?:问|问题|正面|题目|Q|Question|Front)(?:\*\*)?\s*[:：]\s*)(.*)$",
    re.IGNORECASE,
)
_BACK_LABEL_RE = re.compile(
    r"^(?:###\s*|(?:\*\*)?(?:答|答案|背面|解答|解|A|Answer|Back)(?:\*\*)?\s*[:：]\s*)(.*)$",
    re.IGNORECASE,
)
_CLOZE_LABEL_RE = re.compile(
    r"^(?:###\s*|(?:\*\*)?(?:填空|挖空|Cloze|Text)(?:\*\*)?\s*[:：]\s*)(.*)$",
    re.IGNORECASE,
)
_EXTRA_LABEL_RE = re.compile(
    r"^(?:###\s*|(?:\*\*)?(避坑|易错点?|易错提醒|提示|解析|推导提示|备注|补充|注意|Extra|Note|Hint)(?:\*\*)?\s*[:：]\s*)(.*)$",
    re.IGNORECASE,
)
_SEP_LINE_RE = re.compile(r"^\s*(?:---|%)\s*$")


def _normalize_tag(tag: str) -> str:
    t = tag.strip().lstrip("#").strip()
    t = re.sub(r"\s+", "_", t)
    return t


def _split_tags(raw: str) -> list[str]:
    parts = re.split(r"[,，、;；]+", raw)
    result: list[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # If multiple #tag items separated by spaces
        if " #" in part or part.startswith("#"):
            for sub in part.split():
                norm = _normalize_tag(sub)
                if norm and norm not in result:
                    result.append(norm)
        else:
            norm = _normalize_tag(part)
            if norm and norm not in result:
                result.append(norm)
    return result


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("\"'")
    return meta, text[m.end() :]


def _deterministic_id(deck: str, title: str, index: int) -> str:
    digest = hashlib.sha1(f"{deck}::{title}".encode("utf-8")).hexdigest()[:8]
    return f"auto-{digest}"


def _resolve_type_and_category(raw_type: str, raw_cat: str) -> tuple[CardType | None, str]:
    val = raw_type.strip()
    low = val.lower()

    card_type: CardType | None = None
    if any(k in low for k in ("cloze", "填空", "挖空")):
        card_type = CardType.CLOZE
    elif any(k in low for k in ("reverse", "basic_reverse", "双向", "正反")):
        card_type = CardType.BASIC_REVERSE
    elif any(k in low for k in ("basic", "问答", "基础", "单向")):
        card_type = CardType.BASIC

    category = raw_cat.strip()
    if not category and val:
        # Strip explicit type suffixes like "套路(问答)" or "公式/填空"
        cleaned = re.sub(r"[（(]?(?:basic_reverse|basic|cloze|reverse|问答|填空|挖空|双向|正反|基础)[）)]?", "", val, flags=re.IGNORECASE)
        cleaned = cleaned.strip(" /-|:：")
        if cleaned:
            category = cleaned
    return card_type, category


def _strip_code_fences(text: str) -> str:
    """Return text with fenced code blocks removed for safe Cloze syntax detection."""
    out: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        fm = _FENCE_LINE_RE.match(line)
        if fm:
            token = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len and line.strip() == token:
                in_fence = False
                continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _parse_card_block(
    heading_text: str,
    body_lines: list[str],
    default_deck: str,
    default_tags: list[str],
    source_file: str,
    line_number: int,
    seq_idx: int,
) -> CardSpec:
    id_match = _H2_ID_RE.match(heading_text.strip())
    if id_match:
        card_id = id_match.group(1).strip()
        title = id_match.group(2).strip()
        id_explicit = True
    else:
        card_id = ""
        title = heading_text.strip()
        id_explicit = False

    deck = default_deck
    tags = list(default_tags)
    raw_type = ""
    raw_cat = ""

    idx = 0
    while idx < len(body_lines):
        line = body_lines[idx]
        if not line.strip():
            idx += 1
            continue
        if _META_PREFIX_RE.match(line):
            # Support pipe-separated items on a single line: "- 类型: 套路 | 标签: a, b | 牌组: X"
            segments = [seg.strip() for seg in line.lstrip(" -*\t").split("|")]
            for seg in segments:
                m = re.match(r"^(?:\*\*)?([^:：\n*]+)(?:\*\*)?\s*[:：]\s*(.*)$", seg)
                if not m:
                    continue
                key = m.group(1).strip().lower()
                val = m.group(2).strip()
                if key in ("类型", "卡型", "type", "kind"):
                    raw_type = val
                elif key in ("分类", "category"):
                    raw_cat = val
                elif key in ("标签", "tags", "tag"):
                    for t in _split_tags(val):
                        if t not in tags:
                            tags.append(t)
                elif key in ("牌组", "deck"):
                    if val:
                        deck = val
            idx += 1
            continue
        break

    parsed_type, category = _resolve_type_and_category(raw_type, raw_cat)
    if category:
        cat_tag = _normalize_tag(category)
        if cat_tag and cat_tag not in tags:
            tags.append(cat_tag)

    content_lines = body_lines[idx:]

    # Split content_lines into sections while respecting code fences
    front_buf: list[str] = []
    back_buf: list[str] = []
    extra_buf: list[str] = []
    cloze_buf: list[str] = []
    unlabeled_buf: list[str] = []

    current_section: str = "unlabeled"
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in content_lines:
        fm = _FENCE_LINE_RE.match(line)
        if fm:
            token = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
            elif token[0] == fence_char and len(token) >= fence_len and line.strip() == token:
                in_fence = False

        if not in_fence:
            m_front = _FRONT_LABEL_RE.match(line)
            m_back = _BACK_LABEL_RE.match(line)
            m_cloze = _CLOZE_LABEL_RE.match(line)
            m_extra = _EXTRA_LABEL_RE.match(line)

            if m_cloze:
                current_section = "cloze"
                if m_cloze.group(1).strip():
                    cloze_buf.append(m_cloze.group(1).strip())
                continue
            if m_front:
                current_section = "front"
                if m_front.group(1).strip():
                    front_buf.append(m_front.group(1).strip())
                continue
            if m_back:
                current_section = "back"
                if m_back.group(1).strip():
                    back_buf.append(m_back.group(1).strip())
                continue
            if m_extra:
                current_section = "extra"
                label_word = m_extra.group(1).strip()
                rest = m_extra.group(2).strip()
                if extra_buf:
                    extra_buf.append("")
                if rest:
                    extra_buf.append(f"**{label_word}**：{rest}")
                else:
                    extra_buf.append(f"**{label_word}**：")
                continue
            if _SEP_LINE_RE.match(line) and current_section in ("unlabeled", "front") and not back_buf:
                current_section = "back"
                if unlabeled_buf and not front_buf:
                    front_buf.extend(unlabeled_buf)
                    unlabeled_buf.clear()
                continue

        if current_section == "front":
            front_buf.append(line)
        elif current_section == "back":
            back_buf.append(line)
        elif current_section == "extra":
            extra_buf.append(line)
        elif current_section == "cloze":
            cloze_buf.append(line)
        else:
            unlabeled_buf.append(line)

    # Strip trailing standalone horizontal rule dividers (`---` / `%`) that some LLMs emit between cards
    for buf in (front_buf, back_buf, extra_buf, cloze_buf, unlabeled_buf):
        while buf and (not buf[-1].strip() or _SEP_LINE_RE.match(buf[-1])):
            buf.pop()

    front_md = "\n".join(front_buf).strip()
    back_md = "\n".join(back_buf).strip()
    extra_md = "\n".join(extra_buf).strip()
    cloze_md = "\n".join(cloze_buf).strip()
    unlabeled_md = "\n".join(unlabeled_buf).strip()

    # Determine final card type and fields
    non_code_text = _strip_code_fences("\n".join(content_lines))
    has_cloze_syntax = bool(_CLOZE_HINT_RE.search(non_code_text))

    if parsed_type == CardType.CLOZE or (parsed_type is None and (cloze_md or has_cloze_syntax)):
        final_type = CardType.CLOZE
        if cloze_md:
            text_parts = [p for p in (unlabeled_md, front_md, cloze_md) if p]
            final_front = "\n\n".join(text_parts)
        elif front_md:
            final_front = front_md
        else:
            final_front = unlabeled_md

        # If a cloze card still had back_md (e.g. Q+A with == inside Q), preserve back_md in extra_md
        if back_md:
            extra_md = f"{back_md}\n\n{extra_md}".strip() if extra_md else back_md
        final_back = ""
    else:
        final_type = parsed_type or CardType.BASIC
        if front_md or back_md:
            if unlabeled_md and not front_md:
                front_md = unlabeled_md
            elif unlabeled_md:
                front_md = f"{unlabeled_md}\n\n{front_md}".strip()
            final_front = front_md or title
            final_back = back_md
        else:
            # mdanki-style: ## Question as front, body as back
            final_front = title
            final_back = unlabeled_md

    if not card_id:
        card_id = _deterministic_id(deck, title, seq_idx)

    return CardSpec(
        card_id=card_id,
        title=title,
        deck=deck,
        card_type=final_type,
        category=category,
        tags=tags,
        front_md=final_front,
        back_md=final_back,
        extra_md=extra_md,
        source_file=source_file,
        line_number=line_number,
        id_explicit=id_explicit,
    )


def parse_markdown(
    raw_text: str,
    source_file: str = "<memory>",
    default_deck: str = "AI制卡",
) -> list[CardSpec]:
    """Parse cleaned or raw NotebookLM/Gemini Markdown into CardSpec objects."""
    cleaned = clean_markdown_text(raw_text)
    if not cleaned:
        return []

    fm, body = _parse_frontmatter(cleaned)
    deck = fm.get("deck") or default_deck
    default_tags = _split_tags(fm.get("tags", ""))

    lines = body.splitlines()
    cards: list[CardSpec] = []

    current_heading: str | None = None
    current_line: int = 1
    current_buf: list[str] = []

    in_fence = False
    fence_char = ""
    fence_len = 0
    explicit_deck_seen = "deck" in fm

    for idx, line in enumerate(lines, start=1):
        fm_line = _FENCE_LINE_RE.match(line)
        if fm_line:
            token = fm_line.group(1)
            if not in_fence:
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
            elif token[0] == fence_char and len(token) >= fence_len and line.strip() == token:
                in_fence = False

        if not in_fence:
            h1_deck = _DECK_H1_RE.match(line)
            if h1_deck:
                if current_heading is not None:
                    cards.append(
                        _parse_card_block(
                            current_heading,
                            current_buf,
                            deck,
                            default_tags,
                            source_file,
                            current_line,
                            len(cards),
                        )
                    )
                    current_heading = None
                    current_buf = []
                deck = h1_deck.group(1).strip()
                explicit_deck_seen = True
                continue
            h1_plain = _PLAIN_H1_RE.match(line)
            if h1_plain and current_heading is None and not explicit_deck_seen:
                deck = h1_plain.group(1).strip()
                continue

            h2 = _H2_RE.match(line)
            if h2:
                if current_heading is not None:
                    cards.append(
                        _parse_card_block(
                            current_heading,
                            current_buf,
                            deck,
                            default_tags,
                            source_file,
                            current_line,
                            len(cards),
                        )
                    )
                current_heading = h2.group(1).strip()
                current_line = idx
                current_buf = []
                continue

        if current_heading is not None:
            current_buf.append(line)

    if current_heading is not None:
        cards.append(
            _parse_card_block(
                current_heading,
                current_buf,
                deck,
                default_tags,
                source_file,
                current_line,
                len(cards),
            )
        )

    return cards


def parse_files(paths: Iterable[Path], default_deck: str = "AI制卡") -> list[CardSpec]:
    """Parse one or more Markdown files (or directories recursively)."""
    all_cards: list[CardSpec] = []
    expanded: list[Path] = []
    for p in paths:
        if p.is_dir():
            expanded.extend(sorted(p.rglob("*.md")))
            expanded.extend(sorted(p.rglob("*.markdown")))
        else:
            expanded.append(p)

    for file_path in expanded:
        text = file_path.read_text(encoding="utf-8")
        all_cards.extend(parse_markdown(text, source_file=str(file_path), default_deck=default_deck))
    return all_cards
