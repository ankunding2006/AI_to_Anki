"""AnkiConnect v6 client and incremental sync engine."""

from __future__ import annotations

import base64
import hashlib
import html
import re
from typing import Any

import requests

from .models import CardType, MediaAsset, RenderedCard, SyncAction
from .state import SyncState, SyncedNoteRecord
from .templates import get_model_definitions

DEFAULT_ANKI_CONNECT_URL = "http://127.0.0.1:8765"


class AnkiConnectError(RuntimeError):
    """Raised when AnkiConnect is unreachable or returns an API error."""


class AnkiConnectClient:
    """Minimal, reliable AnkiConnect v6 HTTP client."""

    def __init__(self, url: str = DEFAULT_ANKI_CONNECT_URL, timeout_sec: int = 15):
        self.url = url
        self.timeout_sec = timeout_sec
        self._session = requests.Session()

    def invoke(self, action: str, **params: Any) -> Any:
        try:
            resp = self._session.post(
                self.url,
                json={"action": action, "version": 6, "params": params},
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise AnkiConnectError(
                f"无法连接本地 AnkiConnect ({self.url}): {exc}\n"
                "请确认：\n"
                "1. Anki 桌面端已打开；\n"
                "2. 已安装 AnkiConnect 插件 (代码 2055492159) 并重启 Anki；\n"
                "3. 或使用 `ai-anki build` / `--fallback-apkg` 生成 .apkg 离线包。"
            ) from exc

        data = resp.json()
        if not isinstance(data, dict) or "error" not in data or "result" not in data:
            raise AnkiConnectError(f"AnkiConnect 返回格式异常: {data}")
        if data["error"]:
            raise AnkiConnectError(f"AnkiConnect {action} 错误: {data['error']}")
        return data["result"]

    def check_connection(self) -> int:
        return int(self.invoke("version"))

    def trigger_sync(self) -> Any:
        """Trigger Anki Desktop sync with its configured sync server."""
        return self.invoke("sync")

    def ensure_models(self, theme: str = "minimal") -> None:
        existing = set(self.invoke("modelNames"))
        models = get_model_definitions(theme)
        for schema in models.values():
            name = schema["name"]
            if name not in existing:
                card_templates = [
                    {"Name": t["name"], "Front": t["qfmt"], "Back": t["afmt"]}
                    for t in schema["templates"]
                ]
                self.invoke(
                    "createModel",
                    modelName=name,
                    inOrderFields=schema["fields"],
                    css=schema["css"],
                    isCloze=schema["is_cloze"],
                    cardTemplates=card_templates,
                )
            else:
                tpl_map = {
                    t["name"]: {"Front": t["qfmt"], "Back": t["afmt"]}
                    for t in schema["templates"]
                }
                self.invoke("updateModelTemplates", model={"name": name, "templates": tpl_map})
                self.invoke("updateModelStyling", model={"name": name, "css": schema["css"]})

    def ensure_decks(self, deck_names: set[str]) -> None:
        for deck in sorted(deck_names):
            self.invoke("createDeck", deck=deck)

    def sync_media(self, media_list: list[MediaAsset], state: SyncState) -> int:
        uploaded = 0
        seen: set[str] = set()
        for asset in media_list:
            if asset.filename in seen:
                continue
            seen.add(asset.filename)
            raw = asset.path.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            if state.uploaded_media.get(asset.filename) == sha:
                continue
            b64 = base64.b64encode(raw).decode("ascii")
            self.invoke("storeMediaFile", filename=asset.filename, data=b64)
            state.uploaded_media[asset.filename] = sha
            uploaded += 1
        return uploaded

    def find_note_by_card_id(self, card_id: str) -> int | None:
        escaped = card_id.replace('"', '\\"')
        ids = self.invoke("findNotes", query=f'"CardID:{escaped}"')
        return int(ids[0]) if ids else None


def _build_note_fields(card: RenderedCard) -> tuple[str, dict[str, str]]:
    models = get_model_definitions()
    if card.spec.card_type == CardType.CLOZE:
        model_name = models["cloze"]["name"]
        fields = {
            "Text": card.front_html,
            "Back Extra": card.extra_html,
            "CardID": card.spec.card_id,
            "Category": card.spec.category,
        }
        return model_name, fields
    if card.spec.card_type == CardType.BASIC_REVERSE:
        model_name = models["basic_reverse"]["name"]
    else:
        model_name = models["basic"]["name"]

    fields = {
        "Front": card.front_html,
        "Back": card.back_html,
        "Extra": card.extra_html,
        "CardID": card.spec.card_id,
        "Category": card.spec.category,
    }
    return model_name, fields


def sync_cards_to_anki(
    cards: list[RenderedCard],
    state: SyncState,
    client: AnkiConnectClient,
    theme: str = "minimal",
    prune: bool = False,
    dry_run: bool = False,
) -> list[SyncAction]:
    """Incrementally sync rendered cards to local Anki via AnkiConnect without losing review progress."""
    actions: list[SyncAction] = []

    if not dry_run:
        client.check_connection()
        client.ensure_models(theme=theme)
        client.ensure_decks({c.spec.deck for c in cards})
        all_media = [m for c in cards for m in c.media]
        client.sync_media(all_media, state)

    current_ids = {c.spec.card_id for c in cards}

    for card in cards:
        cid = card.spec.card_id
        model_name, fields = _build_note_fields(card)
        prev = state.records.get(cid)

        # Recover note_id from Anki if state file was missing
        if prev is None and not dry_run:
            recovered_id = client.find_note_by_card_id(cid)
            if recovered_id is not None:
                prev = SyncedNoteRecord(
                    card_id=cid,
                    anki_note_id=recovered_id,
                    model_name=model_name,
                    deck=card.spec.deck,
                    content_hash="",
                )

        if prev is None:
            if dry_run:
                actions.append(SyncAction(kind="add", card_id=cid, deck=card.spec.deck, reason="new card"))
                continue
            note_id = int(
                client.invoke(
                    "addNote",
                    note={
                        "deckName": card.spec.deck,
                        "modelName": model_name,
                        "fields": fields,
                        "tags": card.spec.tags,
                        "options": {"allowDuplicate": False},
                    },
                )
            )
            state.records[cid] = SyncedNoteRecord(
                card_id=cid,
                anki_note_id=note_id,
                model_name=model_name,
                deck=card.spec.deck,
                content_hash=card.content_hash,
                tags=list(card.spec.tags),
                media=[m.filename for m in card.media],
            )
            actions.append(SyncAction(kind="add", card_id=cid, deck=card.spec.deck, note_id=note_id))
            continue

        # Check if note still exists in Anki
        note_info = None
        if not dry_run:
            infos = client.invoke("notesInfo", notes=[prev.anki_note_id])
            if infos and infos[0].get("noteId"):
                note_info = infos[0]

        if not dry_run and note_info is None:
            # Recreate missing note
            note_id = int(
                client.invoke(
                    "addNote",
                    note={
                        "deckName": card.spec.deck,
                        "modelName": model_name,
                        "fields": fields,
                        "tags": card.spec.tags,
                        "options": {"allowDuplicate": False},
                    },
                )
            )
            state.records[cid] = SyncedNoteRecord(
                card_id=cid,
                anki_note_id=note_id,
                model_name=model_name,
                deck=card.spec.deck,
                content_hash=card.content_hash,
                tags=list(card.spec.tags),
                media=[m.filename for m in card.media],
            )
            actions.append(
                SyncAction(
                    kind="recreate",
                    card_id=cid,
                    deck=card.spec.deck,
                    note_id=note_id,
                    reason="previous note_id missing in Anki",
                )
            )
            continue

        # If model changed (e.g. basic -> cloze), recreate cleanly (AnkiConnect cannot change note model in-place safely)
        if prev.model_name != model_name:
            if dry_run:
                actions.append(
                    SyncAction(
                        kind="recreate",
                        card_id=cid,
                        deck=card.spec.deck,
                        note_id=prev.anki_note_id,
                        reason=f"model changed {prev.model_name} -> {model_name}",
                    )
                )
                continue
            client.invoke("deleteNotes", notes=[prev.anki_note_id])
            note_id = int(
                client.invoke(
                    "addNote",
                    note={
                        "deckName": card.spec.deck,
                        "modelName": model_name,
                        "fields": fields,
                        "tags": card.spec.tags,
                        "options": {"allowDuplicate": False},
                    },
                )
            )
            state.records[cid] = SyncedNoteRecord(
                card_id=cid,
                anki_note_id=note_id,
                model_name=model_name,
                deck=card.spec.deck,
                content_hash=card.content_hash,
                tags=list(card.spec.tags),
                media=[m.filename for m in card.media],
            )
            actions.append(
                SyncAction(
                    kind="recreate",
                    card_id=cid,
                    deck=card.spec.deck,
                    note_id=note_id,
                    reason=f"model changed {prev.model_name} -> {model_name}",
                )
            )
            continue

        if prev.content_hash == card.content_hash and prev.deck == card.spec.deck:
            actions.append(
                SyncAction(kind="skip", card_id=cid, deck=card.spec.deck, note_id=prev.anki_note_id)
            )
            continue

        if dry_run:
            kind = "move_deck" if prev.deck != card.spec.deck and prev.content_hash == card.content_hash else "update"
            actions.append(SyncAction(kind=kind, card_id=cid, deck=card.spec.deck, note_id=prev.anki_note_id))
            continue

        # Update fields and tags while preserving review history
        client.invoke("updateNoteFields", note={"id": prev.anki_note_id, "fields": fields})

        old_tags = set(note_info.get("tags", [])) if note_info else set(prev.tags)
        new_tags = set(card.spec.tags)
        to_remove = sorted(old_tags - new_tags)
        to_add = sorted(new_tags - old_tags)
        if to_remove:
            client.invoke("removeTags", notes=[prev.anki_note_id], tags=" ".join(to_remove))
        if to_add:
            client.invoke("addTags", notes=[prev.anki_note_id], tags=" ".join(to_add))

        if prev.deck != card.spec.deck and note_info and note_info.get("cards"):
            client.invoke("changeDeck", cards=note_info["cards"], deck=card.spec.deck)

        state.records[cid] = SyncedNoteRecord(
            card_id=cid,
            anki_note_id=prev.anki_note_id,
            model_name=model_name,
            deck=card.spec.deck,
            content_hash=card.content_hash,
            tags=list(card.spec.tags),
            media=[m.filename for m in card.media],
        )
        actions.append(SyncAction(kind="update", card_id=cid, deck=card.spec.deck, note_id=prev.anki_note_id))

    if prune:
        stale_ids = sorted(set(state.records.keys()) - current_ids)
        for stale_cid in stale_ids:
            rec = state.records[stale_cid]
            if dry_run:
                actions.append(
                    SyncAction(kind="delete", card_id=stale_cid, deck=rec.deck, note_id=rec.anki_note_id)
                )
            else:
                client.invoke("deleteNotes", notes=[rec.anki_note_id])
                del state.records[stale_cid]
                actions.append(
                    SyncAction(kind="delete", card_id=stale_cid, deck=rec.deck, note_id=rec.anki_note_id)
                )

    if not dry_run:
        state.save()

    return actions


_HTML_IMG_RE = re.compile(r'<img[^>]*\bsrc=["\']([^"\']+)["\'][^>]*>', re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _html_to_readable_md(raw_html: str) -> str:
    """Convert Anki HTML back into clean readable text/LaTeX for AI hard-card refactoring."""
    if not raw_html:
        return ""
    s = raw_html
    s = _HTML_IMG_RE.sub(r"[插图: \1]", s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<li[^>]*>", "- ", s, flags=re.IGNORECASE)
    s = re.sub(r"</(?:p|div|li|tr|h[1-6]|pre)>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<t[hd][^>]*>", " | ", s, flags=re.IGNORECASE)
    s = _HTML_TAG_RE.sub("", s)
    s = html.unescape(s)
    # Restore Anki MathJax delimiters back to natural $...$ / $$...$$ for LLM readability
    s = re.sub(r"\\\(([\s\S]*?)\\\)", lambda m: f"${m.group(1).strip()}$", s)
    s = re.sub(r"\\\[([\s\S]*?)\\\]", lambda m: f"\n$$\n{m.group(1).strip()}\n$$\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def export_hard_cards(
    client: AnkiConnectClient,
    deck: str = "",
    min_lapses: int = 3,
    include_leech: bool = True,
    query: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Query AnkiConnect for high-lapse / leech cards to feed back into AI refactoring."""
    client.check_connection()

    if query.strip():
        search_query = query.strip()
    else:
        parts: list[str] = []
        if min_lapses > 0 and include_leech:
            parts.append(f"(prop:lapses>={min_lapses} OR tag:leech)")
        elif min_lapses > 0:
            parts.append(f"prop:lapses>={min_lapses}")
        elif include_leech:
            parts.append("tag:leech")
        if deck.strip():
            escaped_deck = deck.strip().replace('"', '\\"')
            parts.append(f'deck:"{escaped_deck}"')
        search_query = " ".join(parts) if parts else "prop:lapses>=1"

    card_ids = client.invoke("findCards", query=search_query) or []
    if not card_ids:
        return []

    cards_info = client.invoke("cardsInfo", cards=card_ids) or []
    by_note: dict[int, dict[str, Any]] = {}
    for c in cards_info:
        nid = int(c.get("note") or 0)
        if not nid:
            continue
        lapses = int(c.get("lapses") or 0)
        reps = int(c.get("reps") or 0)
        interval = int(c.get("interval") or 0)
        dname = str(c.get("deckName") or "")
        entry = by_note.get(nid)
        if entry is None:
            by_note[nid] = {
                "note_id": nid,
                "lapses": lapses,
                "reps": reps,
                "interval": interval,
                "deck": dname,
            }
        else:
            entry["lapses"] = max(entry["lapses"], lapses)
            entry["reps"] = max(entry["reps"], reps)
            entry["interval"] = min(entry["interval"], interval)

    ranked = sorted(
        by_note.values(),
        key=lambda x: (-x["lapses"], -x["reps"], x["note_id"]),
    )[:limit]
    if not ranked:
        return []

    notes_info = client.invoke("notesInfo", notes=[item["note_id"] for item in ranked]) or []
    note_map = {int(n["noteId"]): n for n in notes_info if n and n.get("noteId")}

    results: list[dict[str, Any]] = []
    for stats in ranked:
        ninfo = note_map.get(stats["note_id"])
        if not ninfo:
            continue
        raw_fields = ninfo.get("fields") or {}

        def _val(key: str) -> str:
            f = raw_fields.get(key)
            if isinstance(f, dict):
                return str(f.get("value") or "")
            return str(f or "")

        model_name = str(ninfo.get("modelName") or "")
        card_id = _val("CardID").strip() or f"anki-note-{stats['note_id']}"
        category = _val("Category").strip()
        tags = list(ninfo.get("tags") or [])

        is_cloze = "cloze" in model_name.lower() or bool(_val("Text").strip())
        if is_cloze:
            front = _html_to_readable_md(_val("Text"))
            back = ""
            extra = _html_to_readable_md(_val("Back Extra"))
            card_kind = "填空"
        else:
            front = _html_to_readable_md(_val("Front"))
            back = _html_to_readable_md(_val("Back"))
            extra = _html_to_readable_md(_val("Extra"))
            card_kind = "双向" if "reverse" in model_name.lower() else "问答"

        results.append(
            {
                "card_id": card_id,
                "note_id": stats["note_id"],
                "deck": stats["deck"],
                "model_name": model_name,
                "card_kind": card_kind,
                "category": category,
                "tags": tags,
                "lapses": stats["lapses"],
                "reps": stats["reps"],
                "interval": stats["interval"],
                "front": front,
                "back": back,
                "extra": extra,
            }
        )
    return results


def format_hard_cards_markdown(hard_cards: list[dict[str, Any]]) -> str:
    """Format exported hard cards into a Markdown prompt payload ready for AI Refactor Mode."""
    if not hard_cards:
        return "# 暂无符合条件的高遗忘难卡\n"

    lines: list[str] = [
        "# 难卡重构清单（Refactor Mode 输入）",
        "",
        "> 请根据 `ai-anki-maker` 的 **Refactor Mode** 诊断以下高频遗忘卡片的记忆失败原因，",
        "> **务必保留每张卡原有的 `[card-id]`** 进行精简重写、补对比或配图（如信息过载可拆出新衍生 `[id-b]`）。",
        "",
    ]
    for idx, c in enumerate(hard_cards, start=1):
        meta_parts = []
        if c.get("category"):
            meta_parts.append(f"类型: {c['category']}({c['card_kind']})")
        else:
            meta_parts.append(f"类型: {c['card_kind']}")
        if c.get("tags"):
            meta_parts.append(f"标签: {', '.join(c['tags'])}")
        if c.get("deck"):
            meta_parts.append(f"牌组: {c['deck']}")

        lines.append(f"## [{c['card_id']}] 难卡 #{idx}（遗忘 {c['lapses']} 次 / 复习 {c['reps']} 次）")
        lines.append(f"- {' | '.join(meta_parts)}")
        lines.append("")
        if c["card_kind"] == "填空":
            lines.append(f"**填空**：{c['front']}")
        else:
            lines.append(f"**问**：{c['front']}")
            lines.append("")
            lines.append(f"**答**：{c['back']}")
        if c.get("extra"):
            lines.append("")
            lines.append(f"**避坑**：{c['extra']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
