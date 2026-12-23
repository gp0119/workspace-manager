from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional, Sequence

from workspace_manager.alfred import (
    build_app_picker_items,
    build_installed_apps_picker_items,
    build_keyword_project_items,
    build_keyword_prompt_items,
    build_manage_apps_items,
    build_profile_project_items,
    build_unified_project_items,
    info_item,
)
from workspace_manager.cache import load_cache, save_cache, spawn_background_refresh
from workspace_manager.config import (
    AppConfig,
    WorkflowConfig,
    extract_app_name,
    is_terminal_app,
    load_workflow_config,
    resolve_app_path,
    resolve_configured_apps,
    resolve_terminal_app,
)
from workspace_manager.finder import get_finder_folder, normalize_to_directory
from workspace_manager.history import load_history
from workspace_manager.opener import open_in_app
from workspace_manager.profiles import launch_profile, load_profiles
from workspace_manager.project_meta import load_project_meta_map
from workspace_manager.scanner import Project, scan_projects
from workspace_manager.store import (
    list_installed_mac_apps,
    remove_dynamic_app,
    suggest_keyword,
    upsert_dynamic_app,
)


def _emit_alfred_items(items: list[dict[str, object]]) -> None:
    json.dump({"items": items}, sys.stdout, ensure_ascii=False)


def get_apps_cached(
    cfg: WorkflowConfig,
    force_refresh: bool = False,
) -> tuple[dict[str, AppConfig], list[AppConfig], AppConfig, bool]:
    """Return (key_map, all_apps, terminal_app, needs_background_refresh)."""
    if not force_refresh:
        cached, is_fresh = load_cache("apps", cfg.signature)
        if (
            isinstance(cached, dict)
            and "all_apps" in cached
            and "key_map" in cached
            and "terminal_app" in cached
        ):
            key_map = {k: AppConfig.from_dict(v) for k, v in cached["key_map"].items()}
            all_apps = [AppConfig.from_dict(v) for v in cached["all_apps"]]
            terminal_app = AppConfig.from_dict(cached["terminal_app"])
            return key_map, all_apps, terminal_app, not is_fresh

    key_map, all_apps = resolve_configured_apps(cfg)
    terminal_app = resolve_terminal_app(cfg, all_apps)
    save_cache(
        "apps",
        {
            "key_map": {k: v.to_dict() for k, v in key_map.items()},
            "all_apps": [a.to_dict() for a in all_apps],
            "terminal_app": terminal_app.to_dict(),
        },
        cfg.signature,
    )
    return key_map, all_apps, terminal_app, False


def get_projects_cached(
    cfg: WorkflowConfig,
    force_refresh: bool = False,
) -> tuple[list[Project], bool]:
    """Return (projects, needs_background_refresh)."""
    if not force_refresh:
        cached, is_fresh = load_cache("projects", cfg.signature)
        if isinstance(cached, list):
            return [Project.from_dict(p) for p in cached], not is_fresh

    projects = scan_projects(
        workspaces=cfg.workspaces,
        exclude=cfg.exclude,
        max_depth=cfg.scan_depth,
        stop_at_git=cfg.stop_at_git,
    )
    save_cache("projects", [p.to_dict() for p in projects], cfg.signature)
    return projects, False


def cmd_list(keyword: Optional[str], query: str) -> int:
    cfg = load_workflow_config()
    kw = (keyword or os.getenv("alfred_workflow_keyword", "")).strip()
    key_map, _, terminal_app, apps_stale = get_apps_cached(cfg)

    matched_profile = next((p for p in load_profiles() if p.key and p.key == kw), None)

    if kw not in key_map and matched_profile is None:
        _emit_alfred_items(
            [
                info_item(
                    "app_not_installed",
                    f"关键词 '{kw}' 未匹配到已安装应用或启动组合",
                    "请检查配置中心（wm）或组合启动（wp）中的关键词设置",
                )
            ]
        )
        return 0

    projects, projects_stale = get_projects_cached(cfg)
    meta_map = load_project_meta_map()
    if kw in key_map:
        items = build_keyword_project_items(projects, key_map[kw], terminal_app, meta_map=meta_map, query=query)
    else:
        assert matched_profile is not None
        items = build_profile_project_items(projects, matched_profile, terminal_app, meta_map=meta_map, query=query)
    _emit_alfred_items(items)

    if apps_stale or projects_stale:
        spawn_background_refresh()
    return 0


