from __future__ import annotations

import os
from typing import Mapping, Optional, Sequence

from workspace_manager.config import AppConfig, extract_app_name
from workspace_manager.history import get_last_app_for_project
from workspace_manager.profiles import WorkspaceProfile
from workspace_manager.project_meta import ProjectMeta, get_project_meta, text_to_pinyin_tokens
from workspace_manager.scanner import Project, contract_home


def app_icon(app_path: str) -> dict[str, str]:
    if app_path and os.path.exists(app_path):
        return {"type": "fileicon", "path": app_path}
    return {"path": "./icon.png"}


def info_item(uid: str, title: str, subtitle: str) -> dict[str, object]:
    return {
        "uid": uid,
        "title": title,
        "subtitle": subtitle,
        "valid": False,
        "icon": {"path": "./icon.png"},
    }


def _make_vars(
    action: str,
    folder_path: str,
    app: Optional[AppConfig] = None,
) -> dict[str, str]:
    variables = {
        "action": action,
        "folder_path": folder_path,
    }
    if app is not None:
        variables["app_name"] = app.name
        variables["app_path"] = app.path
        variables["app_key"] = app.key
    return variables


def _project_rank(project: Project, meta: ProjectMeta, terms: list[str]) -> Optional[list[int]]:
    if not terms:
        return []

    name = project.name.casefold()
    alias = meta.alias.casefold()
    # Saved pinyin combines alias and group. Only alias tokens get the higher rank.
    alias_pinyin = meta.pinyin
    if meta.group and any(term in meta.pinyin for term in terms):
        alias_pinyin = text_to_pinyin_tokens(meta.alias)
    group = f"#{meta.group}" if meta.group else ""
    other = f"{group} {meta.tags} {project.workspace} {meta.pinyin}".casefold()
    ranks = []
    for term in terms:
        if name.startswith(term):
            ranks.append(0)
        elif term in alias or term in alias_pinyin:
            ranks.append(1)
        elif term in name:
            ranks.append(2)
        elif term in other:
            ranks.append(3)
        else:
            return None
    return sorted(ranks)  # Keep the same order when query terms are rearranged.


def _sort_projects_with_meta(
    projects: Sequence[Project],
    meta_map: Optional[Mapping[str, ProjectMeta]],
    query: str,
) -> list[tuple[Project, ProjectMeta]]:
    terms = query.casefold().split()
    ranked = []
    for project in projects:
        meta = get_project_meta(project.path, meta_map) if meta_map else ProjectMeta()
        rank = _project_rank(project, meta, terms)
        if rank is not None:
            key = (not meta.pinned, rank, project.name.lower(), project.display_path.lower())
            ranked.append((key, project, meta))
    ranked.sort(key=lambda row: row[0])
    return [(project, meta) for _, project, meta in ranked]


def _format_project_fields(
    project: Project,
    meta: ProjectMeta,
    action_suffix: str,
) -> tuple[str, str]:
    base_title = f"{project.name}  —  {meta.alias}" if meta.alias else project.name
    title = f"★ {base_title}" if meta.pinned else base_title

    if meta.group:
        subtitle = f"[{meta.group}]  ·  {project.display_path}  ·  {action_suffix}"
    else:
        subtitle = f"{project.display_path}  ·  {action_suffix}"

    return title, subtitle


def build_keyword_project_items(
    projects: Sequence[Project],
    app: AppConfig,
    terminal_app: AppConfig,
    meta_map: Optional[Mapping[str, ProjectMeta]] = None,
    query: str = "",
) -> list[dict[str, object]]:
    if not projects:
        return [
            info_item(
                "no_projects",
                "未找到项目",
                "请检查 Workflow 配置中的工作区路径（workspace）",
            )
        ]

    icon = app_icon(app.path)
    items: list[dict[str, object]] = []
    for project, meta in _sort_projects_with_meta(projects, meta_map, query):
        title, subtitle = _format_project_fields(project, meta, f"使用 {app.name} 打开")
        items.append(
            {
                "title": title,
                "subtitle": subtitle,
                "arg": project.path,
                "icon": icon,
                "variables": _make_vars("open", project.path, app),
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在访达中显示 {project.display_path}",
                        "variables": _make_vars("reveal", project.path),
                    },
                    "alt": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在 {terminal_app.name} 中打开",
                        "variables": _make_vars("open", project.path, terminal_app),
                    },
                    "ctrl": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"复制路径到剪贴板：{project.path}",
                        "variables": _make_vars("copy", project.path),
                    },
                    "shift": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"选择其他应用打开 {project.name}...",
                        "variables": _make_vars("choose_app", project.path),
                    },
                },
            }
        )
    return items


