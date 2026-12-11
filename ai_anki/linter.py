"""Quality linter for parsed flashcards before rendering/sync."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from .models import CardSpec, CardType, LintIssue

_FENCE_RE = re.compile(r"```[a-zA-Z0-9_+-]*[ \t]*\n[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_CLOZE_VALID_RE = re.compile(r"\{\{c\d+::[\s\S]+?\}\}|==(?=\S)[\s\S]*?(?<=\S)==")
_TEXT_CDOT_RE = re.compile(r"\\text\{[^{}]*\\cdot[^{}]*\}")
_LOCAL_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\n]+)\)")


def _strip_code(text: str) -> str:
    s = _FENCE_RE.sub("", text)
    s = _INLINE_CODE_RE.sub("", s)
    return s


def _check_dollar_balance(text: str) -> str | None:
    """Check whether $$ or $ delimiters appear unbalanced outside code blocks."""
    s = _strip_code(text)
    # Remove escaped \$
    s = s.replace("\\$", "")
    display_count = len(re.findall(r"\$\$", s))
    if display_count % 2 != 0:
        return "Unbalanced '$$' display math delimiter"

    s_no_display = s.replace("$$", "")
    # Ignore obvious currency like $100 followed by space/punctuation (no closing $)
    # Count remaining unescaped single $
    singles = re.findall(r"\$", s_no_display)
    if len(singles) % 2 != 0:
        # Allow if all singles look like standalone currency "$100"
        currency_like = re.findall(r"\$\d[\d,.]*(?!\S*\$)", s_no_display)
        if (len(singles) - len(currency_like)) % 2 != 0:
            return "Unbalanced '$' inline math delimiter"
    return None


def _check_unclosed_fence(text: str) -> bool:
    """Detect odd number of triple-backtick fences."""
    fence_lines = re.findall(r"^\s*```", text, flags=re.MULTILINE)
    return len(fence_lines) % 2 != 0


def lint_cards(cards: Iterable[CardSpec]) -> list[LintIssue]:
    """Run structural, Cloze, and MathJax hygiene checks on parsed cards."""
    issues: list[LintIssue] = []
    seen_ids: dict[str, tuple[str, int]] = {}

    for card in cards:
        if card.card_id in seen_ids:
            prev_file, prev_line = seen_ids[card.card_id]
            issues.append(
                LintIssue(
                    level="ERROR",
                    card_id=card.card_id,
                    source_file=card.source_file,
                    line_number=card.line_number,
                    message=f"Duplicate card_id '{card.card_id}' (first seen at {prev_file}:{prev_line})",
                )
            )
        else:
            seen_ids[card.card_id] = (card.source_file, card.line_number)

        if not card.id_explicit:
            issues.append(
                LintIssue(
                    level="WARNING",
                    card_id=card.card_id,
                    source_file=card.source_file,
                    line_number=card.line_number,
                    message="Card heading has no explicit [id]; using auto-generated hash ID",
                )
            )

        if card.card_type == CardType.CLOZE:
            if not card.front_md.strip():
                issues.append(
                    LintIssue(
                        level="ERROR",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message="Cloze card text is empty",
                    )
                )
            elif not _CLOZE_VALID_RE.search(_strip_code(card.front_md)):
                issues.append(
                    LintIssue(
                        level="ERROR",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message="Cloze card has neither {{c1::...}} nor ==...== deletions",
                    )
                )
        else:
            if not card.front_md.strip():
                issues.append(
                    LintIssue(
                        level="ERROR",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message="Card front is empty",
                    )
                )
            if not card.back_md.strip():
                issues.append(
                    LintIssue(
                        level="ERROR",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message="Card back is empty (missing **答**： / --- / body)",
                    )
                )

        for field_name, field_val in (("front", card.front_md), ("back", card.back_md), ("extra", card.extra_md)):
            if not field_val:
                continue
            if _check_unclosed_fence(field_val):
                issues.append(
                    LintIssue(
                        level="ERROR",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message=f"Unclosed code fence ``` in {field_name}",
                    )
                )
            dollar_err = _check_dollar_balance(field_val)
            if dollar_err:
                issues.append(
                    LintIssue(
                        level="WARNING",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message=f"{dollar_err} in {field_name}",
                    )
                )
            if _TEXT_CDOT_RE.search(_strip_code(field_val)):
                issues.append(
                    LintIssue(
                        level="WARNING",
                        card_id=card.card_id,
                        source_file=card.source_file,
                        line_number=card.line_number,
                        message=f"Found \\cdot inside \\text{{...}} in {field_name}; prefer \\text{{...}}\\cdot\\text{{...}}",
                    )
                )
            base_dir = (
                Path(card.source_file).resolve().parent
                if card.source_file and card.source_file != "<memory>"
                else Path.cwd()
            )
            for im in _LOCAL_IMG_RE.finditer(_strip_code(field_val)):
                raw_t = im.group(1).strip()
                if raw_t.startswith("<") and ">" in raw_t:
                    target = raw_t[1 : raw_t.index(">")].strip()
                else:
                    tm = re.match(r'^(\S+)\s+(?:"[^"]*"|\'[^\']*\')$', raw_t)
                    target = tm.group(1) if tm else raw_t
                if target.startswith(("http://", "https://", "data:")):
                    continue
                cand = Path(target)
                resolved = cand if cand.is_absolute() else (base_dir / cand)
                if not resolved.is_file():
                    issues.append(
                        LintIssue(
                            level="WARNING",
                            card_id=card.card_id,
                            source_file=card.source_file,
                            line_number=card.line_number,
                            message=f"Local image not found in {field_name}: {target}",
                        )
                    )

    return issues
