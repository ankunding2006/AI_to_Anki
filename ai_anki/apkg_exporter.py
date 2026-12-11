"""genanki .apkg package exporter with deterministic GUIDs and Prettify models."""

from __future__ import annotations

import hashlib
from pathlib import Path

import genanki

from .models import CardType, RenderedCard
from .templates import get_model_definitions


def _stable_id(seed: str) -> int:
    """Generate a deterministic positive 31-bit integer ID suitable for genanki Deck IDs."""
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    val = int.from_bytes(digest[:4], "big") & 0x7FFFFFFF
    return max(1 << 30, val | (1 << 30))


class _StableNote(genanki.Note):
    """genanki Note with deterministic GUID derived from card_id."""

    def __init__(self, card_id: str, **kwargs):
        super().__init__(**kwargs)
        self._custom_guid = genanki.guid_for("ai_anki_v1", card_id)

    @property
    def guid(self) -> str:
        return self._custom_guid

    @guid.setter
    def guid(self, value: str) -> None:
        self._custom_guid = value


def export_apkg(
    cards: list[RenderedCard],
    output_path: Path,
    theme: str = "minimal",
) -> Path:
    """Compile rendered cards and media assets into a single .apkg deck package."""
    schemas = get_model_definitions(theme)

    gen_models: dict[str, genanki.Model] = {}
    for key, s in schemas.items():
        gen_models[key] = genanki.Model(
            model_id=s["id"],
            name=s["name"],
            fields=[{"name": f} for f in s["fields"]],
            templates=s["templates"],
            css=s["css"],
            model_type=genanki.Model.CLOZE if s["is_cloze"] else genanki.Model.FRONT_BACK,
        )

    decks: dict[str, genanki.Deck] = {}
    media_files: dict[str, Path] = {}

    for card in cards:
        deck_name = card.spec.deck
        if deck_name not in decks:
            decks[deck_name] = genanki.Deck(_stable_id(f"deck::{deck_name}"), deck_name)
        deck = decks[deck_name]

        if card.spec.card_type == CardType.CLOZE:
            model = gen_models["cloze"]
            fields = [card.front_html, card.extra_html, card.spec.card_id, card.spec.category]
        elif card.spec.card_type == CardType.BASIC_REVERSE:
            model = gen_models["basic_reverse"]
            fields = [card.front_html, card.back_html, card.extra_html, card.spec.card_id, card.spec.category]
        else:
            model = gen_models["basic"]
            fields = [card.front_html, card.back_html, card.extra_html, card.spec.card_id, card.spec.category]

        note = _StableNote(
            card_id=card.spec.card_id,
            model=model,
            fields=fields,
            tags=card.spec.tags,
        )
        deck.add_note(note)

        for asset in card.media:
            if asset.filename not in media_files and asset.path.exists():
                media_files[asset.filename] = asset.path

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pkg = genanki.Package(list(decks.values()))
    # Note: genanki copies media files into package by basename; our filenames are already unique hashes
    pkg.media_files = [str(p) for p in media_files.values()]
    pkg.write_to_file(str(output_path))
    return output_path
