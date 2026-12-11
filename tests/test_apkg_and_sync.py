"""Tests for genanki .apkg export, HTML preview, and AnkiConnect incremental state machine."""

import json
import sqlite3
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ai_anki.anki_connect import (
    AnkiConnectClient,
    export_hard_cards,
    format_hard_cards_markdown,
    sync_cards_to_anki,
)
from ai_anki.apkg_exporter import export_apkg
from ai_anki.parser import parse_markdown
from ai_anki.preview import generate_preview_html
from ai_anki.renderer import render_card
from ai_anki.state import SyncState


def test_apkg_export_sqlite_and_deterministic_guid(tmp_path: Path):
    md = """# 牌组：测试牌组
## [q1] 问答
**问**：$E=mc^2$
**答**：质能方程
**避坑**：单位统一

## [r1] 双向
- 类型: 双向 | 标签: 物理
**问**：$F=ma$
**答**：牛顿第二定律

## [z1] 填空
**填空**：加速度与合外力 ==成正比==，与质量 ==成反比==。
"""
    cards = [render_card(c) for c in parse_markdown(md)]
    out1 = tmp_path / "out1.apkg"
    out2 = tmp_path / "out2.apkg"
    export_apkg(cards, out1, theme="minimal")
    export_apkg(cards, out2, theme="nord")

    assert out1.exists()
    with zipfile.ZipFile(out1) as zf:
        names = zf.namelist()
        assert "collection.anki2" in names or "collection.anki21" in names
        db_name = "collection.anki21" if "collection.anki21" in names else "collection.anki2"
        db_path = tmp_path / "col1.sqlite"
        db_path.write_bytes(zf.read(db_name))

    with zipfile.ZipFile(out2) as zf:
        db_name = "collection.anki21" if "collection.anki21" in zf.namelist() else "collection.anki2"
        db2_path = tmp_path / "col2.sqlite"
        db2_path.write_bytes(zf.read(db_name))

    con1 = sqlite3.connect(db_path)
    con2 = sqlite3.connect(db2_path)
    guids1 = sorted(r[0] for r in con1.execute("SELECT guid FROM notes").fetchall())
    guids2 = sorted(r[0] for r in con2.execute("SELECT guid FROM notes").fetchall())
    cards_count = con1.execute("SELECT count(*) FROM cards").fetchone()[0]
    con1.close()
    con2.close()

    assert len(guids1) == 3
    assert guids1 == guids2  # Deterministic GUIDs across builds
    # q1 (1 card) + r1 (2 cards) + z1 (2 cloze cards) = 5 cards
    assert cards_count == 5

    prev = tmp_path / "preview.html"
    generate_preview_html(cards, prev)
    html_text = prev.read_text(encoding="utf-8")
    assert "AI_to_Anki 卡片预览" in html_text
    assert "c1: 成正比" in html_text


class _MockAnkiState:
    def __init__(self):
        self.models = set()
        self.decks = {"Default"}
        self.notes = {}  # note_id -> dict
        self.cards = {}  # card_id -> {cardId, note, lapses, reps, interval, deckName}
        self.media = {}
        self.next_id = 1000
        self.calls = []


