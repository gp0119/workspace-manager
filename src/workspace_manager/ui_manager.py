from __future__ import annotations

import json
import os
import sys
from typing import Optional, Sequence

from workspace_manager.ui_apps_view import (
    build_apps_tab_view,
    build_selected_apps_bar,
    editor_updates,
)
from workspace_manager.ui_data import (
    all_taken_keywords,
    auto_combo_name,
    build_configured_entry_rows,
    build_installed_rows,
    build_project_meta_rows,
    build_workspace_rows,
    collect_project_folders,
    filter_projects_by_group,
    find_keyword_conflict,
    format_preview_line,
    get_projects_cached,
    installed_data,
    parse_paths,
    pinyin_hint_text,
    project_scopes,
    projects_data,
    real_path,
)
from workspace_manager.ui_projects_view import (
    ANCHOR_OFFSET as _ANCHOR_OFFSET,
    PRESET_TRIGGER_WIDTH as _PRESET_TRIGGER_WIDTH,
    QUICK_FILTERS,
    SCOPE_TRIGGER_WIDTH as _SCOPE_TRIGGER_WIDTH,
    apply_menu_min_width as _apply_menu_min_width,
    build_projects_tab_view,
    group_presets as _group_presets,
    handle_menu,
    project_filters as _project_filters,
)
from workspace_manager.ui_theme import tab_style_updates


def _first_entry_state(
    entry_rows: list[dict[str, object]],
    load_profiles_fn,
    resolve_active_app_fn,
) -> tuple[list[str], str, str, str, str, str, str, str]:
    """Return initial selection tuple for the first entry in the configured list."""
    if not entry_rows:
        return [], "", "new", "", "0", "", "", "single"

    first = entry_rows[0]
    kind = str(first["entry_kind"])
    entry_id = str(first["entry_id"])
    is_default = str(first["is_default"])
    key = str(first["entry_key"])
    if kind == "app":
        return [entry_id], entry_id, kind, entry_id, is_default, key, "", "single"

    prof = next((p for p in load_profiles_fn() if p.id == entry_id), None)
    if prof:
        paths = list(prof.app_paths)
        active = resolve_active_app_fn(paths, prof.active_app)
        return paths, active, kind, entry_id, is_default, key, prof.name, "multi"

    return [], "", kind, entry_id, is_default, key, "", "single"


