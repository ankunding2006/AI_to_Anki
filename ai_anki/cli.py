"""Command-line entrypoint for AI_to_Anki."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .anki_connect import (
    AnkiConnectClient,
    AnkiConnectError,
    export_hard_cards,
    format_hard_cards_markdown,
    sync_cards_to_anki,
)
from .apkg_exporter import export_apkg
from .config import AppConfig, load_config
from .linter import lint_cards
from .media import process_local_image
from .models import RenderedCard
from .parser import parse_files
from .plot_client import PlotClient, PlotConfig
from .preview import generate_preview_html
from .renderer import render_card
from .state import SyncState


def _resolve_config(args: argparse.Namespace) -> AppConfig:
    cfg_path = Path(args.config) if getattr(args, "config", "") else None
    cfg = load_config(config_path=cfg_path)

    if getattr(args, "plot_url", ""):
        cfg.plot_url = args.plot_url
    if getattr(args, "plot_token", ""):
        cfg.plot_token = args.plot_token
    if getattr(args, "plot_password", ""):
        cfg.plot_password = args.plot_password
    if getattr(args, "cache_dir", ""):
        cfg.cache_dir = Path(args.cache_dir)
    if getattr(args, "image_format", ""):
        cfg.image_format = args.image_format
    if getattr(args, "max_width", None) is not None:
        cfg.max_width = args.max_width
    if getattr(args, "webp_quality", None) is not None:
        cfg.webp_quality = args.webp_quality

    if getattr(args, "anki_url", ""):
        cfg.anki_connect_url = args.anki_url
    if getattr(args, "theme", ""):
        cfg.theme = args.theme
    if getattr(args, "deck", ""):
        cfg.default_deck = args.deck
    if getattr(args, "state_file", ""):
        cfg.state_file = Path(args.state_file)
    if getattr(args, "trigger_anki_sync", False):
        cfg.trigger_anki_sync = True

    return cfg


def _build_plot_client(args: argparse.Namespace, cfg: AppConfig) -> PlotClient:
    plot_cfg = PlotConfig(
        enabled=not args.no_plot,
        base_url=cfg.plot_url,
        token=cfg.plot_token,
        password=cfg.plot_password,
        cache_dir=cfg.cache_dir / "plots",
        image_format=cfg.image_format,
        max_width=cfg.max_width,
        webp_quality=cfg.webp_quality,
    )
    return PlotClient(plot_cfg)


def _render_all(cards, plot_client: PlotClient, cfg: AppConfig) -> list[RenderedCard]:
    plot_cb = plot_client.render_block if plot_client.config.enabled else None
    img_cache = cfg.cache_dir / "images"

    def _image_cb(src_path: Path):
        return process_local_image(
            src_path,
            cache_dir=img_cache,
            image_format=cfg.image_format,
            max_width=cfg.max_width,
            webp_quality=cfg.webp_quality,
        )

    return [render_card(c, plot_cb=plot_cb, image_cb=_image_cb) for c in cards]


def _add_common_config_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", default="", help="指定 TOML 配置文件路径（默认读取 ./config.toml）")
    p.add_argument("--deck", default="", help="默认牌组名（文件内未指定时使用）")


def _add_common_plot_args(p: argparse.ArgumentParser) -> None:
    _add_common_config_args(p)
    p.add_argument("--no-plot", action="store_true", help="跳过云端绘图块执行（仅保留代码块）")
    p.add_argument("--plot-url", default="", help="plot-renderer 地址（覆盖 config.toml / 环境变量）")
    p.add_argument("--plot-token", default="", help="plot-renderer Bearer/Cookie token")
    p.add_argument("--plot-password", default="", help="plot-renderer 登录密码")
    p.add_argument("--cache-dir", default="", help="媒体压缩缓存根目录（默认 .ai_anki_cache）")
    p.add_argument("--image-format", choices=["webp", "png"], default="", help="图片压缩格式（默认 webp）")
    p.add_argument("--max-width", type=int, default=None, help="图片最大宽度像素（默认 1200）")
    p.add_argument("--webp-quality", type=int, default=None, help="WebP 质量 1-100（默认 88）")


def _print_lint_report(issues) -> bool:
    errors = [i for i in issues if i.level == "ERROR"]
    warnings = [i for i in issues if i.level == "WARNING"]
    for i in issues:
        print(i.format(), file=sys.stderr)
    print(f"Lint 完成: {len(errors)} error(s), {len(warnings)} warning(s)")
    return len(errors) == 0


def cmd_lint(args: argparse.Namespace) -> int:
    cfg = _resolve_config(args)
    cards = parse_files([Path(p) for p in args.inputs], default_deck=cfg.default_deck)
    print(f"解析卡片总数: {len(cards)}")
    issues = lint_cards(cards)
    ok = _print_lint_report(issues)
    return 0 if ok else 2


def cmd_build(args: argparse.Namespace) -> int:
    cfg = _resolve_config(args)
    cards = parse_files([Path(p) for p in args.inputs], default_deck=cfg.default_deck)
    if not cards:
        print("未解析到任何卡片（请检查 ## 标题格式）", file=sys.stderr)
        return 1
    issues = lint_cards(cards)
    ok = _print_lint_report(issues)
    if not ok and not args.force:
        return 2

    plot_client = _build_plot_client(args, cfg)
    rendered = _render_all(cards, plot_client, cfg)

    out_apkg = Path(args.output)
    export_apkg(rendered, out_apkg, theme=cfg.theme)
    media_total = sum(len(c.media) for c in rendered)
    print(f"已生成 .apkg: {out_apkg} ({len(rendered)} 张笔记, {media_total} 张插图)")

    if args.preview:
        prev_path = generate_preview_html(rendered, Path(args.preview), issues=issues, theme=cfg.theme)
        print(f"已生成预览 HTML: {prev_path}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    cfg = _resolve_config(args)
    cards = parse_files([Path(p) for p in args.inputs], default_deck=cfg.default_deck)
    if not cards:
        print("未解析到任何卡片（请检查 ## 标题格式）", file=sys.stderr)
        return 1
    issues = lint_cards(cards)
    ok = _print_lint_report(issues)
    if not ok and not args.force:
        return 2

    plot_client = _build_plot_client(args, cfg)
    rendered = _render_all(cards, plot_client, cfg)

    if args.preview:
        prev_path = generate_preview_html(rendered, Path(args.preview), issues=issues, theme=cfg.theme)
        print(f"已生成预览 HTML: {prev_path}")

    state = SyncState(cfg.state_file)
    client = AnkiConnectClient(url=cfg.anki_connect_url)

    try:
        actions = sync_cards_to_anki(
            rendered,
            state=state,
            client=client,
            theme=cfg.theme,
            prune=args.prune,
            dry_run=args.dry_run,
        )
        if cfg.trigger_anki_sync and not args.dry_run:
            client.trigger_sync()
    except AnkiConnectError as exc:
        print(str(exc), file=sys.stderr)
        if args.fallback_apkg:
            out_apkg = Path(args.fallback_apkg)
            export_apkg(rendered, out_apkg, theme=cfg.theme)
            print(f"已通过兜底模式导出 .apkg: {out_apkg}")
            return 0
        return 3

    summary: dict[str, int] = {}
    for a in actions:
        summary[a.kind] = summary.get(a.kind, 0) + 1
    prefix = "[DRY-RUN] " if args.dry_run else ""
    sync_note = "（已触发云端同步）" if (cfg.trigger_anki_sync and not args.dry_run) else ""
    print(f"{prefix}AnkiConnect 同步完成 ({len(rendered)} 张){sync_note}: {summary}")
    return 0


def cmd_export_hard(args: argparse.Namespace) -> int:
    cfg = _resolve_config(args)
    client = AnkiConnectClient(url=cfg.anki_connect_url)
    try:
        hard_cards = export_hard_cards(
            client,
            deck=args.deck,
            min_lapses=args.min_lapses,
            include_leech=not args.no_leech,
            query=args.query,
            limit=args.limit,
        )
    except AnkiConnectError as exc:
        print(str(exc), file=sys.stderr)
        return 3

    md_text = format_hard_cards_markdown(hard_cards)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_text, encoding="utf-8")
        print(f"已导出 {len(hard_cards)} 张难卡至: {out_path}")
    else:
        print(md_text)
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    from .web.server import run_web_studio

    cfg_path = Path(args.config) if args.config else None
    cards_dir = Path(args.cards_dir) if args.cards_dir else None
    return run_web_studio(
        host=args.host,
        port=args.port,
        cards_dir=cards_dir,
        config_path=cfg_path,
        open_browser=args.open,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-anki", description="AI Markdown 批量制卡与增量同步工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint", help="校验 Markdown 卡片格式、Cloze 语法与公式平衡")
    p_lint.add_argument("inputs", nargs="+", help="Markdown 文件或目录")
    _add_common_config_args(p_lint)
    p_lint.set_defaults(func=cmd_lint)

    p_build = sub.add_parser("build", help="将 Markdown 编译为 .apkg 离线包（可选生成预览 HTML）")
    p_build.add_argument("inputs", nargs="+", help="Markdown 文件或目录")
    p_build.add_argument("-o", "--output", default="output/cards.apkg", help="输出 .apkg 路径")
    p_build.add_argument("--preview", default="", help="输出本地预览 HTML 路径")
    p_build.add_argument("--theme", choices=["minimal", "nord", "dracula"], default="", help="Prettify 主题")
    p_build.add_argument("--force", action="store_true", help="忽略 Lint ERROR 强行构建")
    _add_common_plot_args(p_build)
    p_build.set_defaults(func=cmd_build)

    p_sync = sub.add_parser("sync", help="通过 AnkiConnect 增量同步到本地 Anki（保留复习进度）")
    p_sync.add_argument("inputs", nargs="+", help="Markdown 文件或目录")
    p_sync.add_argument("--anki-url", default="", help="AnkiConnect 地址")
    p_sync.add_argument("--state-file", default="", help="本地增量状态文件路径")
    p_sync.add_argument("--theme", choices=["minimal", "nord", "dracula"], default="", help="Prettify 主题")
    p_sync.add_argument("--prune", action="store_true", help="删除 Markdown 中已移除的旧卡片")
    p_sync.add_argument("--dry-run", action="store_true", help="仅预演变更，不写入 Anki")
    p_sync.add_argument("--trigger-anki-sync", action="store_true", help="写入后自动触发 Anki 桌面端云端同步")
    p_sync.add_argument("--fallback-apkg", default="", help="当 AnkiConnect 不可用时自动导出 .apkg 兜底")
    p_sync.add_argument("--preview", default="", help="输出本地预览 HTML 路径")
    p_sync.add_argument("--force", action="store_true", help="忽略 Lint ERROR 强行同步")
    _add_common_plot_args(p_sync)
    p_sync.set_defaults(func=cmd_sync)

    p_hard = sub.add_parser("export-hard", help="从本地 Anki 导出高遗忘/水蛭难卡，用于 AI 重构闭环")
    p_hard.add_argument("--config", default="", help="指定 TOML 配置文件路径（默认读取 ./config.toml）")
    p_hard.add_argument("--anki-url", default="", help="AnkiConnect 地址")
    p_hard.add_argument("--deck", default="", help="限定牌组名称（可选）")
    p_hard.add_argument("--min-lapses", type=int, default=3, help="最小遗忘次数阈值（默认 3）")
    p_hard.add_argument("--no-leech", action="store_true", help="不包含 leech 标签卡片")
    p_hard.add_argument("--query", default="", help="自定义 Anki 搜索语法（覆盖默认条件）")
    p_hard.add_argument("--limit", type=int, default=20, help="最多导出卡片数（默认 20）")
    p_hard.add_argument("-o", "--output", default="", help="输出 Markdown 文件路径（省略则打印到终端）")
    p_hard.set_defaults(func=cmd_export_hard)

    p_ui = sub.add_parser("ui", help="启动本地轻量级 Web Studio 控制台")
    p_ui.add_argument("--host", default="0.0.0.0", help="监听地址（默认 0.0.0.0，支持 Tailscale 手机访问）")
    p_ui.add_argument("--port", type=int, default=18766, help="监听端口（默认 18766）")
    p_ui.add_argument("--cards-dir", default="", help="Markdown 卡片目录（默认 ./cards）")
    p_ui.add_argument("--config", default="", help="指定 TOML 配置文件路径")
    p_ui.add_argument("--open", action="store_true", help="启动后自动打开本地浏览器")
    p_ui.set_defaults(func=cmd_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