def build_profile_project_items(
    projects: Sequence[Project],
    profile: WorkspaceProfile,
    terminal_app: AppConfig,
    meta_map: Optional[Mapping[str, ProjectMeta]] = None,
    query: str = "",
) -> list[dict[str, object]]:
    if not projects:
        return [
            info_item(
                "no_projects",
                "未找到项目",
                "请检查 Workflow 配置中的工作区路径（workspace）",
            )
        ]

    app_names = " + ".join(extract_app_name(p) for p in profile.app_paths)
    first_valid = next((p for p in profile.app_paths if os.path.exists(p)), "")
    icon = app_icon(first_valid) if first_valid else {"path": "./icon.png"}

    items: list[dict[str, object]] = []
    for project, meta in _sort_projects_with_meta(projects, meta_map, query):
        title, subtitle = _format_project_fields(
            project, meta, f"组合启动：{profile.name}（{app_names}）"
        )
        items.append(
            {
                "title": title,
                "subtitle": subtitle,
                "arg": project.path,
                "icon": icon,
                "variables": {
                    "action": "open",
                    "folder_path": project.path,
                    "profile_id": profile.id,
                },
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在访达中显示 {project.display_path}",
                        "variables": _make_vars("reveal", project.path),
                    },
                    "alt": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在 {terminal_app.name} 中打开",
                        "variables": _make_vars("open", project.path, terminal_app),
                    },
                    "ctrl": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"复制路径到剪贴板：{project.path}",
                        "variables": _make_vars("copy", project.path),
                    },
                    "shift": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"选择其他应用打开 {project.name}...",
                        "variables": _make_vars("choose_app", project.path),
                    },
                },
            }
        )
    return items


def build_unified_project_items(
    projects: Sequence[Project],
    apps: Sequence[AppConfig],
    history: dict[str, dict[str, object]],
    terminal_app: AppConfig,
    meta_map: Optional[Mapping[str, ProjectMeta]] = None,
    query: str = "",
) -> list[dict[str, object]]:
    if not apps:
        return [
            info_item(
                "no_apps",
                "未找到已安装的应用",
                "请在 Workflow 配置中设置默认应用，或通过 wm 添加应用",
            )
        ]
    if not projects:
        return [
            info_item(
                "no_projects",
                "未找到项目",
                "请检查 Workflow 配置中的工作区路径（workspace）",
            )
        ]

    default_app = apps[0]
    apps_by_path = {os.path.realpath(a.path): a for a in apps if os.path.exists(a.path)}
    items: list[dict[str, object]] = []

    for project, meta in _sort_projects_with_meta(projects, meta_map, query):
        chosen_app = default_app
        is_remembered = False

        last = get_last_app_for_project(project.path, history)
        if last:
            last_path = str(last.get("app_path", ""))
            if last_path and os.path.exists(last_path):
                matched = apps_by_path.get(os.path.realpath(last_path))
                if matched:
                    chosen_app = matched
                    is_remembered = True

        suffix = f"使用 {chosen_app.name} 打开（上次使用）" if is_remembered else f"使用 {chosen_app.name} 打开"
        title, subtitle = _format_project_fields(project, meta, suffix)
        items.append(
            {
                "title": title,
                "subtitle": subtitle,
                "arg": project.path,
                "icon": app_icon(chosen_app.path),
                "variables": _make_vars("open", project.path, chosen_app),
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"选择应用打开 {project.name}...",
                        "variables": _make_vars("choose_app", project.path),
                    },
                    "alt": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在 {terminal_app.name} 中打开",
                        "variables": _make_vars("open", project.path, terminal_app),
                    },
                    "ctrl": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"在访达中显示 {project.display_path}",
                        "variables": _make_vars("reveal", project.path),
                    },
                    "shift": {
                        "valid": True,
                        "arg": project.path,
                        "subtitle": f"复制路径到剪贴板：{project.path}",
                        "variables": _make_vars("copy", project.path),
                    },
                },
            }
        )
    return items


