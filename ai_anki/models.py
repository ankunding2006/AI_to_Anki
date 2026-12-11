"""Core data models for AI_to_Anki."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Literal


class CardType(str, Enum):
    """Supported Anki note types."""

    BASIC = "basic"
    BASIC_REVERSE = "basic_reverse"
    CLOZE = "cloze"


@dataclass
class CardSpec:
    """Parsed flashcard specification from Markdown."""

    card_id: str
    title: str
    deck: str
    card_type: CardType
    category: str = ""
    tags: list[str] = field(default_factory=list)
    front_md: str = ""
    back_md: str = ""
    extra_md: str = ""
    source_file: str = ""
    line_number: int = 1
    id_explicit: bool = True


@dataclass
class MediaAsset:
    """Rendered or referenced media asset embedded in a card."""

    filename: str
    path: Path
    source_kind: Literal["plot", "local"] = "plot"
    original_bytes: int = 0
    compressed_bytes: int = 0


@dataclass
class RenderedCard:
    """Card after Markdown -> HTML + MathJax + Cloze + Plot rendering."""

    spec: CardSpec
    front_html: str
    back_html: str
    extra_html: str
    media: list[MediaAsset] = field(default_factory=list)
    content_hash: str = ""


@dataclass
class LintIssue:
    """Quality check finding for a card or document."""

    level: Literal["ERROR", "WARNING"]
    card_id: str
    source_file: str
    line_number: int
    message: str

    def format(self) -> str:
        loc = f"{self.source_file}:{self.line_number}" if self.source_file else f"line {self.line_number}"
        cid = f"[{self.card_id}] " if self.card_id else ""
        return f"[{self.level}] {loc} {cid}{self.message}"


@dataclass
class SyncAction:
    """Single planned or executed AnkiConnect sync action."""

    kind: Literal["add", "update", "skip", "move_deck", "delete", "recreate"]
    card_id: str
    deck: str
    note_id: int | None = None
    reason: str = ""
