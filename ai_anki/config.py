"""Unified configuration loader: CLI > Env > config.toml > defaults."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DEFAULT_ANKI_CONNECT_URL = "http://127.0.0.1:8765"


@dataclass
class AppConfig:
    """Runtime settings resolved from config.toml, .env, and environment variables."""

    plot_url: str = ""
    plot_token: str = ""
    plot_password: str = ""
    cache_dir: Path = Path(".ai_anki_cache")
    image_format: Literal["webp", "png"] = "webp"
    max_width: int = 1200
    webp_quality: int = 88

    anki_connect_url: str = DEFAULT_ANKI_CONNECT_URL
    theme: Literal["minimal", "nord", "dracula"] = "minimal"
    default_deck: str = "AI制卡"
    state_file: Path = Path(".ai_anki_state.json")
    trigger_anki_sync: bool = False


def _load_dotenv(dotenv_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip("\"'")
        if k:
            values[k] = v
    return values


def load_config(config_path: Path | None = None, dotenv_path: Path | None = None) -> AppConfig:
    """Load AppConfig merging config.toml, .env, and process environment variables."""
    cfg = AppConfig()

    toml_file = config_path if config_path is not None else Path("config.toml")
    if toml_file.is_file():
        data = tomllib.loads(toml_file.read_text(encoding="utf-8"))
        plot_sec = data.get("plot", {})
        anki_sec = data.get("anki", {})

        if isinstance(plot_sec, dict):
            if plot_sec.get("url"):
                cfg.plot_url = str(plot_sec["url"]).strip()
            if plot_sec.get("token"):
                cfg.plot_token = str(plot_sec["token"]).strip()
            if plot_sec.get("password"):
                cfg.plot_password = str(plot_sec["password"]).strip()
            if plot_sec.get("cache_dir"):
                cfg.cache_dir = Path(str(plot_sec["cache_dir"]))
            if plot_sec.get("image_format") in ("webp", "png"):
                cfg.image_format = plot_sec["image_format"]
            if "max_width" in plot_sec:
                cfg.max_width = int(plot_sec["max_width"])
            if "webp_quality" in plot_sec:
                cfg.webp_quality = int(plot_sec["webp_quality"])

        if isinstance(anki_sec, dict):
            if anki_sec.get("anki_connect_url"):
                cfg.anki_connect_url = str(anki_sec["anki_connect_url"]).strip()
            if anki_sec.get("theme") in ("minimal", "nord", "dracula"):
                cfg.theme = anki_sec["theme"]
            if anki_sec.get("default_deck"):
                cfg.default_deck = str(anki_sec["default_deck"]).strip()
            if anki_sec.get("state_file"):
                cfg.state_file = Path(str(anki_sec["state_file"]))
            if "trigger_anki_sync" in anki_sec:
                cfg.trigger_anki_sync = bool(anki_sec["trigger_anki_sync"])

    dotenv_vals = _load_dotenv(dotenv_path if dotenv_path is not None else Path(".env"))

    def _env_or_dotenv(name: str) -> str:
        return os.environ.get(name) or dotenv_vals.get(name, "")

    if v := _env_or_dotenv("AI_ANKI_PLOT_URL"):
        cfg.plot_url = v
    if v := _env_or_dotenv("AI_ANKI_PLOT_TOKEN"):
        cfg.plot_token = v
    if v := _env_or_dotenv("AI_ANKI_PLOT_PASSWORD"):
        cfg.plot_password = v
    if v := _env_or_dotenv("AI_ANKI_ANKI_CONNECT_URL"):
        cfg.anki_connect_url = v

    return cfg