def cmd_projects(query: str) -> int:
    cfg = load_workflow_config()
    _, all_apps, terminal_app, apps_stale = get_apps_cached(cfg)
    projects, projects_stale = get_projects_cached(cfg)
    history = load_history()
    meta_map = load_project_meta_map()

    items = build_unified_project_items(projects, all_apps, history, terminal_app, meta_map=meta_map, query=query)
    _emit_alfred_items(items)

    if apps_stale or projects_stale:
        spawn_background_refresh()
    return 0


def cmd_open_finder(mode: str) -> int:
    cfg = load_workflow_config()
    folder_path = get_finder_folder(mode=mode)
    if not folder_path:
        msg = (
            ("未检测到访达文件夹", "请先在访达中选中文件夹/文件，或打开一个访达窗口")
            if mode == "smart"
            else ("未检测到活动的访达窗口", "请先在访达中打开一个文件夹")
        )
        _emit_alfred_items([info_item("no_finder_folder", msg[0], msg[1])])
        return 0

    _, all_apps, _, apps_stale = get_apps_cached(cfg)
    items = build_app_picker_items(all_apps, folder_path, profiles=load_profiles())
    _emit_alfred_items(items)

    if apps_stale:
        spawn_background_refresh()
    return 0


def cmd_choose_app(folder_arg: Optional[str]) -> int:
    cfg = load_workflow_config()
    raw_folder = (
        (folder_arg or "").strip()
        or os.getenv("target_folder", "").strip()
        or os.getenv("folder_path", "").strip()
    )
    folder_path = normalize_to_directory(raw_folder)
    if not folder_path or not os.path.exists(folder_path):
        _emit_alfred_items(
            [
                info_item(
                    "invalid_folder",
                    "文件夹不存在",
                    raw_folder or "未提供目标文件夹路径",
                )
            ]
        )
        return 0

    _, all_apps, _, apps_stale = get_apps_cached(cfg)
    items = build_app_picker_items(all_apps, folder_path, profiles=load_profiles())
    _emit_alfred_items(items)

    if apps_stale:
        spawn_background_refresh()
    return 0


def cmd_open(folder_arg: Optional[str], app_path_arg: Optional[str], app_name_arg: Optional[str]) -> int:
    folder_path = folder_arg or os.getenv("folder_path", "")
    profile_id = os.getenv("profile_id", "").strip()
    if profile_id:
        matched = next((p for p in load_profiles() if p.id == profile_id), None)
        if matched:
            return launch_profile(folder_path, matched.app_paths, active_app=matched.active_app)
        return 1

    app_path = app_path_arg or os.getenv("app_path", "")
    app_name = app_name_arg or os.getenv("app_name", "")
    app_key = os.getenv("app_key", "")
    return open_in_app(
        folder_path=folder_path,
        app_path=app_path,
        app_name=app_name,
        app_key=app_key,
    )


def cmd_manage_apps() -> int:
    cfg = load_workflow_config()
    default_app: Optional[AppConfig] = None
    if cfg.default_app:
        resolved = resolve_app_path(cfg.default_app[1], use_mdfind=False)
        if resolved:
            name = extract_app_name(resolved)
            default_app = AppConfig(
                key=cfg.default_app[0],
                name=name,
                path=resolved,
                is_terminal=is_terminal_app(name, resolved),
                is_default=True,
            )

    dynamic_configs = [
        AppConfig(
            key=rec.key,
            name=rec.name,
            path=rec.path,
            is_terminal=is_terminal_app(rec.name, rec.path),
            is_default=False,
        )
        for rec in cfg.dynamic_apps
    ]
    _emit_alfred_items(build_manage_apps_items(default_app, dynamic_configs))
    return 0


def cmd_pick_installed_app() -> int:
    cfg = load_workflow_config()
    _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
    by_real = {os.path.realpath(a.path): a for a in all_apps if os.path.exists(a.path)}
    installed = list_installed_mac_apps()
    _emit_alfred_items(build_installed_apps_picker_items(installed, by_real))
    return 0


def cmd_prompt_keyword(query: str) -> int:
    cfg = load_workflow_config()
    app_path = os.getenv("pending_app_path", "").strip()
    app_name = os.getenv("pending_app_name", "").strip() or extract_app_name(app_path)
    old_key = os.getenv("pending_old_key", "").strip()

    if not app_path:
        _emit_alfred_items([info_item("missing_app", "未选择应用", "请先从应用列表中选择一个应用")])
        return 0

    key_map, _ = resolve_configured_apps(cfg, use_mdfind=False)
    owners = {k: v.name for k, v in key_map.items()}
    suggested = old_key or suggest_keyword(app_name, set(owners.keys()))
    _emit_alfred_items(
        build_keyword_prompt_items(
            app_name=app_name,
            app_path=app_path,
            typed_query=query,
            suggested_key=suggested,
            existing_key_owners=owners,
        )
    )
    return 0


