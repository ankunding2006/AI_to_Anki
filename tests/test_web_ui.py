"""End-to-end tests for AI_to_Anki Web Studio HTTP API."""

import io
import sqlite3
import threading
import zipfile
from pathlib import Path

import requests
from PIL import Image

from ai_anki.cli import build_parser
from ai_anki.web.server import WebStudioContext, WebStudioServer, run_web_studio
from tests.test_apkg_and_sync import _start_mock_ankiconnect


def _make_png() -> bytes:
    img = Image.new("RGB", (1400, 700), (240, 245, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_web_studio_full_api_lifecycle(tmp_path: Path):
    mock_anki, mock_state = _start_mock_ankiconnect()
    ws = tmp_path / "workspace"
    (ws / "cards").mkdir(parents=True)
    (ws / "examples").mkdir(parents=True)
    (ws / "examples" / "demo.md").write_text("# 牌组：示例\n## [d1] 例卡\n**问**：Q\n**答**：A\n", encoding="utf-8")
    (ws / "cards" / "img.png").write_bytes(_make_png())
    (ws / "config.toml").write_text(
        f"""
[plot]
url = "https://example.invalid/plot"
password = "secret_should_never_leak"

[anki]
anki_connect_url = "http://127.0.0.1:{mock_anki.server_port}"
theme = "minimal"
default_deck = "测试牌组"
trigger_anki_sync = true
""",
        encoding="utf-8",
    )

    ctx = WebStudioContext(workspace_dir=ws)
    srv = WebStudioServer(("127.0.0.1", 0), ctx)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_port}"

    try:
        # 1. Index HTML
        r_html = requests.get(f"{base}/", timeout=5)
        assert r_html.status_code == 200
        assert "AI_to_Anki Studio" in r_html.text
        for token in (
            "openPasteModal",
            "window.isSecureContext",
            "copyTextToClipboard",
            "modalPasteField",
            "clipboardStatusVal",
        ):
            assert token in r_html.text

        # 2. Status (never leaks secret password!)
        st = requests.get(f"{base}/api/status", timeout=5).json()
        assert st["ok"] is True
        assert st["anki_connect"]["online"] is True
        assert st["anki_connect"]["version"] == 6
        assert st["config"]["has_plot_auth"] is True
        assert "secret_should_never_leak" not in str(st)

        # 3. Path traversal & read-only protection
        assert requests.get(f"{base}/api/file", params={"path": "../config.toml"}, timeout=5).status_code == 403
        assert (
            requests.post(
                f"{base}/api/file",
                json={"path": "../escape.md", "content": "x"},
                timeout=5,
            ).status_code
            == 403
        )
        assert (
            requests.post(
                f"{base}/api/file",
                json={"path": "examples/demo.md", "content": "x"},
                timeout=5,
            ).status_code
            == 403
        )

        # 4. Save chapter file with local image & MathJax & Cloze
        md_content = """# 牌组：电路与算法

## [ui-c1] 本地截图与公式
- 类型: 图文(问答) | 标签: 截图
**问**：看图计算 $x < 1$：
![测试图](./img.png)
**答**：结果 $\\dfrac{1}{2}$

## [ui-c2] 填空测试
**填空**：关键结论为 ==时间复杂度 $O(n)$==。
"""
        r_save = requests.post(
            f"{base}/api/file",
            json={"path": "ch01.md", "content": md_content},
            timeout=5,
        )
        assert r_save.status_code == 200
        assert r_save.json()["path"] == "cards/ch01.md"
        assert r_save.json()["card_count"] == 2

        files = requests.get(f"{base}/api/files", timeout=5).json()["files"]
        assert any(f["path"] == "cards/ch01.md" and f["writable"] is True for f in files)
        assert any(f["path"] == "examples/demo.md" and f["writable"] is False for f in files)

        # 5. Lint & Preview (with inline base64 WebP image)
        r_lint = requests.post(f"{base}/api/lint", json={"markdown": md_content, "source_path": "cards/ch01.md"}, timeout=5).json()
        assert r_lint["ok"] is True
        assert r_lint["card_count"] == 2

        r_prev = requests.post(
            f"{base}/api/preview",
            json={"markdown": md_content, "source_path": "cards/ch01.md", "enable_plot": False},
            timeout=10,
        ).json()
        assert r_prev["ok"] is True
        assert r_prev["card_count"] == 2
        assert "data:image/webp;base64," in r_prev["cards"][0]["front_html"]
        assert r_prev["cards"][0]["media"][0]["compressed_bytes"] > 0

        # 6. Dry-run sync & Real sync with trigger_anki_sync
        r_dry = requests.post(
            f"{base}/api/sync",
            json={"paths": ["cards"], "dry_run": True, "enable_plot": False},
            timeout=10,
        ).json()
        assert r_dry["ok"] is True
        assert r_dry["summary"] == {"add": 2}
        assert len(mock_state.notes) == 0

        r_sync = requests.post(
            f"{base}/api/sync",
            json={"paths": ["cards"], "dry_run": False, "enable_plot": False, "trigger_anki_sync": True},
            timeout=10,
        ).json()
        assert r_sync["ok"] is True
        assert r_sync["synced_cloud"] is True
        assert r_sync["summary"] == {"add": 2}
        assert "sync" in mock_state.calls
        assert len(mock_state.notes) == 2

        # 7. Build .apkg & download
        r_build = requests.post(
            f"{base}/api/build",
            json={"paths": ["cards"], "enable_plot": False, "name": "studio_test"},
            timeout=10,
        ).json()
        assert r_build["ok"] is True
        assert r_build["note_count"] == 2
        assert r_build["media_count"] == 1
        dl_resp = requests.get(f"{base}{r_build['download_url']}", timeout=5)
        assert dl_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(dl_resp.content)) as zf:
            db_name = "collection.anki21" if "collection.anki21" in zf.namelist() else "collection.anki2"
            db_p = tmp_path / "dl_check.sqlite"
            db_p.write_bytes(zf.read(db_name))
        con = sqlite3.connect(db_p)
        assert con.execute("SELECT count(*) FROM notes").fetchone()[0] == 2
        con.close()

        # 8. Export-hard endpoint
        first_cid = next(iter(mock_state.cards))
        mock_state.cards[first_cid]["lapses"] = 6
        mock_state.cards[first_cid]["reps"] = 20
        r_hard = requests.post(f"{base}/api/export-hard", json={"min_lapses": 3}, timeout=5).json()
        assert r_hard["ok"] is True
        assert r_hard["count"] == 1
        assert r_hard["hard_cards"][0]["lapses"] == 6
        assert "## [" in r_hard["markdown"]

        # 9. Full CRUD (create -> rename -> list -> delete -> 404) & security boundaries
        assert (
            requests.post(
                f"{base}/api/file",
                json={"path": "sub/temp_crud.md", "content": "# 牌组：临时\n\n## [tmp-1] 测试\n**问**：a\n**答**：b\n"},
                timeout=5,
            ).status_code
            == 200
        )
        assert (
            requests.post(
                f"{base}/api/file/rename",
                json={"old_path": "cards/sub/temp_crud.md", "new_path": "cards/ch01.md"},
                timeout=5,
            ).status_code
            == 409
        )
        assert (
            requests.post(
                f"{base}/api/file/rename",
                json={"old_path": "cards/sub/temp_crud.md", "new_path": "../evil.md"},
                timeout=5,
            ).status_code
            == 403
        )
        r_ren = requests.post(
            f"{base}/api/file/rename",
            json={"old_path": "cards/sub/temp_crud.md", "new_path": "renamed_crud.md"},
            timeout=5,
        )
        assert r_ren.status_code == 200
        assert r_ren.json()["path"] == "cards/renamed_crud.md"
        assert not (ws / "cards" / "sub").exists()

        files_after_ren = requests.get(f"{base}/api/files", timeout=5).json()["files"]
        assert any(f["path"] == "cards/renamed_crud.md" for f in files_after_ren)
        assert not any(f["path"] == "cards/sub/temp_crud.md" for f in files_after_ren)

        assert requests.delete(f"{base}/api/file", params={"path": "examples/demo.md"}, timeout=5).status_code == 403
        assert requests.delete(f"{base}/api/file", params={"path": "../config.toml"}, timeout=5).status_code == 403
        assert (
            requests.post(
                f"{base}/api/file/delete",
                json={"path": "examples/demo.md"},
                timeout=5,
            ).status_code
            == 403
        )

        r_del = requests.delete(f"{base}/api/file", params={"path": "cards/renamed_crud.md"}, timeout=5)
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] == "cards/renamed_crud.md"
        assert requests.get(f"{base}/api/file", params={"path": "cards/renamed_crud.md"}, timeout=5).status_code == 404
        assert requests.delete(f"{base}/api/file", params={"path": "cards/renamed_crud.md"}, timeout=5).status_code == 404

        # Also exercise POST /api/file/delete
        assert (
            requests.post(
                f"{base}/api/file",
                json={"path": "cards/temp_post_del.md", "content": "# 牌组：临时\n\n## [tmp-2] 测试\n**问**：a\n**答**：b\n"},
                timeout=5,
            ).status_code
            == 200
        )
        r_post_del = requests.post(
            f"{base}/api/file/delete",
            json={"path": "cards/temp_post_del.md"},
            timeout=5,
        )
        assert r_post_del.status_code == 200
        assert r_post_del.json()["deleted"] == "cards/temp_post_del.md"
        assert requests.get(f"{base}/api/file", params={"path": "cards/temp_post_del.md"}, timeout=5).status_code == 404
    finally:
        srv.shutdown()
        srv.server_close()
        ctx.close()
        mock_anki.shutdown()