def build_app_picker_items(
    apps: Sequence[AppConfig],
    folder_path: str,
    profiles: Sequence[WorkspaceProfile] = (),
) -> list[dict[str, object]]:
    if not apps and not profiles:
        return [
            info_item(
                "no_apps",
                "未找到已安装的应用",
                "请在 Workflow 配置中设置默认应用，或通过 wm 添加应用",
            )
        ]

    folder_name = os.path.basename(folder_path.rstrip("/")) or folder_path
    display_path = contract_home(folder_path)
    items: list[dict[str, object]] = []
    for app in apps:
        match_tokens = f"{app.key} {app.name}".strip()
        items.append(
            {
                "uid": f"picker:{app.path}",
                "title": f"{folder_name}  →  {app.name}",
                "subtitle": f"使用 {app.name} 打开 {display_path}",
                "match": match_tokens,
                "arg": folder_path,
                "icon": app_icon(app.path),
                "variables": _make_vars("open", folder_path, app),
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": folder_path,
                        "subtitle": f"复制路径到剪贴板：{folder_path}",
                        "variables": _make_vars("copy", folder_path),
                    },
                    "ctrl": {
                        "valid": True,
                        "arg": folder_path,
                        "subtitle": f"在访达中显示 {display_path}",
                        "variables": _make_vars("reveal", folder_path),
                    },
                },
            }
        )

    for profile in profiles:
        valid_apps = [p for p in profile.app_paths if os.path.exists(p)]
        if not valid_apps:
            continue
        names = " + ".join(extract_app_name(p) for p in valid_apps)
        match_tokens = f"组合 profile {profile.key} {profile.name} {names}".strip()
        items.append(
            {
                "uid": f"picker:profile:{profile.id}",
                "title": f"{folder_name}  →  {profile.name}（组合）",
                "subtitle": f"同时启动：{names}",
                "match": match_tokens,
                "arg": folder_path,
                "icon": app_icon(valid_apps[0]),
                "variables": {
                    "action": "open",
                    "folder_path": folder_path,
                    "profile_id": profile.id,
                },
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": folder_path,
                        "subtitle": f"复制路径到剪贴板：{folder_path}",
                        "variables": _make_vars("copy", folder_path),
                    },
                    "ctrl": {
                        "valid": True,
                        "arg": folder_path,
                        "subtitle": f"在访达中显示 {display_path}",
                        "variables": _make_vars("reveal", folder_path),
                    },
                },
            }
        )
    return items