def cmd_save_app(
    app_path_arg: Optional[str],
    keyword_arg: Optional[str],
    app_name_arg: Optional[str],
    no_sync: bool = False,
) -> int:
    app_path = (app_path_arg or os.getenv("pending_app_path", "")).strip()
    keyword = (keyword_arg if keyword_arg is not None else os.getenv("pending_keyword", "")).strip()
    app_name = (app_name_arg or os.getenv("pending_app_name", "")).strip() or None

    if not app_path:
        print("保存失败：未指定应用路径")
        return 1

    rec, _ = upsert_dynamic_app(
        app_path=app_path,
        keyword=keyword,
        app_name=app_name,
        sync_alfred=not no_sync,
    )
    cfg = load_workflow_config()
    get_apps_cached(cfg, force_refresh=True)

    if rec.key:
        print(f"已保存：{rec.key} → {rec.name}")
    else:
        print(f"已添加：{rec.name}（仅用于 p / op）")
    return 0


def cmd_remove_app(app_path_arg: Optional[str], no_sync: bool = False) -> int:
    app_path = (app_path_arg or os.getenv("pending_app_path", "")).strip()
    if not app_path:
        print("移除失败：未指定应用路径")
        return 1

    removed, _ = remove_dynamic_app(app_path=app_path, sync_alfred=not no_sync)
    cfg = load_workflow_config()
    get_apps_cached(cfg, force_refresh=True)

    if removed:
        print(f"已移除：{removed.name}")
    else:
        print("未找到对应的动态应用")
    return 0


def cmd_refresh() -> int:
    cfg = load_workflow_config()
    _, all_apps, _, _ = get_apps_cached(cfg, force_refresh=True)
    projects, _ = get_projects_cached(cfg, force_refresh=True)
    print(f"已刷新 {len(projects)} 个项目、{len(all_apps)} 个应用")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="workspace-manager")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List projects for the triggered app keyword")
    p_list.add_argument("--keyword", default=None)
    p_list.add_argument("query", nargs="?", default="")

    p_projects = sub.add_parser("projects", help="List all projects (project-first mode)")
    p_projects.add_argument("query", nargs="?", default="")

    p_finder = sub.add_parser("open-finder", help="Choose app to open Finder folder")
    p_finder.add_argument("--mode", choices=["smart", "active", "selection"], default="smart")
    p_finder.add_argument("query", nargs="?", default="")

    p_choose = sub.add_parser("choose-app", help="Choose app to open a given folder")
    p_choose.add_argument("folder", nargs="?", default=None)

    p_open = sub.add_parser("open", help="Open folder in app")
    p_open.add_argument("--folder", default=None)
    p_open.add_argument("--app-path", default=None)
    p_open.add_argument("--app-name", default=None)

    p_manage = sub.add_parser("manage-apps", help="List and manage configured apps")
    p_manage.add_argument("query", nargs="?", default="")

    p_pick = sub.add_parser("pick-app", help="List installed macOS apps to add")
    p_pick.add_argument("query", nargs="?", default="")

    p_prompt = sub.add_parser("prompt-keyword", help="Prompt keyword for selected app")
    p_prompt.add_argument("query", nargs="?", default="")

    p_save = sub.add_parser("save-app", help="Save or update a dynamic app")
    p_save.add_argument("--app-path", default=None)
    p_save.add_argument("--keyword", default=None)
    p_save.add_argument("--app-name", default=None)
    p_save.add_argument("--no-sync", action="store_true")

    p_remove = sub.add_parser("remove-app", help="Remove a dynamic app")
    p_remove.add_argument("--app-path", default=None)
    p_remove.add_argument("--no-sync", action="store_true")

    sub.add_parser("refresh", help="Refresh apps and projects cache")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "list":
        return cmd_list(args.keyword, args.query)
    if args.command == "projects":
        return cmd_projects(args.query)
    if args.command == "open-finder":
        return cmd_open_finder(args.mode)
    if args.command == "choose-app":
        return cmd_choose_app(args.folder)
    if args.command == "open":
        return cmd_open(args.folder, args.app_path, args.app_name)
    if args.command == "manage-apps":
        return cmd_manage_apps()
    if args.command == "pick-app":
        return cmd_pick_installed_app()
    if args.command == "prompt-keyword":
        return cmd_prompt_keyword(args.query)
    if args.command == "save-app":
        return cmd_save_app(args.app_path, args.keyword, args.app_name, args.no_sync)
    if args.command == "remove-app":
        return cmd_remove_app(args.app_path, args.no_sync)
    if args.command == "refresh":
        return cmd_refresh()
    return 1
