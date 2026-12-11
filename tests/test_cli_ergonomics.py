"""Tests for CLI init/doctor ergonomics, LAN URL discovery, and port conflict handling."""

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path

from ai_anki.cli import main
from ai_anki.web.server import discover_local_ips, run_web_studio


def test_cli_init_creates_scaffold_and_preserves_existing(tmp_path: Path, capsys):
    ws = tmp_path / "fresh_ws"
    rc = main(["init", "--dir", str(ws), "--with-starter"])
    assert rc == 0

    assert (ws / "cards").is_dir()
    assert (ws / "config.toml").is_file()
    assert (ws / ".env").is_file()
    assert (ws / "cards" / "getting_started.md").is_file()

    # Customize config.toml & .env and ensure re-running init never overwrites them
    (ws / "config.toml").write_text('[anki]\ndefault_deck = "CustomDeck"\n', encoding="utf-8")
    (ws / ".env").write_text("AI_ANKI_PLOT_PASSWORD=keep_me\n", encoding="utf-8")

    rc2 = main(["init", "--dir", str(ws), "--with-starter"])
    assert rc2 == 0
    assert "CustomDeck" in (ws / "config.toml").read_text(encoding="utf-8")
    assert "keep_me" in (ws / ".env").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert "[SKIP]" in out


def test_cli_doctor_reports_status_without_leaking_secrets(tmp_path: Path, monkeypatch, capsys):
    ws = tmp_path / "doctor_ws"
    (ws / "cards").mkdir(parents=True)
    (ws / "cards" / "demo.md").write_text("# 牌组：测试\n## [d1] A\n**问**：Q\n**答**：A\n", encoding="utf-8")
    (ws / ".env").write_text("AI_ANKI_PLOT_PASSWORD=super_secret_env_value\n", encoding="utf-8")
    (ws / "config.toml").write_text(
        """
[plot]
url = "https://example.invalid/plot"
password = "super_secret_toml_value"

[anki]
anki_connect_url = "http://127.0.0.1:59999"
""",
        encoding="utf-8",
    )

    monkeypatch.chdir(ws)
    rc = main(["doctor"])
    assert rc == 0

    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "[OK]   Python" in combined
    assert "[OK]   核心依赖" in combined
    assert "[OK]   卡片目录" in combined
    assert "super_secret_env_value" not in combined
    assert "super_secret_toml_value" not in combined


def test_discover_local_ips_and_port_in_use_handling(tmp_path: Path, capsys):
    ips = discover_local_ips()
    assert isinstance(ips, list)
    for ip in ips:
        addr = ipaddress.ip_address(ip)
        assert addr.version == 4
        assert not addr.is_loopback

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        busy_port = sock.getsockname()[1]

        rc = run_web_studio(host="127.0.0.1", port=busy_port, workspace_dir=tmp_path)
        assert rc == 2
        out = capsys.readouterr().out
        assert str(busy_port) in out
        assert "端口" in out
    finally:
        sock.close()
