"""Standard-library ThreadingHTTPServer backend for AI_to_Anki Web Studio."""

from __future__ import annotations

import errno
import json
import os
import secrets
import shutil
import socket
import ssl
import tempfile
import traceback
import urllib.parse
import webbrowser
from dataclasses import asdict
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..anki_connect import (
    AnkiConnectClient,
    AnkiConnectError,
    export_hard_cards,
    format_hard_cards_markdown,
    sync_cards_to_anki,
)
from ..apkg_exporter import export_apkg
from ..config import AppConfig, load_config
from ..linter import lint_cards
from ..media import process_local_image
from ..models import CardSpec, CardType, LintIssue, RenderedCard
from ..parser import parse_files, parse_markdown
from ..plot_client import PlotClient, PlotConfig
from ..preview import _embed_local_images, _render_cloze_preview
from ..renderer import render_card
from ..state import SyncState
from ..templates import build_css

STATIC_DIR = Path(__file__).resolve().parent / "static"
ALLOWED_EXTS = {".md", ".markdown"}
MAX_BODY_BYTES = 4 * 1024 * 1024  # 4 MB


def _ip_priority(ip: str) -> tuple[int, str]:
    if ip.startswith("100."):
        return (0, ip)
    if ip.startswith("192.168."):
        return (1, ip)
    if ip.startswith("10."):
        return (2, ip)
    if ip.startswith("172."):
        return (3, ip)
    return (4, ip)


def discover_local_ips() -> list[str]:
    """Return sorted non-loopback IPv4 addresses for LAN / Tailscale access hints."""
    found: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip and not ip.startswith(("127.", "169.254.", "0.")):
                found.add(ip)
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = str(s.getsockname()[0])
            if ip and not ip.startswith(("127.", "169.254.", "0.")):
                found.add(ip)
    except OSError:
        pass
    return sorted(found, key=_ip_priority)