def handle_action(argv: Sequence[str]) -> dict[str, object]:
    cmd = argv[0] if argv else "init"
    if cmd == "menu":
        key = (argv[1] if len(argv) > 1 else "").strip()
        selected = (argv[2] if len(argv) > 2 else "").strip()
        return handle_menu(key, selected)

    from workspace_manager.config import (
        extract_app_name,
        load_workflow_config,
        parse_list_setting,
        resolve_app_path,
        resolve_configured_apps,
    )
    from workspace_manager.profiles import (
        delete_profile,
        load_profiles,
        resolve_active_app,
        upsert_profile,
    )
    from workspace_manager.project_meta import (
        ProjectMeta,
        delete_project_meta,
        get_project_meta,
        list_all_groups,
        load_project_meta_map,
        upsert_project_meta,
    )
    from workspace_manager.scanner import contract_home
    from workspace_manager.store import (
        remove_dynamic_app,
        suggest_keyword,
        sync_alfred_config_var,
        update_workspaces_setting,
        upsert_dynamic_app,
    )

    raw_ws = os.getenv("ui_workspaces") or os.getenv("workspace", "")

    if cmd in ("init", "switch-tab"):
        tab = (argv[1] if len(argv) > 1 else "apps").strip() or "apps"
        if tab == "projects":
            cfg = load_workflow_config()
            projects, _ = get_projects_cached(cfg)
            meta_map = load_project_meta_map()
            groups = list_all_groups(meta_map)
            folders = collect_project_folders(projects, cfg.workspaces)
            group_filter = "__all__"
            pairs = filter_projects_by_group(projects, meta_map, group_filter)
            first_proj, first_meta = pairs[0] if pairs else (None, ProjectMeta())
            return {
                "variables": {
                    "active_tab": "projects",
                    "editing_project_path": first_proj.path if first_proj else "",
                    "editing_project_name": first_proj.name if first_proj else "",
                    "editing_project_pinned": "1" if first_meta.pinned else "0",
                    "project_group_filter": group_filter,
                },
                "update": {
                    "ids": {
                        **tab_style_updates("projects"),
                        "statusLabel": {
                            "text": f"{len(pairs)} 个项目 · {len(folders)} 个文件夹 · {len(groups)} 个分组"
                        },
                    }
                },
                "replace": {
                    "ids": {
                        "mainContent": build_projects_tab_view(
                            pairs=pairs,
                            groups=groups,
                            folders=folders,
                            group_filter=group_filter,
                            selected_project=first_proj,
                            selected_meta=first_meta,
                        )
                    }
                },
            }

        # Unified Tab 1: apps + multi-app combos + workspaces
        select_mode = "multi" if tab == "profiles" else "single"
        entry_rows, app_count, prof_count = build_configured_entry_rows()
        ws_rows, ws_str = build_workspace_rows(raw_ws)

        selected_paths: list[str] = []
        active_app = ""
        editing_kind = "app"
        editing_entry_id = ""
        editing_is_default = "0"
        initial_key = ""
        initial_name = ""

        if entry_rows and select_mode == "single":
            (
                selected_paths,
                active_app,
                editing_kind,
                editing_entry_id,
                editing_is_default,
                initial_key,
                initial_name,
                select_mode,
            ) = _first_entry_state(entry_rows, load_profiles, resolve_active_app)

        inst_rows = build_installed_rows()
        return {
            "variables": {
                "active_tab": "apps",
                "select_mode": select_mode,
                "editing_kind": editing_kind,
                "editing_entry_id": editing_entry_id,
                "editing_is_default": editing_is_default,
                "selected_apps_json": json.dumps(selected_paths, ensure_ascii=False),
                "active_app_path": active_app,
                "ui_workspaces": ws_str,
            },
            "update": {
                "ids": {
                    **tab_style_updates("apps"),
                    "statusLabel": {
                        "text": f"{app_count} 个应用 · {prof_count} 个组合 · {len(ws_rows)} 个工作区"
                    },
                }
            },
            "replace": {
                "ids": {
                    "mainContent": build_apps_tab_view(
                        entry_rows=entry_rows,
                        inst_rows=inst_rows,
                        ws_rows=ws_rows,
                        selected_paths=selected_paths,
                        select_mode=select_mode,
                        initial_key=initial_key,
                        initial_name=initial_name,
                        active_app=active_app,
                    )
                }
            },
        }

    if cmd == "select-entry":
        entry_kind = (argv[1] if len(argv) > 1 else "").strip()
        entry_id = (argv[2] if len(argv) > 2 else "").strip()
        if not entry_kind or not entry_id:
            return {}

        if entry_kind == "profile":
            prof = next((p for p in load_profiles() if p.id == entry_id), None)
            if not prof:
                return {}
            selected_paths = list(prof.app_paths)
            active_app = resolve_active_app(selected_paths, prof.active_app)
            return {
                "variables": {
                    "select_mode": "multi",
                    "editing_kind": "profile",
                    "editing_entry_id": prof.id,
                    "editing_is_default": "0",
                    "selected_apps_json": json.dumps(selected_paths, ensure_ascii=False),
                    "active_app_path": active_app,
                },
                "update": {
                    "ids": editor_updates(
                        selected_paths=selected_paths,
                        select_mode="multi",
                        keyword=prof.key,
                        entry_name=prof.name,
                        status=f"组合「{prof.name}」· ★ {extract_app_name(active_app)} 将前台激活（点其他标签可切换）",
                    )
                },
                "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(selected_paths, active_app)}},
            }

        cfg = load_workflow_config()
        _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
        target_real = real_path(entry_id)
        app = next((a for a in all_apps if real_path(a.path) == target_real), None)
        app_path = app.path if app else entry_id
        app_name = app.name if app else extract_app_name(app_path)
        app_key = app.key if app else ""
        is_default = bool(app and app.is_default)
        selected_paths = [app_path]
        hint = (
            f"默认应用「{app_name}」· 修改关键词将同步更新默认关键词 key1"
            if is_default
            else f"已选中「{app_name}」· 改关键词按 ⌘S 保存，或切到「多选」叠加其他应用"
        )
        return {
            "variables": {
                "select_mode": "single",
                "editing_kind": "app",
                "editing_entry_id": app_path,
                "editing_is_default": "1" if is_default else "0",
                "selected_apps_json": json.dumps(selected_paths, ensure_ascii=False),
                "active_app_path": app_path,
            },
            "update": {
                "ids": editor_updates(
                    selected_paths=selected_paths,
                    select_mode="single",
                    keyword=app_key,
                    entry_name="",
                    status=hint,
                )
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(selected_paths, app_path)}},
        }

    if cmd == "new-entry":
        current_mode = (argv[1] if len(argv) > 1 else "single").strip()
        mode = "multi" if current_mode == "multi" else "single"
        return {
            "variables": {
                "select_mode": mode,
                "editing_kind": "new",
                "editing_entry_id": "",
                "editing_is_default": "0",
                "selected_apps_json": "[]",
                "active_app_path": "",
            },
            "update": {
                "ids": {
                    **editor_updates(
                        selected_paths=[],
                        select_mode=mode,
                        keyword="",
                        entry_name="",
                        status="新建启动入口：在上方单选 1 个应用，或切到「多选」勾选多个应用后按 ⌘S 保存",
                    ),
                    "appSearchField": {"focus": True},
                }
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar([])}},
        }

    if cmd == "set-select-mode":
        mode = "multi" if (argv[1] if len(argv) > 1 else "").strip() == "multi" else "single"
        selected_paths = parse_paths(argv[2] if len(argv) > 2 else "[]")
        editing_kind = (argv[3] if len(argv) > 3 else "app").strip()
        editing_entry_id = (argv[4] if len(argv) > 4 else "").strip()
        current_active = os.getenv("active_app_path", "").strip()

        if mode == "single" and len(selected_paths) > 1:
            selected_paths = selected_paths[:1]
        active_app = resolve_active_app(selected_paths, current_active)

        status = (
            "多选模式：点击应用添加，点标签名称设 ★ 最后激活，点 × 移除"
            if mode == "multi"
            else "单选模式：点击应用直接切换，保存为单应用快捷入口"
        )
        return {
            "variables": {
                "select_mode": mode,
                "editing_kind": editing_kind,
                "editing_entry_id": editing_entry_id,
                "selected_apps_json": json.dumps(selected_paths, ensure_ascii=False),
                "active_app_path": active_app,
            },
            "update": {
                "ids": editor_updates(
                    selected_paths=selected_paths,
                    select_mode=mode,
                    status=status,
                )
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(selected_paths, active_app)}},
        }

    if cmd == "clear-selected-apps":
        mode = "multi" if (argv[1] if len(argv) > 1 else "").strip() == "multi" else "single"
        return {
            "variables": {
                "select_mode": mode,
                "editing_kind": "new",
                "editing_entry_id": "",
                "editing_is_default": "0",
                "selected_apps_json": "[]",
                "active_app_path": "",
            },
            "update": {
                "ids": editor_updates(
                    selected_paths=[],
                    select_mode=mode,
                    keyword="",
                    entry_name="",
                    status="已清空选中应用 · 请在上方重新选择",
                )
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar([])}},
        }

    if cmd == "remove-selected-app":
        app_path = (argv[1] if len(argv) > 1 else "").strip()
        select_mode = "multi" if (argv[2] if len(argv) > 2 else "single").strip() == "multi" else "single"
        current_paths = parse_paths(argv[3] if len(argv) > 3 else "[]")
        editing_kind = (argv[4] if len(argv) > 4 else "new").strip()
        editing_entry_id = (argv[5] if len(argv) > 5 else "").strip()
        current_active = os.getenv("active_app_path", "").strip()
        target_real = real_path(app_path)
        new_paths = [p for p in current_paths if real_path(p) != target_real]
        active_app = resolve_active_app(new_paths, current_active)
        removed_name = extract_app_name(app_path)
        return {
            "variables": {
                "select_mode": select_mode,
                "editing_kind": editing_kind,
                "editing_entry_id": editing_entry_id,
                "editing_is_default": "0",
                "selected_apps_json": json.dumps(new_paths, ensure_ascii=False),
                "active_app_path": active_app,
            },
            "update": {
                "ids": editor_updates(
                    selected_paths=new_paths,
                    select_mode=select_mode,
                    status=f"已移除「{removed_name}」· 当前已选 {len(new_paths)} 个应用",
                )
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(new_paths, active_app)}},
        }

    if cmd in ("pick-installed", "ensure-installed", "pick-dialog"):
        if cmd == "pick-dialog":
            app_path = (argv[1] if len(argv) > 1 else "").strip()
            app_name = extract_app_name(app_path)
            select_mode = "multi" if (argv[2] if len(argv) > 2 else "single").strip() == "multi" else "single"
            current_paths = parse_paths(argv[3] if len(argv) > 3 else "[]")
            editing_kind = (argv[4] if len(argv) > 4 else "new").strip()
            editing_entry_id = (argv[5] if len(argv) > 5 else "").strip()
        else:
            app_path = (argv[1] if len(argv) > 1 else "").strip()
            app_name = (argv[2] if len(argv) > 2 else "").strip() or extract_app_name(app_path)
            select_mode = "multi" if (argv[3] if len(argv) > 3 else "single").strip() == "multi" else "single"
            current_paths = parse_paths(argv[4] if len(argv) > 4 else "[]")
            editing_kind = (argv[5] if len(argv) > 5 else "new").strip()
            editing_entry_id = (argv[6] if len(argv) > 6 else "").strip()

        if not app_path:
            return {}

        current_active = os.getenv("active_app_path", "").strip()
        target_real = real_path(app_path)
        cfg = load_workflow_config()
        _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
        existing_app = next((a for a in all_apps if real_path(a.path) == target_real), None)

        if select_mode == "multi":
            existing_reals = [real_path(p) for p in current_paths]
            if target_real in existing_reals:
                if cmd == "ensure-installed":
                    return {}
                new_paths = [p for p in current_paths if real_path(p) != target_real]
                action_word = f"已取消勾选「{app_name}」"
            else:
                new_paths = list(current_paths) + [app_path]
                action_word = f"已加入「{app_name}」"

            # Keep editing_entry_id only if already editing a profile; adding a 2nd app to a single app starts a new combo.
            if editing_kind != "profile":
                editing_kind = "new"
                editing_entry_id = ""

            active_app = resolve_active_app(new_paths, current_active)

            keyword_update: Optional[str] = None
            if len(new_paths) == 1 and editing_kind != "profile":
                only_real = real_path(new_paths[0])
                only_existing = next((a for a in all_apps if real_path(a.path) == only_real), None)
                keyword_update = (
                    only_existing.key
                    if only_existing
                    else suggest_keyword(extract_app_name(new_paths[0]), all_taken_keywords())
                )

            active_hint = f" · ★ 激活 {extract_app_name(active_app)}（点标签可切换）" if len(new_paths) >= 2 else ""
            return {
                "variables": {
                    "select_mode": "multi",
                    "editing_kind": editing_kind,
                    "editing_entry_id": editing_entry_id,
                    "editing_is_default": "0",
                    "selected_apps_json": json.dumps(new_paths, ensure_ascii=False),
                    "active_app_path": active_app,
                },
                "update": {
                    "ids": editor_updates(
                        selected_paths=new_paths,
                        select_mode="multi",
                        keyword=keyword_update,
                        status=f"{action_word} · 已选 {len(new_paths)} 个{active_hint}",
                    )
                },
                "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(new_paths, active_app)}},
            }

        # Single-select mode
        new_paths = [app_path]
        suggested = existing_app.key if existing_app else suggest_keyword(app_name, all_taken_keywords())
        is_default = bool(existing_app and existing_app.is_default)
        return {
            "variables": {
                "select_mode": "single",
                "editing_kind": "app",
                "editing_entry_id": existing_app.path if existing_app else app_path,
                "editing_is_default": "1" if is_default else "0",
                "selected_apps_json": json.dumps(new_paths, ensure_ascii=False),
                "active_app_path": app_path,
            },
            "update": {
                "ids": editor_updates(
                    selected_paths=new_paths,
                    select_mode="single",
                    keyword=suggested,
                    entry_name="",
                    status=f"已选择「{app_name}」· 建议关键词 '{suggested}' · 按 ⌘S 保存",
                )
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(new_paths, app_path)}},
        }

    if cmd == "save-entry":
        selected_paths = parse_paths(argv[1] if len(argv) > 1 else "[]")
        keyword = (argv[2] if len(argv) > 2 else "").strip()
        entry_name = (argv[3] if len(argv) > 3 else "").strip()
        editing_kind = (argv[4] if len(argv) > 4 else "app").strip()
        editing_entry_id = (argv[5] if len(argv) > 5 else "").strip()
        editing_is_default = (argv[6] if len(argv) > 6 else "0").strip() == "1"
        active_app_arg = (argv[7] if len(argv) > 7 else os.getenv("active_app_path", "")).strip()

        if not selected_paths:
            return {"update": {"ids": {"statusLabel": {"text": "⚠️ 请先在上方选择至少 1 个应用再保存"}}}}

        # Case A: 2+ apps -> save as multi-app Workspace Profile
        if len(selected_paths) >= 2:
            profile_id = editing_entry_id if editing_kind == "profile" else None
            conflict = find_keyword_conflict(keyword, ignore_profile_id=profile_id or "")
            if conflict:
                return {
                    "update": {
                        "ids": {
                            "statusLabel": {
                                "text": f"⚠️ 关键词 '{keyword}' 已被{conflict}占用，请换一个关键词"
                            }
                        }
                    }
                }
            final_name = entry_name or auto_combo_name(selected_paths)
            resolved_paths = [resolve_app_path(p, use_mdfind=False) or p for p in selected_paths]
            resolved_active = resolve_app_path(active_app_arg, use_mdfind=False) or active_app_arg
            prof, _ = upsert_profile(
                name=final_name,
                app_paths=resolved_paths,
                profile_id=profile_id,
                keyword=keyword,
                active_app=resolved_active,
            )
            entry_rows, _, _ = build_configured_entry_rows()
            key_hint = f" · 快捷词 '{prof.key}'" if prof.key else ""
            active_name = extract_app_name(prof.active_app) if prof.active_app else ""
            active_hint = f" · ★ 激活 {active_name}" if active_name else ""
            return {
                "variables": {
                    "select_mode": "multi",
                    "editing_kind": "profile",
                    "editing_entry_id": prof.id,
                    "editing_is_default": "0",
                    "selected_apps_json": json.dumps(prof.app_paths, ensure_ascii=False),
                    "active_app_path": prof.active_app,
                },
                "update": {
                    "ids": {
                        "configuredEntries": {"data": {"type": "basic", "src": entry_rows}},
                        "configuredCountBadge": {"text": str(len(entry_rows))},
                        **editor_updates(
                            selected_paths=prof.app_paths,
                            select_mode="multi",
                            keyword=prof.key,
                            entry_name=prof.name,
                            status=f"✅ 已保存组合「{prof.name}」（{len(prof.app_paths)} 个）{key_hint}{active_hint}",
                        ),
                    }
                },
                "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(prof.app_paths, prof.active_app)}},
            }

        # Case B: 1 app -> save as single-app entry
        app_path = selected_paths[0]
        resolved = resolve_app_path(app_path, use_mdfind=False) or app_path
        app_name = extract_app_name(resolved)
        cfg = load_workflow_config()
        _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
        default_app = next((a for a in all_apps if a.is_default), None)
        is_default = editing_is_default or (
            default_app is not None and real_path(default_app.path) == real_path(resolved)
        )

        conflict = find_keyword_conflict(
            keyword,
            ignore_app_path=resolved,
            ignore_profile_id=editing_entry_id if editing_kind == "profile" else "",
        )
        if conflict:
            return {
                "update": {
                    "ids": {
                        "statusLabel": {
                            "text": f"⚠️ 关键词 '{keyword}' 已被{conflict}占用，请换一个关键词"
                        }
                    }
                }
            }

        # If user edited a combo down to 1 app, remove old combo so there's no stale duplicate.
        if editing_kind == "profile" and editing_entry_id:
            delete_profile(editing_entry_id, sync_alfred=False)

        if is_default:
            if not keyword:
                return {"update": {"ids": {"statusLabel": {"text": "⚠️ 默认应用的快捷关键词不能为空"}}}}
            sync_alfred_config_var("key1", keyword)
            os.environ["key1"] = keyword
            status = f"✅ 已更新默认应用关键词：{keyword} → {app_name}"
        else:
            upsert_dynamic_app(app_path=resolved, keyword=keyword, app_name=app_name)
            status = f"✅ 已保存：{keyword} → {app_name}" if keyword else f"✅ 已添加：{app_name}（可在 p / op 中选择）"

        entry_rows, _, _ = build_configured_entry_rows()
        return {
            "variables": {
                "select_mode": "single",
                "editing_kind": "app",
                "editing_entry_id": resolved,
                "editing_is_default": "1" if is_default else "0",
                "selected_apps_json": json.dumps([resolved], ensure_ascii=False),
                "active_app_path": resolved,
            },
            "update": {
                "ids": {
                    "configuredEntries": {"data": {"type": "basic", "src": entry_rows}},
                    "configuredCountBadge": {"text": str(len(entry_rows))},
                    **editor_updates(
                        selected_paths=[resolved],
                        select_mode="single",
                        keyword=keyword,
                        entry_name="",
                        status=status,
                    ),
                }
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar([resolved])}},
        }

    if cmd == "remove-entry":
        entry_kind = (argv[1] if len(argv) > 1 else "").strip()
        entry_id = (argv[2] if len(argv) > 2 else "").strip()
        if not entry_kind or not entry_id:
            return {"update": {"ids": {"statusLabel": {"text": "请先在左侧选中要移除的启动入口"}}}}

        if entry_kind == "profile":
            removed, _ = delete_profile(entry_id)
            if not removed:
                return {"update": {"ids": {"statusLabel": {"text": "未找到要移除的组合"}}}}
            status = f"🗑 已移除组合：{removed.name}"
        else:
            cfg = load_workflow_config()
            _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
            default_app = next((a for a in all_apps if a.is_default), None)
            if default_app and real_path(default_app.path) == real_path(entry_id):
                return {
                    "update": {
                        "ids": {
                            "statusLabel": {
                                "text": "⚠️ 默认应用（应用 1）不能移除，如需更换请到 Workflow 设置修改"
                            }
                        }
                    }
                }
            removed_app, _ = remove_dynamic_app(entry_id)
            if not removed_app:
                return {"update": {"ids": {"statusLabel": {"text": "该应用不在动态列表中，无法移除"}}}}
            status = f"🗑 已移除应用：{removed_app.name}"

        entry_rows, _, _ = build_configured_entry_rows()
        (
            selected_paths,
            next_active,
            next_kind,
            next_id,
            next_default,
            next_key,
            next_name,
            next_mode,
        ) = _first_entry_state(entry_rows, load_profiles, resolve_active_app)

        return {
            "variables": {
                "select_mode": next_mode,
                "editing_kind": next_kind,
                "editing_entry_id": next_id,
                "editing_is_default": next_default,
                "selected_apps_json": json.dumps(selected_paths, ensure_ascii=False),
                "active_app_path": next_active,
            },
            "update": {
                "ids": {
                    "configuredEntries": {"data": {"type": "basic", "src": entry_rows}},
                    "configuredCountBadge": {"text": str(len(entry_rows))},
                    **editor_updates(
                        selected_paths=selected_paths,
                        select_mode=next_mode,
                        keyword=next_key,
                        entry_name=next_name,
                        status=status,
                    ),
                }
            },
            "replace": {"ids": {"selectedAppsBar": build_selected_apps_bar(selected_paths, next_active)}},
        }

    if cmd == "set-terminal":
        selected_paths = parse_paths(argv[1] if len(argv) > 1 else "[]")
        if len(selected_paths) != 1:
            return {
                "update": {
                    "ids": {
                        "statusLabel": {
                            "text": "⚠️ 请先单选 1 个终端应用（如 Warp / iTerm），再点「设为终端」"
                        }
                    }
                }
            }
        app_path = selected_paths[0]
        app_name = extract_app_name(app_path)
        sync_alfred_config_var("terminal_app", app_path)
        os.environ["terminal_app"] = app_path
        entry_rows, _, _ = build_configured_entry_rows()
        return {
            "update": {
                "ids": {
                    "configuredEntries": {"data": {"type": "basic", "src": entry_rows}},
                    "statusLabel": {"text": f"✅ 已将 {app_name} 设为默认终端（在项目中按 ⌥+回车 使用）"},
                }
            }
        }

    if cmd == "add-workspace":
        folder = (argv[1] if len(argv) > 1 else "").strip()
        current_ws = (argv[2] if len(argv) > 2 else raw_ws).strip()
        if not folder:
            return {}
        existing = [os.path.expanduser(p) for p in parse_list_setting(current_ws)]
        folder_exp = os.path.expanduser(folder)
        updated_paths = update_workspaces_setting(existing, add_path=folder_exp)
        new_ws = ",".join(contract_home(p) for p in updated_paths)
        os.environ["workspace"] = new_ws
        ws_rows, ws_str = build_workspace_rows(new_ws)
        return {
            "variables": {"ui_workspaces": ws_str},
            "update": {
                "ids": {
                    "workspacesList": {"data": {"type": "basic", "src": ws_rows}},
                    "wsCountBadge": {"text": str(len(ws_rows))},
                    "statusLabel": {"text": f"✅ 已添加工作区目录：{contract_home(folder_exp)}"},
                }
            },
        }

    if cmd == "remove-workspace":
        folder = (argv[1] if len(argv) > 1 else "").strip()
        current_ws = (argv[2] if len(argv) > 2 else raw_ws).strip()
        if not folder:
            return {"update": {"ids": {"statusLabel": {"text": "请先在工作区列表中选中要移除的目录"}}}}
        existing = [os.path.expanduser(p) for p in parse_list_setting(current_ws)]
        updated_paths = update_workspaces_setting(existing, remove_path=folder)
        new_ws = ",".join(contract_home(p) for p in updated_paths)
        os.environ["workspace"] = new_ws
        ws_rows, ws_str = build_workspace_rows(new_ws)
        return {
            "variables": {"ui_workspaces": ws_str},
            "update": {
                "ids": {
                    "workspacesList": {"data": {"type": "basic", "src": ws_rows}},
                    "wsCountBadge": {"text": str(len(ws_rows))},
                    "statusLabel": {"text": f"🗑 已移除工作区目录：{contract_home(folder)}"},
                }
            },
        }

    if cmd == "refresh":
        tab = (argv[1] if len(argv) > 1 else os.getenv("active_tab", "apps")).strip() or "apps"
        cfg = load_workflow_config()
        projects, _ = get_projects_cached(cfg, force_refresh=True)
        if tab == "projects":
            meta_map = load_project_meta_map()
            groups = list_all_groups(meta_map)
            folders = collect_project_folders(projects, cfg.workspaces)
            scopes = project_scopes(groups, folders)
            group_filter = os.getenv("project_group_filter", "__all__").strip() or "__all__"
            if group_filter not in QUICK_FILTERS and group_filter not in scopes:
                group_filter = "__all__"
            pairs = filter_projects_by_group(projects, meta_map, group_filter)
            return {
                "variables": {"project_group_filter": group_filter},
                "replace": {"ids": {**_project_filters(scopes, group_filter), **_group_presets(groups)}},
                "update": {
                    "ids": {
                        "projectsList": {"data": projects_data(build_project_meta_rows(pairs))},
                        "projectsCountBadge": {"text": str(len(pairs))},
                        "statusLabel": {
                            "text": f"🔄 已刷新：{len(projects)} 个项目 · {len(folders)} 个文件夹 · {len(groups)} 个分组"
                        },
                    }
                },
            }

        entry_rows, _, _ = build_configured_entry_rows()
        inst_rows = build_installed_rows(force=True)
        ws_rows, ws_str = build_workspace_rows(raw_ws)
        return {
            "variables": {"ui_workspaces": ws_str},
            "update": {
                "ids": {
                    "configuredEntries": {"data": {"type": "basic", "src": entry_rows}},
                    "configuredCountBadge": {"text": str(len(entry_rows))},
                    "installedApps": {"data": installed_data(inst_rows)},
                    "workspacesList": {"data": {"type": "basic", "src": ws_rows}},
                    "wsCountBadge": {"text": str(len(ws_rows))},
                    "statusLabel": {"text": f"🔄 已刷新：发现 {len(projects)} 个项目、{len(inst_rows)} 个支持打开文件夹的应用"},
                }
            },
        }

    # --- Tab 2: Project Grouping, Aliases & Pinning ---
    if cmd == "select-project-meta":
        proj_path = (argv[1] if len(argv) > 1 else "").strip()
        proj_name = (argv[2] if len(argv) > 2 else "").strip() or os.path.basename(proj_path)
        if not proj_path:
            return {}
        meta_map = load_project_meta_map()
        meta = get_project_meta(proj_path, meta_map)
        return {
            "variables": {
                "editing_project_path": proj_path,
                "editing_project_name": proj_name,
                "editing_project_pinned": "1" if meta.pinned else "0",
            },
            "update": {
                "ids": {
                    "pmDetailIcon": {"image": {"type": "fileicon", "src": proj_path, "size": {"width": 32, "height": 32}}},
                    "pmDetailName": {"text": proj_name},
                    "pmDetailPath": {"text": contract_home(proj_path)},
                    "pmPreviewLabel": {"text": format_preview_line(proj_name, meta)},
                    "projAliasField": {"text": meta.alias},
                    "projGroupField": {"text": meta.group},
                    "projTagsField": {"text": meta.tags},
                    "pinyinPreviewLabel": {"text": pinyin_hint_text(meta.pinyin)},
                    "projPinnedChk": {"checked": meta.pinned},
                    "statusLabel": {"text": f"正在编辑：{proj_name} · 修改后按 ⌘S 保存"},
                }
            },
        }

    if cmd == "filter-project-group":
        if len(argv) > 1 and not argv[1]:
            return {}
        cfg = load_workflow_config()
        projects, _ = get_projects_cached(cfg)
        meta_map = load_project_meta_map()
        groups = list_all_groups(meta_map)
        scopes = project_scopes(groups, collect_project_folders(projects, cfg.workspaces))
        group_filter = (argv[1] if len(argv) > 1 else "__all__").strip() or "__all__"
        pairs = filter_projects_by_group(projects, meta_map, group_filter)
        first_proj, first_meta = pairs[0] if pairs else (None, ProjectMeta())
        ids: dict[str, object] = {
            "projectsList": {"data": projects_data(build_project_meta_rows(pairs))},
            "projectsCountBadge": {"text": str(len(pairs))},
            "statusLabel": {"text": f"筛选结果：{len(pairs)} 个项目"},
        }
        if first_proj is not None:
            ids.update(
                {
                    "pmDetailIcon": {"image": {"type": "fileicon", "src": first_proj.path, "size": {"width": 32, "height": 32}}},
                    "pmDetailName": {"text": first_proj.name},
                    "pmDetailPath": {"text": first_proj.display_path},
                    "pmPreviewLabel": {"text": format_preview_line(first_proj.name, first_meta)},
                    "projAliasField": {"text": first_meta.alias},
                    "projGroupField": {"text": first_meta.group},
                    "projTagsField": {"text": first_meta.tags},
                    "pinyinPreviewLabel": {"text": pinyin_hint_text(first_meta.pinyin)},
                    "projPinnedChk": {"checked": first_meta.pinned},
                }
            )
        return {
            "variables": {
                "project_group_filter": group_filter,
                "editing_project_path": first_proj.path if first_proj else "",
                "editing_project_name": first_proj.name if first_proj else "",
                "editing_project_pinned": "1" if first_meta.pinned else "0",
            },
            "replace": {"ids": _project_filters(scopes, group_filter)},
            "update": {"ids": ids},
        }

    if cmd == "toggle-project-pinned":
        checked_raw = (argv[1] if len(argv) > 1 else "").strip().lower()
        is_pinned = checked_raw in ("1", "true", "yes")
        return {
            "variables": {"editing_project_pinned": "1" if is_pinned else "0"},
            "update": {
                "ids": {
                    "statusLabel": {
                        "text": f"{'★ 已勾选置顶' if is_pinned else '已取消置顶'} · 按 ⌘S 保存生效"
                    }
                }
            },
        }

    if cmd == "save-project-meta":
        proj_path = (argv[1] if len(argv) > 1 else "").strip()
        alias = (argv[2] if len(argv) > 2 else "").strip()
        group = (argv[3] if len(argv) > 3 else "").strip()
        tags = (argv[4] if len(argv) > 4 else "").strip()
        pinned_raw = (argv[5] if len(argv) > 5 else "0").strip().lower()
        group_filter = (argv[6] if len(argv) > 6 else "__all__").strip() or "__all__"
        if not proj_path:
            return {"update": {"ids": {"statusLabel": {"text": "请先在左侧选择一个项目"}}}}

        pinned = pinned_raw in ("1", "true", "yes")
        meta, meta_map = upsert_project_meta(
            project_path=proj_path,
            alias=alias,
            group=group,
            tags=tags,
            pinned=pinned,
        )
        cfg = load_workflow_config()
        projects, _ = get_projects_cached(cfg)
        groups = list_all_groups(meta_map)
        folders = collect_project_folders(projects, cfg.workspaces)
        scopes = project_scopes(groups, folders)
        if group_filter not in QUICK_FILTERS and group_filter not in scopes:
            group_filter = "__all__"
        pairs = filter_projects_by_group(projects, meta_map, group_filter)
        proj_name = os.path.basename(proj_path.rstrip("/")) or proj_path
        return {
            "variables": {
                "editing_project_pinned": "1" if meta.pinned else "0",
                "project_group_filter": group_filter,
            },
            "replace": {"ids": {**_project_filters(scopes, group_filter), **_group_presets(groups)}},
            "update": {
                "ids": {
                    "projectsList": {"data": projects_data(build_project_meta_rows(pairs))},
                    "projectsCountBadge": {"text": str(len(pairs))},
                    "pmPreviewLabel": {"text": format_preview_line(proj_name, meta)},
                    "pinyinPreviewLabel": {"text": pinyin_hint_text(meta.pinyin)},
                    "statusLabel": {"text": f"✅ 已保存项目「{proj_name}」的别名与分组设置"},
                }
            },
        }

    if cmd == "clear-project-meta":
        proj_path = (argv[1] if len(argv) > 1 else "").strip()
        group_filter = (argv[2] if len(argv) > 2 else "__all__").strip() or "__all__"
        if not proj_path:
            return {}
        meta_map = delete_project_meta(proj_path)
        cfg = load_workflow_config()
        projects, _ = get_projects_cached(cfg)
        groups = list_all_groups(meta_map)
        folders = collect_project_folders(projects, cfg.workspaces)
        scopes = project_scopes(groups, folders)
        if group_filter not in QUICK_FILTERS and group_filter not in scopes:
            group_filter = "__all__"
        pairs = filter_projects_by_group(projects, meta_map, group_filter)
        proj_name = os.path.basename(proj_path.rstrip("/")) or proj_path
        empty_meta = ProjectMeta()
        return {
            "variables": {
                "editing_project_pinned": "0",
                "project_group_filter": group_filter,
            },
            "replace": {"ids": {**_project_filters(scopes, group_filter), **_group_presets(groups)}},
            "update": {
                "ids": {
                    "projectsList": {"data": projects_data(build_project_meta_rows(pairs))},
                    "projectsCountBadge": {"text": str(len(pairs))},
                    "pmPreviewLabel": {"text": format_preview_line(proj_name, empty_meta)},
                    "projAliasField": {"text": ""},
                    "projGroupField": {"text": ""},
                    "projTagsField": {"text": ""},
                    "pinyinPreviewLabel": {"text": "已清除该项目的别名、分组与置顶设置"},
                    "projPinnedChk": {"checked": False},
                    "statusLabel": {"text": f"🗑 已清除「{proj_name}」的别名与分组"},
                }
            },
        }

    return {}


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    result = handle_action(args)
    if result:
        json.dump(result, sys.stdout, ensure_ascii=False)
    return 0


__all__ = [
    "_ANCHOR_OFFSET",
    "_PRESET_TRIGGER_WIDTH",
    "_SCOPE_TRIGGER_WIDTH",
    "_apply_menu_min_width",
    "_group_presets",
    "_project_filters",
    "handle_action",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