def build_manage_apps_items(
    default_app: Optional[AppConfig],
    dynamic_apps: Sequence[AppConfig],
) -> list[dict[str, object]]:
    items: list[dict[str, object]] = [
        {
            "uid": "manage:add_new",
            "title": "➕ 添加新应用...",
            "subtitle": "从本机已安装的应用中选择并绑定快捷关键词",
            "match": "add new 添加 新增 应用 app",
            "arg": "",
            "icon": {"path": "./icon.png"},
            "variables": {"action": "pick_new_app"},
        }
    ]

    if default_app is not None:
        kw_label = f"关键词：{default_app.key}" if default_app.key else "未设关键词"
        items.append(
            {
                "uid": f"manage:default:{default_app.path}",
                "title": f"{default_app.name}（默认）",
                "subtitle": f"{kw_label}  ·  默认应用（可在 Alfred Workflow 配置面板修改）",
                "match": f"{default_app.key} {default_app.name} default 默认",
                "valid": False,
                "icon": app_icon(default_app.path),
            }
        )

    for app in dynamic_apps:
        kw_label = f"关键词：{app.key}" if app.key else "仅用于 p / op"
        items.append(
            {
                "uid": f"manage:dynamic:{app.path}",
                "title": app.name,
                "subtitle": f"{kw_label}  ·  回车修改关键词  ·  ⌘ 删除",
                "match": f"{app.key} {app.name}".strip(),
                "arg": app.path,
                "icon": app_icon(app.path),
                "variables": {
                    "action": "edit_keyword",
                    "pending_app_path": app.path,
                    "pending_app_name": app.name,
                    "pending_old_key": app.key,
                },
                "mods": {
                    "cmd": {
                        "valid": True,
                        "arg": app.path,
                        "subtitle": f"移除 {app.name}（取消绑定关键词）",
                        "variables": {
                            "action": "remove_app",
                            "pending_app_path": app.path,
                            "pending_app_name": app.name,
                        },
                    }
                },
            }
        )
    return items


def build_installed_apps_picker_items(
    installed_apps: Sequence[tuple[str, str]],
    configured_by_realpath: dict[str, AppConfig],
) -> list[dict[str, object]]:
    if not installed_apps:
        return [info_item("no_installed_apps", "未扫描到本机应用", "请检查 /Applications 目录")]

    items: list[dict[str, object]] = []
    for name, path in installed_apps:
        real = os.path.realpath(path) if os.path.exists(path) else path
        existing = configured_by_realpath.get(real)
        if existing:
            kw_hint = f"关键词：{existing.key}" if existing.key else "无直达关键词"
            subtitle = f"已添加（{kw_hint}） ·  回车修改关键词  ·  {contract_home(path)}"
            old_key = existing.key
        else:
            subtitle = f"回车选择并设置关键词  ·  {contract_home(path)}"
            old_key = ""

        items.append(
            {
                "uid": f"install:{path}",
                "title": name,
                "subtitle": subtitle,
                "match": f"{name} {old_key}".strip(),
                "arg": path,
                "icon": app_icon(path),
                "variables": {
                    "action": "edit_keyword",
                    "pending_app_path": path,
                    "pending_app_name": name,
                    "pending_old_key": old_key,
                },
            }
        )
    return items


def build_keyword_prompt_items(
    app_name: str,
    app_path: str,
    typed_query: str,
    suggested_key: str,
    existing_key_owners: dict[str, str],
) -> list[dict[str, object]]:
    icon = app_icon(app_path)
    kw = typed_query.strip()
    display = contract_home(app_path)

    def _save_item(uid: str, title: str, subtitle: str, key_value: str) -> dict[str, object]:
        return {
            "uid": uid,
            "title": title,
            "subtitle": subtitle,
            "arg": key_value,
            "icon": icon,
            "variables": {
                "action": "save_app",
                "pending_app_path": app_path,
                "pending_app_name": app_name,
                "pending_keyword": key_value,
            },
        }

    if kw:
        owner = existing_key_owners.get(kw)
        if owner and owner != app_name:
            sub = f"注意：关键词 '{kw}' 原属于 {owner}，回车将改绑给 {app_name}"
        else:
            sub = f"回车确认保存并立即生效  ·  {display}"
        return [
            _save_item(
                "prompt:custom",
                f"保存：{kw}  →  {app_name}",
                sub,
                kw,
            )
        ]

    items: list[dict[str, object]] = []
    if suggested_key:
        items.append(
            _save_item(
                "prompt:suggested",
                f"输入关键词（建议：{suggested_key}  →  {app_name}）",
                f"直接打字自定义关键词，或直接回车使用建议关键词 '{suggested_key}'",
                suggested_key,
            )
        )
    items.append(
        _save_item(
            "prompt:nokey",
            f"不设直达关键词，仅添加 {app_name} 到 p / op 列表",
            f"不占用顶层关键词  ·  {display}",
            "",
        )
    )
    return items