def test_web_studio_https_scheme_and_cli_flags(tmp_path: Path, capsys):
    # 1. Context scheme affects access_urls in /api/status
    ctx = WebStudioContext(workspace_dir=tmp_path)
    ctx.scheme = "https"
    ctx.bound_port = 18766
    try:
        st = ctx.get_status()
        for u in st["access_urls"]:
            assert u.startswith("https://")
    finally:
        ctx.close()

    # 2. run_web_studio validates paired --ssl-cert / --ssl-key and existing files
    cert = tmp_path / "cert.pem"
    cert.write_text("dummy", encoding="utf-8")
    rc_half = run_web_studio(host="127.0.0.1", port=0, workspace_dir=tmp_path, ssl_cert=cert)
    assert rc_half == 2
    assert "--ssl-cert" in capsys.readouterr().out

    rc_missing = run_web_studio(
        host="127.0.0.1",
        port=0,
        workspace_dir=tmp_path,
        ssl_cert=tmp_path / "missing_cert.pem",
        ssl_key=tmp_path / "missing_key.pem",
    )
    assert rc_missing == 2
    assert "不存在" in capsys.readouterr().out

    # 3. CLI parser accepts --ssl-cert and --ssl-key
    args = build_parser().parse_args(["ui", "--ssl-cert", "c.pem", "--ssl-key", "k.pem"])
    assert args.ssl_cert == "c.pem"
    assert args.ssl_key == "k.pem"
