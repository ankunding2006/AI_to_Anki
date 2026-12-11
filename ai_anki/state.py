"""Local incremental sync state management (.ai_anki_state.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class SyncedNoteRecord:
    card_id: str
    anki_note_id: int
    model_name: str
    deck: str
    content_hash: str
    tags: list[str] = field(default_factory=list)
    media: list[str] = field(default_factory=list)


class SyncState:
    """Persistent mapping from Markdown card_id to Anki note_id and content hash."""

    def __init__(self, path: Path):
        self.path = path
        self.records: dict[str, SyncedNoteRecord] = {}
        self.uploaded_media: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.records = {
            cid: SyncedNoteRecord(**rec)
            for cid, rec in data.get("records", {}).items()
        }
        self.uploaded_media = dict(data.get("uploaded_media", {}))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "records": {cid: asdict(rec) for cid, rec in sorted(self.records.items())},
            "uploaded_media": dict(sorted(self.uploaded_media.items())),
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)
