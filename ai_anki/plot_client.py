"""Cloud plot-renderer client with SHA-256 disk caching and Pillow HD compression."""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import requests

from .media import compress_image_bytes
from .models import MediaAsset

DEFAULT_PLOT_URL = ""


@dataclass
class PlotConfig:
    """Configuration for cloud plot rendering and image compression."""

    enabled: bool = True
    base_url: str = DEFAULT_PLOT_URL
    token: str = ""
    password: str = ""
    cache_dir: Path = Path(".ai_anki_cache/plots")
    image_format: Literal["webp", "png"] = "webp"
    max_width: int = 1200
    webp_quality: int = 88
    timeout_sec: int = 25


class PlotClient:
    """Calls cloud plot-renderer API, compresses 300 DPI PNGs, and caches assets by SHA-256."""

    def __init__(self, config: PlotConfig | None = None):
        self.config = config or PlotConfig()
        self.config.cache_dir.mkdir(parents=True, exist_ok=True)
        self._session = requests.Session()
        self._logged_in = False

    def _ensure_auth(self) -> None:
        if not self.config.base_url.strip():
            raise RuntimeError(
                "未配置云端绘图服务地址：请在 config.toml ([plot].url) 或环境变量 AI_ANKI_PLOT_URL 中设置，"
                "或使用 --no-plot 跳过绘图块执行。"
            )
        if self.config.token:
            self._session.headers["Authorization"] = f"Bearer {self.config.token}"
            return
        if self._logged_in:
            return
        if not self.config.password:
            raise RuntimeError(
                "Plot rendering requires plot-renderer credentials (set AI_ANKI_PLOT_TOKEN / AI_ANKI_PLOT_PASSWORD "
                "or pass --no-plot)."
            )
        base = self.config.base_url.rstrip("/")
        resp = self._session.post(
            f"{base}/api/login",
            json={"password": self.config.password},
            timeout=self.config.timeout_sec,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"plot-renderer login failed (HTTP {resp.status_code}): {resp.text[:200]}")
        self._logged_in = True

    def render_block(self, code: str, card_id: str, block_index: int) -> list[MediaAsset]:
        """Render a single Python plotting code block to cached compressed image asset(s)."""
        if not self.config.enabled:
            return []

        digest = hashlib.sha256(
            json.dumps(
                {
                    "code": code.strip(),
                    "fmt": self.config.image_format,
                    "max_w": self.config.max_width,
                    "q": self.config.webp_quality,
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        meta_path = self.config.cache_dir / f"{digest}.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                assets: list[MediaAsset] = []
                all_exist = True
                for item in meta.get("assets", []):
                    p = self.config.cache_dir / item["filename"]
                    if not p.exists():
                        all_exist = False
                        break
                    assets.append(
                        MediaAsset(
                            filename=item["filename"],
                            path=p,
                            source_kind="plot",
                            original_bytes=item.get("original_bytes", 0),
                            compressed_bytes=item.get("compressed_bytes", p.stat().st_size),
                        )
                    )
                if all_exist and assets:
                    return assets
            except Exception:
                pass

        self._ensure_auth()
        base = self.config.base_url.rstrip("/")
        resp = self._session.post(
            f"{base}/api/render",
            json={"blocks": [code]},
            timeout=self.config.timeout_sec,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"plot-renderer /api/render HTTP {resp.status_code} for [{card_id}]: {resp.text[:200]}")

        data = resp.json()
        if not data.get("ok"):
            raise RuntimeError(f"plot-renderer failed for [{card_id}]: {data.get('error', 'unknown error')}")

        results = data.get("results") or []
        if not results:
            raise RuntimeError(f"plot-renderer returned empty results for [{card_id}]")

        first = results[0]
        if first.get("error"):
            raise RuntimeError(f"Plot code error in [{card_id}] block #{block_index}: {first['error']}")

        raw_images = first.get("images") or []
        if not raw_images:
            raise RuntimeError(f"Plot code in [{card_id}] block #{block_index} produced 0 images")

        assets_out: list[MediaAsset] = []
        meta_items: list[dict] = []
        for img_idx, b64_or_data_uri in enumerate(raw_images):
            b64_str = b64_or_data_uri
            if b64_str.startswith("data:image/"):
                b64_str = b64_str.split(",", 1)[1]
            raw_png = base64.b64decode(b64_str)
            compressed_bytes, ext = compress_image_bytes(
                raw_png,
                image_format=self.config.image_format,
                max_width=self.config.max_width,
                webp_quality=self.config.webp_quality,
            )

            fname = f"ai_plot_{digest[:16]}_{img_idx}.{ext}"
            out_path = self.config.cache_dir / fname
            out_path.write_bytes(compressed_bytes)

            asset = MediaAsset(
                filename=fname,
                path=out_path,
                source_kind="plot",
                original_bytes=len(raw_png),
                compressed_bytes=len(compressed_bytes),
            )
            assets_out.append(asset)
            meta_items.append(
                {
                    "filename": fname,
                    "original_bytes": len(raw_png),
                    "compressed_bytes": len(compressed_bytes),
                }
            )

        meta_path.write_text(json.dumps({"assets": meta_items}, ensure_ascii=False, indent=2), encoding="utf-8")
        return assets_out