class ApiError(Exception):
    """Structured HTTP API error."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class WebStudioContext:
    """Shared state and business logic for Web Studio HTTP handlers."""

    def __init__(
        self,
        workspace_dir: Path | None = None,
        cards_dir: Path | None = None,
        config_path: Path | None = None,
    ):
        self.workspace_dir = (workspace_dir or Path.cwd()).resolve()
        self.cards_dir = (cards_dir or (self.workspace_dir / "cards")).resolve()
        self.examples_dir = (self.workspace_dir / "examples").resolve()
        self.config_path = config_path
        self.bound_port: int | None = None
        self.scheme: str = "http"
        self.cards_dir.mkdir(parents=True, exist_ok=True)
        self._download_dir = Path(tempfile.mkdtemp(prefix="ai_anki_dl_"))
        self._downloads: dict[str, tuple[Path, str]] = {}

    def close(self) -> None:
        shutil.rmtree(self._download_dir, ignore_errors=True)

    def get_config(self) -> AppConfig:
        dotenv_path = self.workspace_dir / ".env"
        cfg_file = self.config_path if self.config_path is not None else (self.workspace_dir / "config.toml")
        cfg = load_config(config_path=cfg_file, dotenv_path=dotenv_path)
        if not cfg.cache_dir.is_absolute():
            cfg.cache_dir = (self.workspace_dir / cfg.cache_dir).resolve()
        if not cfg.state_file.is_absolute():
            cfg.state_file = (self.workspace_dir / cfg.state_file).resolve()
        return cfg

    def _is_within(self, child: Path, parent: Path) -> bool:
        try:
            child.resolve().relative_to(parent.resolve())
            return True
        except ValueError:
            return False

    def resolve_md_path(self, rel_path: str, write: bool = False) -> Path:
        raw = (rel_path or "").strip().replace("\\", "/")
        if not raw or raw.startswith("/") or ":" in raw.split("/")[0]:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"非法文件路径: {rel_path}")
        candidate = (self.workspace_dir / raw).resolve()

        if write:
            if not self._is_within(candidate, self.cards_dir):
                raise ApiError(HTTPStatus.FORBIDDEN, "仅允许写入 cards/ 目录下的 Markdown 文件")
        else:
            in_cards = self._is_within(candidate, self.cards_dir)
            in_examples = self.examples_dir.exists() and self._is_within(candidate, self.examples_dir)
            if not (in_cards or in_examples):
                raise ApiError(HTTPStatus.FORBIDDEN, "仅允许访问 cards/ 或 examples/ 下的文件")

        if candidate.suffix.lower() not in ALLOWED_EXTS:
            raise ApiError(HTTPStatus.BAD_REQUEST, "仅支持 .md 或 .markdown 文件")
        return candidate

    def list_files(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        roots = [(self.cards_dir, "cards", True)]
        if self.examples_dir.is_dir():
            roots.append((self.examples_dir, "examples", False))

        for root, group_name, writable in roots:
            if not root.exists():
                continue
            files = sorted(
                p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in ALLOWED_EXTS
            )
            for p in files:
                rel = p.relative_to(self.workspace_dir).as_posix()
                stat = p.stat()
                try:
                    cards = parse_markdown(p.read_text(encoding="utf-8"), source_file=str(p))
                    card_count = len(cards)
                except Exception:
                    card_count = 0
                items.append(
                    {
                        "path": rel,
                        "name": p.name,
                        "group": group_name,
                        "writable": writable,
                        "size": stat.st_size,
                        "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        "card_count": card_count,
                    }
                )
        return items

    def read_file(self, rel_path: str) -> dict[str, Any]:
        target = self.resolve_md_path(rel_path, write=False)
        if not target.is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, f"文件不存在: {rel_path}")
        return {
            "path": target.relative_to(self.workspace_dir).as_posix(),
            "writable": self._is_within(target, self.cards_dir),
            "content": target.read_text(encoding="utf-8"),
        }

    def _normalize_cards_path(self, rel_path: str) -> Path:
        norm = (rel_path or "").strip().replace("\\", "/")
        if norm.startswith("examples/"):
            raise ApiError(HTTPStatus.FORBIDDEN, "examples/ 为只读示例目录，禁止修改")
        if (
            norm
            and not norm.startswith(("cards/", "/", "../"))
            and ".." not in norm.split("/")
            and ":" not in norm.split("/")[0]
        ):
            norm = f"cards/{norm}"
        return self.resolve_md_path(norm, write=True)

    def _prune_empty_cards_dirs(self, start_dir: Path) -> None:
        cards_root = self.cards_dir.resolve()
        cur = start_dir.resolve()
        while cur != cards_root and self._is_within(cur, cards_root):
            if cur.is_dir() and not any(cur.iterdir()):
                cur.rmdir()
                cur = cur.parent
            else:
                break

    def save_file(self, rel_path: str, content: str) -> dict[str, Any]:
        target = self._normalize_cards_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        cards = parse_markdown(content, source_file=str(target))
        return {
            "ok": True,
            "path": target.relative_to(self.workspace_dir).as_posix(),
            "size": target.stat().st_size,
            "card_count": len(cards),
        }

    def delete_file(self, rel_path: str) -> dict[str, Any]:
        target = self._normalize_cards_path(rel_path)
        if not target.is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, f"文件不存在: {rel_path}")
        rel = target.relative_to(self.workspace_dir).as_posix()
        target.unlink()
        self._prune_empty_cards_dirs(target.parent)
        return {"ok": True, "deleted": rel}

    def rename_file(self, old_path: str, new_path: str) -> dict[str, Any]:
        src = self._normalize_cards_path(old_path)
        dst = self._normalize_cards_path(new_path)
        if not src.is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, f"源文件不存在: {old_path}")
        if src == dst:
            raise ApiError(HTTPStatus.BAD_REQUEST, "新旧文件路径相同")
        if dst.exists():
            dst_rel = dst.relative_to(self.workspace_dir).as_posix()
            raise ApiError(HTTPStatus.CONFLICT, f"目标文件已存在: {dst_rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        self._prune_empty_cards_dirs(src.parent)
        old_rel = src.relative_to(self.workspace_dir).as_posix()
        new_rel = dst.relative_to(self.workspace_dir).as_posix()
        return {"ok": True, "old_path": old_rel, "new_path": new_rel, "path": new_rel}

    def get_status(self) -> dict[str, Any]:
        cfg = self.get_config()
        client = AnkiConnectClient(url=cfg.anki_connect_url, timeout_sec=3)
        anki_online = False
        anki_version: int | None = None
        anki_error = ""
        try:
            anki_version = client.check_connection()
            anki_online = True
        except AnkiConnectError as exc:
            anki_error = str(exc).splitlines()[0]

        return {
            "ok": True,
            "workspace": str(self.workspace_dir),
            "cards_dir": self.cards_dir.relative_to(self.workspace_dir).as_posix()
            if self._is_within(self.cards_dir, self.workspace_dir)
            else str(self.cards_dir),
            "anki_connect": {
                "online": anki_online,
                "version": anki_version,
                "url": cfg.anki_connect_url,
                "error": anki_error,
            },
            "config": {
                "plot_url": cfg.plot_url,
                "has_plot_auth": bool(cfg.plot_token or cfg.plot_password),
                "image_format": cfg.image_format,
                "max_width": cfg.max_width,
                "webp_quality": cfg.webp_quality,
                "theme": cfg.theme,
                "default_deck": cfg.default_deck,
                "trigger_anki_sync": cfg.trigger_anki_sync,
            },
            "access_urls": [f"{self.scheme}://{ip}:{self.bound_port}" for ip in discover_local_ips()]
            if self.bound_port
            else [],
        }

    def _parse_cards_from_payload(self, payload: dict[str, Any], cfg: AppConfig) -> list[CardSpec]:
        deck = str(payload.get("deck") or cfg.default_deck).strip() or cfg.default_deck
        markdown_text = payload.get("markdown")
        raw_paths = payload.get("paths")

        if isinstance(raw_paths, list) and raw_paths:
            resolved_targets: list[Path] = []
            for rp in raw_paths:
                s = str(rp).strip().replace("\\", "/")
                if s in ("cards", "cards/"):
                    resolved_targets.append(self.cards_dir)
                elif s in ("examples", "examples/") and self.examples_dir.is_dir():
                    resolved_targets.append(self.examples_dir)
                else:
                    p = self.resolve_md_path(s, write=False)
                    if not p.is_file():
                        raise ApiError(HTTPStatus.NOT_FOUND, f"文件不存在: {s}")
                    resolved_targets.append(p)
            return parse_files(resolved_targets, default_deck=deck)

        if isinstance(markdown_text, str):
            source_path = str(payload.get("source_path") or "").strip()
            source_label = "<studio>"
            if source_path:
                try:
                    resolved = self.resolve_md_path(source_path, write=False)
                    source_label = str(resolved)
                except ApiError:
                    source_label = "<studio>"
            return parse_markdown(markdown_text, source_file=source_label, default_deck=deck)

        raise ApiError(HTTPStatus.BAD_REQUEST, "请提供 markdown 内容或 paths 文件列表")

    def _render_cards(self, cards: list[CardSpec], payload: dict[str, Any], cfg: AppConfig) -> list[RenderedCard]:
        enable_plot = bool(payload.get("enable_plot", False))
        img_fmt = payload.get("image_format") if payload.get("image_format") in ("webp", "png") else cfg.image_format
        max_width = int(payload.get("max_width") or cfg.max_width)
        webp_quality = int(payload.get("webp_quality") or cfg.webp_quality)
        plot_url = str(payload.get("plot_url") or cfg.plot_url).strip()
        plot_token = str(payload.get("plot_token") or cfg.plot_token).strip()
        plot_password = str(payload.get("plot_password") or cfg.plot_password).strip()

        plot_cb = None
        if enable_plot:
            plot_client = PlotClient(
                PlotConfig(
                    enabled=True,
                    base_url=plot_url,
                    token=plot_token,
                    password=plot_password,
                    cache_dir=cfg.cache_dir / "plots",
                    image_format=img_fmt,
                    max_width=max_width,
                    webp_quality=webp_quality,
                )
            )
            plot_cb = plot_client.render_block

        img_cache = cfg.cache_dir / "images"

        def _image_cb(src_path: Path):
            return process_local_image(
                src_path,
                cache_dir=img_cache,
                image_format=img_fmt,
                max_width=max_width,
                webp_quality=webp_quality,
            )

        try:
            return [render_card(c, plot_cb=plot_cb, image_cb=_image_cb) for c in cards]
        except RuntimeError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc

    def _serialize_issues(self, issues: list[LintIssue]) -> dict[str, Any]:
        errors = [asdict(i) | {"formatted": i.format()} for i in issues if i.level == "ERROR"]
        warnings = [asdict(i) | {"formatted": i.format()} for i in issues if i.level == "WARNING"]
        return {"errors": errors, "warnings": warnings, "ok": len(errors) == 0}

    def handle_lint(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        cards = self._parse_cards_from_payload(payload, cfg)
        issues = lint_cards(cards)
        res = self._serialize_issues(issues)
        res.update(
            {
                "card_count": len(cards),
                "cards": [
                    {
                        "card_id": c.card_id,
                        "title": c.title,
                        "deck": c.deck,
                        "card_type": c.card_type.value,
                        "category": c.category,
                        "tags": c.tags,
                        "line_number": c.line_number,
                    }
                    for c in cards
                ],
            }
        )
        return res

    def handle_preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        theme = payload.get("theme") if payload.get("theme") in ("minimal", "nord", "dracula") else cfg.theme
        cards = self._parse_cards_from_payload(payload, cfg)
        issues = lint_cards(cards)
        rendered = self._render_cards(cards, payload, cfg)

        media_map: dict[str, Path] = {}
        for rc in rendered:
            for m in rc.media:
                media_map[m.filename] = m.path

        cards_out = []
        for rc in rendered:
            front = _embed_local_images(rc.front_html, media_map)
            back = _embed_local_images(rc.back_html, media_map)
            extra = _embed_local_images(rc.extra_html, media_map)
            if rc.spec.card_type == CardType.CLOZE:
                front_display = _render_cloze_preview(front)
            else:
                front_display = front
            cards_out.append(
                {
                    "card_id": rc.spec.card_id,
                    "title": rc.spec.title,
                    "deck": rc.spec.deck,
                    "card_type": rc.spec.card_type.value,
                    "category": rc.spec.category,
                    "tags": rc.spec.tags,
                    "front_html": front_display,
                    "back_html": back,
                    "extra_html": extra,
                    "media": [
                        {
                            "filename": m.filename,
                            "source_kind": m.source_kind,
                            "original_bytes": m.original_bytes,
                            "compressed_bytes": m.compressed_bytes,
                        }
                        for m in rc.media
                    ],
                }
            )

        return {
            "ok": True,
            "theme": theme,
            "prettify_css": build_css(theme),
            "card_count": len(cards_out),
            "issues": self._serialize_issues(issues),
            "cards": cards_out,
        }

    def _register_apkg_download(self, rendered: list[RenderedCard], theme: str, name_hint: str) -> dict[str, Any]:
        token = secrets.token_urlsafe(12)
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in name_hint).strip("_") or "cards"
        filename = f"{safe_name}.apkg"
        out_path = self._download_dir / f"{token}_{filename}"
        export_apkg(rendered, out_path, theme=theme)
        self._downloads[token] = (out_path, filename)
        # Keep download cache bounded
        if len(self._downloads) > 20:
            oldest = next(iter(self._downloads))
            old_path, _ = self._downloads.pop(oldest)
            old_path.unlink(missing_ok=True)
        return {
            "download_url": f"/api/download/{token}",
            "filename": filename,
            "bytes": out_path.stat().st_size,
        }

    def handle_build(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        theme = payload.get("theme") if payload.get("theme") in ("minimal", "nord", "dracula") else cfg.theme
        force = bool(payload.get("force", False))
        cards = self._parse_cards_from_payload(payload, cfg)
        if not cards:
            raise ApiError(HTTPStatus.BAD_REQUEST, "未解析到任何卡片（请检查 ## 标题格式）")
        issues = lint_cards(cards)
        serialized_issues = self._serialize_issues(issues)
        if not serialized_issues["ok"] and not force:
            raise ApiError(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                f"存在 {len(serialized_issues['errors'])} 个 Lint 错误，请修复后重试或勾选「忽略 Error 强行执行」",
            )

        rendered = self._render_cards(cards, payload, cfg)
        dl = self._register_apkg_download(rendered, theme=theme, name_hint=str(payload.get("name") or "ai_anki_cards"))
        return {
            "ok": True,
            "note_count": len(rendered),
            "media_count": sum(len(c.media) for c in rendered),
            "issues": serialized_issues,
            **dl,
        }

    def handle_sync(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        theme = payload.get("theme") if payload.get("theme") in ("minimal", "nord", "dracula") else cfg.theme
        force = bool(payload.get("force", False))
        dry_run = bool(payload.get("dry_run", False))
        prune = bool(payload.get("prune", False))
        trigger_sync = bool(payload.get("trigger_anki_sync", cfg.trigger_anki_sync))
        fallback_apkg = bool(payload.get("fallback_apkg", True))
        anki_url = str(payload.get("anki_url") or cfg.anki_connect_url).strip()

        cards = self._parse_cards_from_payload(payload, cfg)
        if not cards:
            raise ApiError(HTTPStatus.BAD_REQUEST, "未解析到任何卡片（请检查 ## 标题格式）")
        issues = lint_cards(cards)
        serialized_issues = self._serialize_issues(issues)
        if not serialized_issues["ok"] and not force:
            return {
                "ok": False,
                "blocked_by_lint": True,
                "issues": serialized_issues,
                "card_count": len(cards),
                "message": f"存在 {len(serialized_issues['errors'])} 个 Lint 错误，已阻止写入",
            }

        rendered = self._render_cards(cards, payload, cfg)
        state = SyncState(cfg.state_file)
        client = AnkiConnectClient(url=anki_url)

        try:
            actions = sync_cards_to_anki(
                rendered,
                state=state,
                client=client,
                theme=theme,
                prune=prune,
                dry_run=dry_run,
            )
            synced_cloud = False
            if trigger_sync and not dry_run:
                client.trigger_sync()
                synced_cloud = True
        except AnkiConnectError as exc:
            resp: dict[str, Any] = {
                "ok": False,
                "anki_offline": True,
                "error": str(exc),
                "issues": serialized_issues,
                "card_count": len(rendered),
            }
            if fallback_apkg and not dry_run:
                dl = self._register_apkg_download(rendered, theme=theme, name_hint="fallback_cards")
                resp["fallback"] = dl
            return resp

        summary: dict[str, int] = {}
        for a in actions:
            summary[a.kind] = summary.get(a.kind, 0) + 1

        return {
            "ok": True,
            "dry_run": dry_run,
            "synced_cloud": synced_cloud,
            "card_count": len(rendered),
            "summary": summary,
            "actions": [asdict(a) for a in actions],
            "issues": serialized_issues,
        }

    def handle_export_hard(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.get_config()
        anki_url = str(payload.get("anki_url") or cfg.anki_connect_url).strip()
        deck = str(payload.get("deck") or "").strip()
        min_lapses = int(payload.get("min_lapses", 3))
        include_leech = bool(payload.get("include_leech", True))
        query = str(payload.get("query") or "").strip()
        limit = max(1, min(100, int(payload.get("limit", 20))))

        client = AnkiConnectClient(url=anki_url)
        try:
            hard_cards = export_hard_cards(
                client,
                deck=deck,
                min_lapses=min_lapses,
                include_leech=include_leech,
                query=query,
                limit=limit,
            )
        except AnkiConnectError as exc:
            raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc)) from exc

        return {
            "ok": True,
            "count": len(hard_cards),
            "hard_cards": hard_cards,
            "markdown": format_hard_cards_markdown(hard_cards),
        }

    def get_download(self, token: str) -> tuple[Path, str]:
        item = self._downloads.get(token)
        if not item or not item[0].is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, "下载链接不存在或已过期，请重新生成")
        return item


class WebStudioServer(ThreadingHTTPServer):
    """ThreadingHTTPServer bound to a WebStudioContext."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], context: WebStudioContext):
        self.studio = context
        super().__init__(server_address, _StudioHandler)
        self.studio.bound_port = int(self.server_address[1])


