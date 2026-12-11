"""Shared image compression and local media caching utilities."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Literal

from PIL import Image

from .models import MediaAsset


def compress_image_bytes(
    raw_bytes: bytes,
    image_format: Literal["webp", "png"] = "webp",
    max_width: int = 1200,
    webp_quality: int = 88,
) -> tuple[bytes, str]:
    """Resize oversized images to max_width and compress to WebP or optimized PNG."""
    img = Image.open(io.BytesIO(raw_bytes))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[3])
        img = bg

    if max_width > 0 and img.width > max_width:
        ratio = max_width / float(img.width)
        new_size = (max_width, max(1, int(round(img.height * ratio))))
        img = img.resize(new_size, Image.Resampling.LANCZOS)

    out = io.BytesIO()
    if image_format == "webp":
        img.save(out, format="WEBP", quality=webp_quality, method=6)
        return out.getvalue(), "webp"
    img.save(out, format="PNG", optimize=True)
    return out.getvalue(), "png"


def process_local_image(
    source_path: Path,
    cache_dir: Path,
    image_format: Literal["webp", "png"] = "webp",
    max_width: int = 1200,
    webp_quality: int = 88,
) -> MediaAsset:
    """Compress and cache a local image asset by content SHA-256."""
    raw_bytes = source_path.read_bytes()
    digest = hashlib.sha256(
        raw_bytes + f"|{image_format}|{max_width}|{webp_quality}".encode("utf-8")
    ).hexdigest()

    cache_dir.mkdir(parents=True, exist_ok=True)
    fname = f"ai_img_{digest[:16]}.{image_format}"
    out_path = cache_dir / fname

    if not out_path.exists():
        compressed, ext = compress_image_bytes(
            raw_bytes,
            image_format=image_format,
            max_width=max_width,
            webp_quality=webp_quality,
        )
        fname = f"ai_img_{digest[:16]}.{ext}"
        out_path = cache_dir / fname
        out_path.write_bytes(compressed)

    return MediaAsset(
        filename=fname,
        path=out_path,
        source_kind="local",
        original_bytes=len(raw_bytes),
        compressed_bytes=out_path.stat().st_size,
    )
