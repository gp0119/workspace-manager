from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Optional, Sequence

if TYPE_CHECKING:
    from workspace_manager.config import WorkflowConfig
    from workspace_manager.project_meta import ProjectMeta
    from workspace_manager.scanner import Project


def get_projects_cached(
    cfg: WorkflowConfig,
    force_refresh: bool = False,
) -> tuple[list[Project], bool]:
    from workspace_manager.cache import load_cache, save_cache
    from workspace_manager.scanner import Project, scan_projects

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


def real_path(path: str) -> str:
    expanded = os.path.expanduser(path.strip())
    return os.path.realpath(expanded) if expanded and os.path.exists(expanded) else expanded


def parse_paths(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            result: list[str] = []
            seen: set[str] = set()
            for item in parsed:
                p = str(item).strip()
                if not p:
                    continue
                r = real_path(p)
                if r not in seen:
                    seen.add(r)
                    result.append(p)
            return result
    except Exception:
        pass
    return []


def auto_combo_name(app_paths: Sequence[str]) -> str:
    from workspace_manager.config import extract_app_name

    names = [extract_app_name(p) for p in app_paths if p]
    if not names:
        return "组合启动"
    if len(names) <= 3:
        return " + ".join(names)
    return " + ".join(names[:2]) + f" 等 {len(names)} 个"


def entry_icons(front: str, back: str = "") -> dict[str, object]:
    def icon(path: str, size: int) -> dict[str, object]:
        return {"type": "fileicon", "src": path, "size": {"width": size, "height": size}}

    # Reset unused layers when the list reuses a cell.
    return {
        "cfgIcon.image": None if back else icon(front, 24),
        "cfgBack.image": icon(back, 17) if back else None,
        "cfgFront.image": icon(front, 17) if back else None,
    }


def build_configured_entry_rows() -> tuple[list[dict[str, object]], int, int]:
    """Build unified left-side rows: single-app entries + multi-app combo entries."""
    from workspace_manager.config import (
        extract_app_name,
        load_workflow_config,
        resolve_configured_apps,
    )
    from workspace_manager.profiles import load_profiles, resolve_active_app

    cfg = load_workflow_config()
    _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
    profiles = load_profiles()
    rows: list[dict[str, object]] = []

    for app in all_apps:
        if app.is_default:
            role = "默认应用"
        elif app.is_terminal:
            role = "终端"
        else:
            role = "单应用"
        rows.append(
            {
                "uid": f"app:{app.path}",
                **entry_icons(app.path),
                "cfgTitle.text": app.name,
                "cfgSub.text": role,
                "cfgBadge.text": app.key if app.key else "—",
                "entry_kind": "app",
                "entry_id": app.path,
                "entry_name": app.name,
                "entry_key": app.key,
                "is_default": "1" if app.is_default else "0",
            }
        )

    for prof in profiles:
        fg_path = resolve_active_app(prof.app_paths, prof.active_app)
        fg_real = real_path(fg_path) if fg_path else ""
        names = [
            f"★{extract_app_name(p)}"
            if (len(prof.app_paths) >= 2 and real_path(p) == fg_real)
            else extract_app_name(p)
            for p in prof.app_paths
        ]
        badge = prof.key if prof.key else f"{len(names)} 个"
        rows.append(
            {
                "uid": f"profile:{prof.id}",
                **entry_icons(
                    fg_path,
                    next((p for p in prof.app_paths if real_path(p) != fg_real), ""),
                ),
                "cfgTitle.text": prof.name,
                "cfgSub.text": " + ".join(names),
                "cfgBadge.text": badge,
                "entry_kind": "profile",
                "entry_id": prof.id,
                "entry_name": prof.name,
                "entry_key": prof.key,
                "is_default": "0",
            }
        )

    return rows, len(all_apps), len(profiles)


def build_installed_rows(force: bool = False) -> list[dict[str, object]]:
    from workspace_manager.config import load_workflow_config, resolve_configured_apps
    from workspace_manager.store import list_installed_mac_apps

    cfg = load_workflow_config()
    _, all_apps = resolve_configured_apps(cfg, use_mdfind=False)
    configured_by_real = {real_path(a.path): a for a in all_apps if a.path}

    installed = list(list_installed_mac_apps(force=force))
    installed_reals = {real_path(path) for _, path in installed}

    extra_entries: list[tuple[str, str]] = []
    for a in all_apps:
        if not a.path:
            continue
        r = real_path(a.path)
        if r not in installed_reals:
            installed_reals.add(r)
            extra_entries.append((a.name, a.path))

    combined = sorted(installed + extra_entries, key=lambda pair: pair[0].lower())
    rows: list[dict[str, object]] = []
    for name, path in combined:
        r = real_path(path)
        existing = configured_by_real.get(r)
        if existing and existing.key:
            tag = f"已配 · {existing.key}"
        elif existing:
            tag = "已配"
        else:
            tag = ""
        rows.append(
            {
                "uid": f"inst:{path}",
                "instIcon.image": {
                    "type": "fileicon",
                    "src": path,
                    "size": {"width": 20, "height": 20},
                },
                "instTitle.text": name,
                "instTag.text": tag,
                "app_path": path,
                "app_name": name,
            }
        )
    return rows


def build_workspace_rows(raw_ws: str) -> tuple[list[dict[str, object]], str]:
    from workspace_manager.config import parse_list_setting
    from workspace_manager.scanner import contract_home

    paths = [os.path.expanduser(p) for p in parse_list_setting(raw_ws)]
    rows: list[dict[str, object]] = []
    for p in paths:
        exists = os.path.isdir(p)
        rows.append(
            {
                "uid": f"ws:{p}",
                "wsIcon.image": {
                    "type": "fileicon" if exists else "symbol",
                    "src": p if exists else "exclamationmark.triangle",
                    "size": {"width": 16, "height": 16},
                },
                "wsTitle.text": contract_home(p) + ("" if exists else "（目录不存在）"),
                "ws_path": p,
            }
        )
    normalized = ",".join(contract_home(p) for p in paths)
    return rows, normalized


def installed_data(rows: list[dict[str, object]]) -> dict[str, object]:
    return {
        "type": "basic",
        "filter": {
            "type": "basic",
            "args": ["instTitle.text", "app_path"],
            "match": "{value:appSearchField.text}",
            "matchmode": "wordmatchanyorder",
        },
        "src": rows,
    }


def projects_data(rows: list[dict[str, object]]) -> dict[str, object]:
    return {
        "type": "basic",
        "filter": {
            "type": "basic",
            "args": "match",
            "match": "{value:projSearchField.text}",
            "matchmode": "wordmatchanyorder",
        },
        "src": rows,
    }


def collect_project_folders(
    projects: Sequence[Project],
    workspace_roots: Sequence[str] = (),
) -> list[tuple[str, str, int]]:
    """Return [(folder_path, display_path, count)] ordered by configured workspaces first."""
    from workspace_manager.scanner import contract_home

    counts: dict[str, int] = {}
    for p in projects:
        parent = os.path.dirname(p.path.rstrip("/")) or p.path
        counts[parent] = counts.get(parent, 0) + 1

    ordered_roots = [os.path.expanduser(w).rstrip("/") for w in workspace_roots if w]
    root_rank = {r: idx for idx, r in enumerate(ordered_roots)}

    def _sort_key(folder: str) -> tuple[int, int, str]:
        if folder in root_rank:
            return (0, root_rank[folder], folder.lower())
        for idx, root in enumerate(ordered_roots):
            if folder.startswith(root + os.sep):
                return (0, idx, folder.lower())
        return (1, 0, folder.lower())

    return [
        (folder, contract_home(folder), counts[folder])
        for folder in sorted(counts.keys(), key=_sort_key)
    ]


def filter_projects_by_group(
    projects: Sequence[Project],
    meta_map: dict[str, ProjectMeta],
    group_filter: str,
) -> list[tuple[Project, ProjectMeta]]:
    from workspace_manager.project_meta import get_project_meta

    pairs = [(p, get_project_meta(p.path, meta_map)) for p in projects]
    if group_filter == "__pinned__":
        pairs = [(p, m) for p, m in pairs if m.pinned]
    elif group_filter == "__configured__":
        pairs = [(p, m) for p, m in pairs if not m.is_empty()]
    elif group_filter == "__ungrouped__":
        pairs = [(p, m) for p, m in pairs if not m.group]
    elif group_filter.startswith("folder:"):
        target_folder = group_filter[len("folder:") :].rstrip("/")
        pairs = [
            (p, m)
            for p, m in pairs
            if (os.path.dirname(p.path.rstrip("/")) or p.path) == target_folder
        ]
    elif group_filter.startswith("group:"):
        target_group = group_filter[len("group:") :]
        pairs = [(p, m) for p, m in pairs if m.group == target_group]
    elif group_filter and group_filter != "__all__":
        pairs = [(p, m) for p, m in pairs if m.group == group_filter]
    pairs.sort(key=lambda pair: (not pair[1].pinned, pair[0].name.lower()))
    return pairs


def build_project_meta_rows(
    pairs: Sequence[tuple[Project, ProjectMeta]],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for project, meta in pairs:
        base = f"{project.name} — {meta.alias}" if meta.alias else project.name
        title = f"★ {base}" if meta.pinned else base
        match_parts = [
            project.name,
            project.workspace,
            meta.alias,
            meta.group,
            meta.tags,
            meta.pinyin,
        ]
        rows.append(
            {
                "uid": f"pmeta:{project.path}",
                "pmIcon.image": {
                    "type": "fileicon",
                    "src": project.path,
                    "size": {"width": 24, "height": 24},
                },
                "pmTitle.text": title,
                "pmSub.text": project.display_path,
                "pmGroup.text": meta.group if meta.group else "",
                "match": " ".join(x for x in match_parts if x),
                "project_path": project.path,
                "project_name": project.name,
            }
        )
    return rows


def project_scopes(
    groups: Sequence[str],
    folders: Sequence[tuple[str, str, int]],
) -> dict[str, str]:
    return {
        **{f"folder:{path}": f"{display}  ({count})" for path, display, count in folders},
        **{f"group:{group}": group for group in groups},
    }


def format_preview_line(project_name: str, meta: ProjectMeta) -> str:
    if not project_name:
        return "在左侧选择一个项目开始设置别名、分组与置顶"
    base = f"{project_name} — {meta.alias}" if meta.alias else project_name
    title = f"★ {base}" if meta.pinned else base
    grp = f"  |  [{meta.group}]" if meta.group else ""
    return f"Alfred 展示预览：{title}{grp}"


def pinyin_hint_text(pinyin: str) -> str:
    if pinyin:
        return f"已生成拼音索引：{pinyin}"
    return "保存中文别名或分组后，自动生成全拼与首字母索引（英文输入法也能秒搜）"


def find_keyword_conflict(
    keyword: str,
    *,
    ignore_app_path: str = "",
    ignore_profile_id: str = "",
) -> Optional[str]:
    if not keyword:
        return None
    from workspace_manager.config import load_workflow_config, resolve_configured_apps
    from workspace_manager.profiles import load_profiles

    cfg = load_workflow_config()
    key_map, _ = resolve_configured_apps(cfg, use_mdfind=False)
    ignore_real = real_path(ignore_app_path) if ignore_app_path else ""
    owner_app = key_map.get(keyword)
    if owner_app and real_path(owner_app.path) != ignore_real:
        return f"单应用「{owner_app.name}」"
    for prof in load_profiles():
        if prof.key == keyword and prof.id != ignore_profile_id:
            return f"组合「{prof.name}」"
    return None


def all_taken_keywords() -> set[str]:
    from workspace_manager.config import load_workflow_config, resolve_configured_apps
    from workspace_manager.profiles import load_profiles

    cfg = load_workflow_config()
    key_map, _ = resolve_configured_apps(cfg, use_mdfind=False)
    taken = set(key_map.keys())
    for prof in load_profiles():
        if prof.key:
            taken.add(prof.key)
    return taken
