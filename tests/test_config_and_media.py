"""Tests for config.toml / .env precedence, local image compression, and CLI integration."""

import io
import zipfile
from pathlib import Path

from PIL import Image

from ai_anki.apkg_exporter import export_apkg
from ai_anki.config import load_config
from ai_anki.linter import lint_cards
from ai_anki.media import process_local_image
from ai_anki.parser import parse_files
from ai_anki.renderer import render_card


def _make_png_bytes(width: int = 1600, height: int = 900) -> bytes:
    img = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_load_config_precedence(tmp_path: Path, monkeypatch):
    toml_path = tmp_path / "config.toml"
    toml_path.write_text(
        """
[plot]
url = "https://toml.example.com/plot"
image_format = "png"
max_width = 900

[anki]
theme = "nord"
default_deck = "高数"
trigger_anki_sync = true
""",
        encoding="utf-8",
    )
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text('AI_ANKI_PLOT_URL="https://dotenv.example.com/plot"\nAI_ANKI_PLOT_PASSWORD="pw_from_dotenv"\n', encoding="utf-8")

    monkeypatch.setenv("AI_ANKI_PLOT_PASSWORD", "pw_from_env")
    monkeypatch.delenv("AI_ANKI_PLOT_URL", raising=False)

    cfg = load_config(config_path=toml_path, dotenv_path=dotenv_path)
    assert cfg.plot_url == "https://dotenv.example.com/plot"
    assert cfg.plot_password == "pw_from_env"
    assert cfg.image_format == "png"
    assert cfg.max_width == 900
    assert cfg.theme == "nord"
    assert cfg.default_deck == "高数"
    assert cfg.trigger_anki_sync is True


def test_local_image_embedding_and_missing_warning(tmp_path: Path):
    img_dir = tmp_path / "figs"
    img_dir.mkdir()
    local_png = img_dir / "circuit_shot.png"
    local_png.write_bytes(_make_png_bytes(1800, 1000))

    md_file = tmp_path / "notes.md"
    md_file.write_text(
        """# 牌组：截图测试

## [img-01] 本地截图卡
**问**：看图分析
![电路截图](./figs/circuit_shot.png "截图标题")
**答**：已正常压缩打包。

## [img-02] 缺失截图告警
**问**：缺失测试
![不存在](./figs/missing.png)
**答**：应产生警告。
""",
        encoding="utf-8",
    )

    cards = parse_files([md_file])
    issues = lint_cards(cards)
    assert any("Local image not found" in i.message and "missing.png" in i.message for i in issues)
    assert not any("circuit_shot.png" in i.message for i in issues)

    cache_dir = tmp_path / "cache" / "images"
    rendered = [
        render_card(
            c,
            image_cb=lambda p: process_local_image(p, cache_dir=cache_dir, image_format="webp", max_width=1200),
        )
        for c in cards
    ]
    assert len(rendered[0].media) == 1
    asset = rendered[0].media[0]
    assert asset.filename.startswith("ai_img_") and asset.filename.endswith(".webp")
    assert asset.filename in rendered[0].front_html

    # Resized down from 1800px to 1200px
    with Image.open(asset.path) as out_img:
        assert out_img.width == 1200

    apkg_path = tmp_path / "local_img.apkg"
    export_apkg(rendered, apkg_path)
    with zipfile.ZipFile(apkg_path) as zf:
        assert asset.filename in zf.read("media").decode("utf-8")