def _start_mock_ankiconnect():
    st = _MockAnkiState()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            action = body["action"]
            params = body.get("params", {})
            st.calls.append(action)

            res = None
            if action == "version":
                res = 6
            elif action == "modelNames":
                res = sorted(st.models)
            elif action == "createModel":
                st.models.add(params["modelName"])
                res = {}
            elif action in ("updateModelTemplates", "updateModelStyling"):
                res = None
            elif action == "createDeck":
                st.decks.add(params["deck"])
                res = 1
            elif action == "storeMediaFile":
                st.media[params["filename"]] = params["data"]
                res = params["filename"]
            elif action == "findNotes":
                q = params["query"]
                cid = q.split("CardID:", 1)[1].strip('"')
                res = [nid for nid, n in st.notes.items() if n["fields"].get("CardID") == cid]
            elif action == "addNote":
                st.next_id += 1
                nid = st.next_id
                n = params["note"]
                st.notes[nid] = {
                    "noteId": nid,
                    "deck": n["deckName"],
                    "modelName": n["modelName"],
                    "fields": dict(n["fields"]),
                    "tags": list(n.get("tags", [])),
                    "cards": [nid * 10 + 1],
                }
                st.cards[nid * 10 + 1] = {
                    "cardId": nid * 10 + 1,
                    "note": nid,
                    "lapses": 0,
                    "reps": 0,
                    "interval": 1,
                    "deckName": n["deckName"],
                }
                res = nid
            elif action == "findCards":
                q = params["query"]
                matched = []
                for cid, c in st.cards.items():
                    note = st.notes.get(c["note"], {})
                    if 'deck:"' in q:
                        dname = q.split('deck:"', 1)[1].split('"', 1)[0]
                        if not c["deckName"].startswith(dname):
                            continue
                    has_leech = "leech" in note.get("tags", [])
                    if "prop:lapses>=3" in q and "tag:leech" in q:
                        if c["lapses"] >= 3 or has_leech:
                            matched.append(cid)
                    elif "prop:lapses>=3" in q:
                        if c["lapses"] >= 3:
                            matched.append(cid)
                    else:
                        matched.append(cid)
                res = matched
            elif action == "cardsInfo":
                res = [st.cards[cid] for cid in params["cards"] if cid in st.cards]
            elif action == "notesInfo":
                res = [st.notes[nid] if nid in st.notes else {} for nid in params["notes"]]
            elif action == "updateNoteFields":
                nid = params["note"]["id"]
                st.notes[nid]["fields"].update(params["note"]["fields"])
                res = None
            elif action == "removeTags":
                to_rem = set(params["tags"].split())
                for nid in params["notes"]:
                    st.notes[nid]["tags"] = [t for t in st.notes[nid]["tags"] if t not in to_rem]
                res = None
            elif action == "addTags":
                to_add = params["tags"].split()
                for nid in params["notes"]:
                    for t in to_add:
                        if t not in st.notes[nid]["tags"]:
                            st.notes[nid]["tags"].append(t)
                res = None
            elif action == "changeDeck":
                for cid in params["cards"]:
                    for n in st.notes.values():
                        if cid in n["cards"]:
                            n["deck"] = params["deck"]
                res = None
            elif action == "deleteNotes":
                for nid in params["notes"]:
                    st.notes.pop(nid, None)
                res = None
            elif action == "sync":
                res = None

            payload = json.dumps({"result": res, "error": None}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, st


def test_ankiconnect_incremental_sync_lifecycle(tmp_path: Path):
    srv, mock_st = _start_mock_ankiconnect()
    try:
        url = f"http://127.0.0.1:{srv.server_port}"
        client = AnkiConnectClient(url=url)
        state_file = tmp_path / "state.json"

        # 1. Initial sync: add 2 cards
        md1 = """# 牌组：电路
## [c1] 卡片1
- 标签: t1
**问**：Q1
**答**：A1

## [c2] 卡片2
**填空**：填写 ==关键词==
"""
        cards1 = [render_card(c) for c in parse_markdown(md1)]
        st1 = SyncState(state_file)
        actions1 = sync_cards_to_anki(cards1, st1, client)
        assert [a.kind for a in actions1] == ["add", "add"]
        orig_nid_1 = actions1[0].note_id
        assert len(mock_st.notes) == 2

        # 2. Second sync with no changes: skip both
        st2 = SyncState(state_file)
        actions2 = sync_cards_to_anki(cards1, st2, client)
        assert [a.kind for a in actions2] == ["skip", "skip"]

        # 3. Third sync: edit c1 content + tags + deck, delete c2 with prune=True, add c3
        md3 = """# 牌组：电路::新章节
## [c1] 卡片1
- 标签: t2
**问**：Q1 修改后
**答**：A1 修改后

## [c3] 卡片3
**问**：Q3
**答**：A3
"""
        cards3 = [render_card(c) for c in parse_markdown(md3)]
        st3 = SyncState(state_file)
        actions3 = sync_cards_to_anki(cards3, st3, client, prune=True)
        kinds3 = {a.card_id: a.kind for a in actions3}
        assert kinds3 == {"c1": "update", "c3": "add", "c2": "delete"}
        # c1 preserved original Anki note_id!
        assert st3.records["c1"].anki_note_id == orig_nid_1
        assert mock_st.notes[orig_nid_1]["deck"] == "电路::新章节"
        assert mock_st.notes[orig_nid_1]["tags"] == ["t2"]
        assert len(mock_st.notes) == 2
    finally:
        srv.shutdown()


def test_export_hard_cards_for_refactor_loop(tmp_path: Path):
    srv, mock_st = _start_mock_ankiconnect()
    try:
        url = f"http://127.0.0.1:{srv.server_port}"
        client = AnkiConnectClient(url=url)
        state = SyncState(tmp_path / "state.json")

        md = r"""# 牌组：操作系统
## [os-01] 容易忘的死锁卡
- 类型: 概念(问答) | 标签: 死锁
**问**：死锁四个必要条件？
**答**：互斥、占有且等待、不可剥夺、循环等待。
**避坑**：破坏任一条件即可。

## [os-02] 掌握很好的卡片
**填空**：进程调度的基本单位是 ==线程==。

## [os-03] 另一张水蛭双向卡
- 类型: 对比(双向) | 标签: leech
**问**：$P(A) < 1$ 的对比
**答**：$\dfrac{1}{2}$
"""
        cards = [render_card(c) for c in parse_markdown(md)]
        sync_cards_to_anki(cards, state, client)

        # Simulate review history: os-01 has lapses=5, os-02 has lapses=0, os-03 has 2 cards (lapses=2 and leech tag)
        n1 = state.records["os-01"].anki_note_id
        n3 = state.records["os-03"].anki_note_id
        mock_st.cards[n1 * 10 + 1]["lapses"] = 5
        mock_st.cards[n1 * 10 + 1]["reps"] = 18
        # Add a second card for reverse note n3 to verify aggregation per note
        mock_st.notes[n3]["cards"].append(n3 * 10 + 2)
        mock_st.cards[n3 * 10 + 1]["lapses"] = 1
        mock_st.cards[n3 * 10 + 2] = {
            "cardId": n3 * 10 + 2,
            "note": n3,
            "lapses": 4,
            "reps": 12,
            "interval": 1,
            "deckName": "操作系统",
        }

        hard = export_hard_cards(client, deck="操作系统", min_lapses=3, include_leech=True)
        assert [h["card_id"] for h in hard] == ["os-01", "os-03"]
        assert hard[0]["lapses"] == 5
        assert hard[1]["lapses"] == 4  # Aggregated max lapses across reverse cards

        exported_md = format_hard_cards_markdown(hard)
        assert "## [os-01]" in exported_md
        assert "遗忘 5 次" in exported_md
        assert "$P(A) < 1$" in exported_md
        # Roundtrip: parse_markdown should cleanly parse the exported refactor prompt file
        reparsed = parse_markdown(exported_md)
        assert [c.card_id for c in reparsed] == ["os-01", "os-03"]
    finally:
        srv.shutdown()


def test_cli_sync_trigger_anki_sync(tmp_path: Path):
    from ai_anki.cli import main as cli_main

    srv, mock_st = _start_mock_ankiconnect()
    try:
        md_file = tmp_path / "sync_cards.md"
        md_file.write_text("# 牌组：测试\n## [s1] 卡\n**问**：Q\n**答**：A\n", encoding="utf-8")
        state_file = tmp_path / "state.json"
        rc = cli_main(
            [
                "sync",
                str(md_file),
                "--no-plot",
                "--anki-url",
                f"http://127.0.0.1:{srv.server_port}",
                "--state-file",
                str(state_file),
                "--trigger-anki-sync",
            ]
        )
        assert rc == 0
        assert "sync" in mock_st.calls
    finally:
        srv.shutdown()