class _StudioHandler(BaseHTTPRequestHandler):
    server: WebStudioServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, status: int, body: bytes, content_type: str, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "无效 Content-Length") from exc
        if length > MAX_BODY_BYTES:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "请求体过大（上限 4MB）")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"JSON 解析失败: {exc}") from exc
        if not isinstance(obj, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "JSON 根对象必须是字典")
        return obj

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if route in ("/", "/index.html"):
                index_file = STATIC_DIR / "index.html"
                if not index_file.is_file():
                    raise ApiError(HTTPStatus.NOT_FOUND, "前端页面 index.html 缺失")
                self._send_bytes(
                    HTTPStatus.OK,
                    index_file.read_bytes(),
                    "text/html; charset=utf-8",
                    {"Cache-Control": "no-cache"},
                )
                return

            if route == "/api/status":
                self._send_json(HTTPStatus.OK, self.server.studio.get_status())
                return

            if route == "/api/files":
                self._send_json(HTTPStatus.OK, {"ok": True, "files": self.server.studio.list_files()})
                return

            if route == "/api/file":
                rel = (qs.get("path") or [""])[0]
                self._send_json(HTTPStatus.OK, {"ok": True, **self.server.studio.read_file(rel)})
                return

            if route.startswith("/api/download/"):
                token = route.split("/api/download/", 1)[1].strip("/")
                file_path, filename = self.server.studio.get_download(token)
                encoded_fn = urllib.parse.quote(filename)
                self._send_bytes(
                    HTTPStatus.OK,
                    file_path.read_bytes(),
                    "application/octet-stream",
                    {
                        "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded_fn}",
                        "Cache-Control": "no-store",
                    },
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知接口: {route}"})
        except ApiError as exc:
            self._send_json(exc.status, {"ok": False, "error": exc.message})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": f"服务器内部错误: {exc}"})

    def do_POST(self) -> None:
        route = urllib.parse.urlparse(self.path).path
        try:
            payload = self._read_json_body()
            if route == "/api/file":
                res = self.server.studio.save_file(str(payload.get("path") or ""), str(payload.get("content") or ""))
                self._send_json(HTTPStatus.OK, res)
                return
            if route == "/api/file/rename":
                res = self.server.studio.rename_file(
                    str(payload.get("old_path") or ""),
                    str(payload.get("new_path") or ""),
                )
                self._send_json(HTTPStatus.OK, res)
                return
            if route == "/api/file/delete":
                res = self.server.studio.delete_file(str(payload.get("path") or ""))
                self._send_json(HTTPStatus.OK, res)
                return
            if route == "/api/lint":
                self._send_json(HTTPStatus.OK, self.server.studio.handle_lint(payload))
                return
            if route == "/api/preview":
                self._send_json(HTTPStatus.OK, self.server.studio.handle_preview(payload))
                return
            if route == "/api/build":
                self._send_json(HTTPStatus.OK, self.server.studio.handle_build(payload))
                return
            if route == "/api/sync":
                self._send_json(HTTPStatus.OK, self.server.studio.handle_sync(payload))
                return
            if route == "/api/export-hard":
                self._send_json(HTTPStatus.OK, self.server.studio.handle_export_hard(payload))
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知接口: {route}"})
        except ApiError as exc:
            self._send_json(exc.status, {"ok": False, "error": exc.message})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": f"服务器内部错误: {exc}"})

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            if route == "/api/file":
                rel = (qs.get("path") or [""])[0]
                if not rel and int(self.headers.get("Content-Length", "0") or "0") > 0:
                    rel = str(self._read_json_body().get("path") or "")
                res = self.server.studio.delete_file(rel)
                self._send_json(HTTPStatus.OK, res)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知接口: {route}"})
        except ApiError as exc:
            self._send_json(exc.status, {"ok": False, "error": exc.message})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": f"服务器内部错误: {exc}"})


def run_web_studio(
    host: str = "0.0.0.0",
    port: int = 18766,
    workspace_dir: Path | None = None,
    cards_dir: Path | None = None,
    config_path: Path | None = None,
    open_browser: bool = False,
    ssl_cert: Path | None = None,
    ssl_key: Path | None = None,
) -> int:
    """Start the blocking Web Studio HTTP/HTTPS server until interrupted."""
    if bool(ssl_cert) != bool(ssl_key):
        print("启用 HTTPS 必须同时提供 --ssl-cert 与 --ssl-key")
        return 2
    if ssl_cert is not None and not ssl_cert.is_file():
        print(f"TLS 证书文件不存在: {ssl_cert}")
        return 2
    if ssl_key is not None and not ssl_key.is_file():
        print(f"TLS 私钥文件不存在: {ssl_key}")
        return 2

    ctx = WebStudioContext(workspace_dir=workspace_dir, cards_dir=cards_dir, config_path=config_path)
    try:
        srv = WebStudioServer((host, port), ctx)
    except OSError as exc:
        ctx.close()
        in_use_errnos = {getattr(errno, "EADDRINUSE", 98), 10048, 98, 48}
        winerr = getattr(exc, "winerror", None)
        if exc.errno in in_use_errnos or winerr in (10048, 10013):
            print(
                f"端口 {port} 已被占用（或被系统/Hyper-V 保留）：若已有 Web Studio 正在运行，可直接访问 http://127.0.0.1:{port}，或使用 --port 更换端口",
            )
            return 2
        raise

    if ssl_cert is not None and ssl_key is not None:
        try:
            ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ssl_ctx.load_cert_chain(certfile=str(ssl_cert), keyfile=str(ssl_key))
            srv.socket = ssl_ctx.wrap_socket(srv.socket, server_side=True)
            ctx.scheme = "https"
        except Exception as exc:
            srv.server_close()
            ctx.close()
            print(f"加载 TLS 证书/私钥失败: {exc}")
            return 2

    actual_port = srv.server_address[1]
    local_url = f"{ctx.scheme}://127.0.0.1:{actual_port}"
    print(f"AI_to_Anki Web Studio 已启动 ({ctx.scheme.upper()} 监听 {host}:{actual_port})")
    print(f"本机访问: {local_url}")
    if host in ("0.0.0.0", "::", ""):
        for ip in discover_local_ips():
            print(f"远程/手机访问: {ctx.scheme}://{ip}:{actual_port}")
    print(f"工作区: {ctx.workspace_dir} | 卡片目录: {ctx.cards_dir}")
    if open_browser:
        webbrowser.open(local_url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭 Web Studio...")
    finally:
        srv.server_close()
        ctx.close()
    return 0
