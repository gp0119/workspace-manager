from __future__ import annotations

import os
from typing import Optional, Sequence

from workspace_manager.ui_data import installed_data
from workspace_manager.ui_theme import (
    BG_CARD,
    BG_INPUT,
    BG_SUBTLE,
    DANGER,
    DANGER_SOFT,
    EMERALD,
    EMERALD_DARK,
    EMERALD_INK,
    EMERALD_SOFT,
    INDIGO,
    INDIGO_DARK,
    INDIGO_INK,
    INDIGO_MUTED,
    INDIGO_ON_DARK,
    INDIGO_SOFT,
    RADIUS_CARD,
    RADIUS_CONTROL,
    RADIUS_ROW,
    TEXT_BODY,
    TEXT_FAINT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    icon_button,
    input_box,
    mode_style_updates,
    pill_button,
    script_pill_button,
    search_box,
    section_header_left,
)


def chip_styles(paths: Sequence[str], active: str) -> dict[str, dict[str, object]]:
    from workspace_manager.config import extract_app_name

    styles: dict[str, dict[str, object]] = {}
    for i, path in enumerate(paths):
        selected = path == active
        name = extract_app_name(path)
        styles[f"chip{i}"] = {"background": INDIGO if selected else INDIGO_SOFT}
        styles[f"chipName{i}"] = {
            "text": f"★ {name}" if selected else name,
            "colour": BG_CARD if selected else INDIGO_DARK,
            "font": {"size": 12, "weight": "semibold" if selected else "medium"},
        }
        styles[f"chipRemove{i}"] = {
            "contenttintcolour": INDIGO_ON_DARK if selected else INDIGO_MUTED
        }
    return styles


def build_selected_apps_bar(
    selected_paths: Sequence[str],
    active_app: str = "",
) -> dict[str, object]:
    """Removable app chips bar — plain view, never triggers dataview changed loops.

    When 2+ apps are selected, clicking an app's name marks it as the final foreground (Active) app
    while other apps open silently in the background (`open -g`).
    """
    if not selected_paths:
        return {
            "id": "selectedAppsBar",
            "constraints": {"region": "centre", "position": "left"},
            "type": "view",
            "layout": "inline",
            "direction": "horizontal",
            "spacing": 6,
            "components": [
                {
                    "type": "label",
                    "text": "请在上方点选应用（单选=单开 · 多选=组合启动）",
                    "colour": TEXT_FAINT,
                    "font": {"size": 12},
                }
            ],
        }

    is_combo = len(selected_paths) >= 2
    from workspace_manager.config import extract_app_name
    from workspace_manager.profiles import resolve_active_app

    resolved_active = resolve_active_app(selected_paths, active_app) if is_combo else ""

    chips: list[dict[str, object]] = []
    max_chips = 4
    visible = selected_paths[:max_chips]
    styles = chip_styles(visible, resolved_active)
    for i, path in enumerate(visible):
        name = extract_app_name(path)
        icon: dict[str, object] = (
            {"type": "fileicon", "src": path, "size": {"width": 16, "height": 16}}
            if os.path.exists(path)
            else {"type": "symbol", "src": "app.dashed", "size": {"width": 16, "height": 16}}
        )
        if is_combo:
            bg = styles[f"chip{i}"]["background"]
            updates = chip_styles(visible, path)
            updates["statusLabel"] = {
                "text": f"★ 组合启动后将激活「{name}」（其他应用后台静默打开）· 按 ⌘S 保存"
            }
            # A borderless button covers the padded icon and name, but never the remove button.
            chip_components: list[dict[str, object]] = [
                {
                    "type": "view",
                    "layout": "stack",
                    "components": [
                        {
                            "type": "view",
                            "layout": "inline",
                            "direction": "horizontal",
                            "padding": 5,
                            "spacing": 5,
                            "components": [
                                {
                                    "type": "imageview",
                                    "image": icon,
                                    "constraints": {
                                        "position": "centre",
                                        "size": {"width": 16, "height": 16},
                                    },
                                },
                                {
                                    "type": "label",
                                    "id": f"chipName{i}",
                                    "constraints": {"position": "centre"},
                                    **styles[f"chipName{i}"],
                                },
                            ],
                        },
                        {
                            "type": "button",
                            "text": "",
                            "bordered": False,
                            "tooltip": f"将 {name} 设为前台应用",
                            "events": [
                                {
                                    "triggers": "actioned",
                                    "action": {
                                        "type": "json",
                                        "src": {
                                            "variables": {"active_app_path": path},
                                            "update": {"ids": updates},
                                        },
                                    },
                                }
                            ],
                        },
                    ],
                },
                {
                    "id": f"chipRemove{i}",
                    "constraints": {"position": "centre", "size": {"width": 18, "height": 26}},
                    "type": "button",
                    "text": "×",
                    "bordered": False,
                    **styles[f"chipRemove{i}"],
                    "font": {"size": 12, "weight": "semibold"},
                    "tooltip": f"移除 {name}",
                    "events": [
                        {
                            "triggers": "actioned",
                            "action": {
                                "type": "script",
                                "src": "bridge",
                                "args": [
                                    "remove-selected-app",
                                    path,
                                    "{var:select_mode}",
                                    "{var:selected_apps_json}",
                                    "{var:editing_kind}",
                                    "{var:editing_entry_id}",
                                ],
                            },
                        }
                    ],
                },
            ]
        else:
            bg = INDIGO_SOFT
            chip_components = [
                {
                    "constraints": {"position": "centre", "size": {"width": 16, "height": 16}},
                    "type": "imageview",
                    "resize": "fit",
                    "image": icon,
                },
                {
                    "constraints": {"position": "centre"},
                    "type": "button",
                    "text": f"{name} ×",
                    "bordered": False,
                    "contenttintcolour": INDIGO_DARK,
                    "font": {"size": 12, "weight": "medium"},
                    "tooltip": f"点击移除 {name}",
                    "events": [
                        {
                            "triggers": "actioned",
                            "action": {
                                "type": "script",
                                "src": "bridge",
                                "args": [
                                    "remove-selected-app",
                                    path,
                                    "{var:select_mode}",
                                    "{var:selected_apps_json}",
                                    "{var:editing_kind}",
                                    "{var:editing_entry_id}",
                                ],
                            },
                        }
                    ],
                },
            ]

        chips.append(
            {
                "id": f"chip{i}",
                "type": "view",
                "layout": "inline",
                "direction": "horizontal",
                "padding": 0 if is_combo else 5,
                "spacing": 0 if is_combo else 5,
                "cornerradius": RADIUS_CONTROL,
                "background": bg,
                "components": chip_components,
            }
        )

    if len(selected_paths) > max_chips:
        chips.append(
            {
                "constraints": {"position": "centre"},
                "type": "label",
                "text": f"+{len(selected_paths) - max_chips}",
                "colour": INDIGO_MUTED,
                "font": {"size": 11, "weight": "semibold"},
            }
        )

    return {
        "id": "selectedAppsBar",
        "constraints": {"region": "centre", "position": "left"},
        "type": "view",
        "layout": "inline",
        "direction": "horizontal",
        "spacing": 6,
        "components": chips,
    }


def editor_updates(
    selected_paths: Sequence[str],
    select_mode: str,
    keyword: Optional[str] = None,
    entry_name: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, object]:
    """Update only mode pills/fields — NEVER rebuild installedApps (avoids dataview event loops)."""
    updates: dict[str, object] = {**mode_style_updates(select_mode)}
    if keyword is not None:
        updates["keywordField"] = {"text": keyword}
    if entry_name is not None:
        updates["entryNameField"] = {"text": entry_name}
    if status is not None:
        updates["statusLabel"] = {"text": status}
    return updates


_SAVE_ENTRY_ARGS = [
    "save-entry",
    "{var:selected_apps_json}",
    "{value:keywordField.text}",
    "{value:entryNameField.text}",
    "{var:editing_kind}",
    "{var:editing_entry_id}",
    "{var:editing_is_default}",
    "{var:active_app_path}",
]


def build_apps_tab_view(
    entry_rows: list[dict[str, object]],
    inst_rows: list[dict[str, object]],
    ws_rows: list[dict[str, object]],
    selected_paths: Sequence[str],
    select_mode: str,
    initial_key: str,
    initial_name: str,
    active_app: str = "",
) -> dict[str, object]:
    is_multi = select_mode == "multi"

    left_pane: dict[str, object] = {
        "constraints": {"region": "left", "size": {"width": 320}},
        "type": "view",
        "layout": "border",
        "padding": 14,
        "spacing": 10,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "components": [
            {
                "constraints": {"region": "top"},
                "type": "view",
                "layout": "border",
                "spacing": 8,
                "components": [
                    section_header_left("启动入口", "configuredCountBadge", len(entry_rows)),
                    {
                        "constraints": {"region": "right", "position": "centre"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "horizontal",
                        "spacing": 5,
                        "components": [
                            icon_button(
                                "plus",
                                background=INDIGO_SOFT,
                                tint=INDIGO,
                                tooltip="新建启动入口（单选或多选应用）(⌘N)",
                                action_args=["new-entry", "{var:select_mode}"],
                                shortcut="⌘N",
                            ),
                            icon_button(
                                "trash",
                                background=DANGER_SOFT,
                                tint=DANGER,
                                tooltip="移除选中的启动入口 (⌘⌫)",
                                action_args=[
                                    "remove-entry",
                                    "{value:configuredEntries.selected.entry_kind}",
                                    "{value:configuredEntries.selected.entry_id}",
                                ],
                                shortcut="⌘⌫",
                            ),
                            icon_button(
                                "arrow.clockwise",
                                background=BG_SUBTLE,
                                tint=TEXT_SECONDARY,
                                tooltip="刷新项目与应用缓存 (⌘R)",
                                action_args=["refresh", "apps"],
                                shortcut="⌘R",
                            ),
                        ],
                    },
                ],
            },
            {
                "constraints": {"region": "centre"},
                "id": "configuredEntries",
                "type": "dataview",
                "placeholder": "暂无已配置启动入口",
                "spacing": 4,
                "behaviour": {"selection": {"wrap": "vertical"}},
                "events": [
                    {
                        "triggers": "changed",
                        "action": {
                            "type": "script",
                            "src": "bridge",
                            "args": [
                                "select-entry",
                                "{value:self.selected.entry_kind}",
                                "{value:self.selected.entry_id}",
                            ],
                        },
                    }
                ],
                "cell": {
                    "height": 44,
                    "init": {
                        "cfgCell.background": None,
                        "cfgTitle.colour": TEXT_PRIMARY,
                        "cfgSub.colour": TEXT_FAINT,
                        "cfgBadge.colour": INDIGO,
                    },
                    "selected": {
                        "cfgCell.background": INDIGO_SOFT,
                        "cfgTitle.colour": INDIGO_INK,
                        "cfgSub.colour": INDIGO,
                        "cfgBadge.colour": INDIGO_DARK,
                    },
                    "root": {
                        "id": "cfgCell",
                        "type": "view",
                        "layout": "border",
                        "padding": 6,
                        "spacing": 8,
                        "cornerradius": RADIUS_ROW,
                        "components": [
                            {
                                "constraints": {
                                    "region": "left",
                                    "position": "centre",
                                    "size": {"width": 24, "height": 24},
                                },
                                "type": "view",
                                "layout": "stack",
                                "components": [
                                    {"id": "cfgIcon", "type": "imageview", "resize": "fit"},
                                    {
                                        "id": "cfgBack",
                                        "type": "imageview",
                                        "constraints": {
                                            "position": "topleft",
                                            "size": {"width": 17, "height": 17},
                                        },
                                    },
                                    {
                                        "id": "cfgFront",
                                        "type": "imageview",
                                        "constraints": {
                                            "position": "bottomright",
                                            "size": {"width": 17, "height": 17},
                                        },
                                    },
                                ],
                            },
                            {
                                "constraints": {
                                    "region": "centre",
                                    "position": "centre",
                                    "stretch": "horizontal",
                                },
                                "type": "view",
                                "layout": "inline",
                                "direction": "vertical",
                                "spacing": 1,
                                "components": [
                                    {
                                        "id": "cfgTitle",
                                        "type": "label",
                                        "colour": TEXT_PRIMARY,
                                        "font": {"size": 13, "weight": "semibold"},
                                        "linebreak": "truncatetail",
                                    },
                                    {
                                        "id": "cfgSub",
                                        "type": "label",
                                        "colour": TEXT_FAINT,
                                        "font": {"size": 11},
                                        "linebreak": "truncatetail",
                                    },
                                ],
                            },
                            {
                                "constraints": {"region": "right", "position": "centre"},
                                "id": "cfgBadge",
                                "type": "label",
                                "colour": INDIGO,
                                "textalign": "right",
                                "font": {"size": 12, "weight": "semibold", "monospaced": True},
                            },
                        ],
                    },
                },
                "data": {"type": "basic", "src": entry_rows},
            },
        ],
    }

    installed_card: dict[str, object] = {
        "constraints": {"region": "centre"},
        "type": "view",
        "layout": "border",
        "padding": 12,
        "spacing": 8,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "shortcuts": [
            {
                "shortcut": "↑",
                "action": {"type": "function", "src": "installedApps", "args": "selectprevious"},
            },
            {
                "shortcut": "↓",
                "action": {"type": "function", "src": "installedApps", "args": "selectnext"},
            },
        ],
        "components": [
            {
                "constraints": {"region": "top"},
                "type": "view",
                "layout": "border",
                "spacing": 8,
                "components": [
                    {
                        "constraints": {"region": "left", "position": "centre"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "horizontal",
                        "spacing": 5,
                        "components": [
                            script_pill_button(
                                "单选",
                                [
                                    "set-select-mode",
                                    "single",
                                    "{var:selected_apps_json}",
                                    "{var:editing_kind}",
                                    "{var:editing_entry_id}",
                                ],
                                background=BG_SUBTLE if is_multi else INDIGO_SOFT,
                                tint=TEXT_SECONDARY if is_multi else INDIGO_DARK,
                                weight="semibold",
                                tooltip="点击列表直接切换单个应用",
                                pill_id="modeSinglePill",
                                btn_id="modeSingleBtn",
                            ),
                            script_pill_button(
                                "多选",
                                [
                                    "set-select-mode",
                                    "multi",
                                    "{var:selected_apps_json}",
                                    "{var:editing_kind}",
                                    "{var:editing_entry_id}",
                                ],
                                background=INDIGO_SOFT if is_multi else BG_SUBTLE,
                                tint=INDIGO_DARK if is_multi else TEXT_SECONDARY,
                                weight="semibold",
                                tooltip="勾选多个应用保存为组合一键多开",
                                pill_id="modeMultiPill",
                                btn_id="modeMultiBtn",
                            ),
                        ],
                    },
                    search_box(
                        "appSearchField",
                        "installedApps",
                        "搜索应用 · ⌘F",
                        constraints={"region": "centre"},
                    ),
                    {
                        "constraints": {"region": "right", "position": "centre"},
                        "type": "view",
                        "layout": "stack",
                        "components": [
                            pill_button(
                                "浏览 .app",
                                background=BG_SUBTLE,
                                tint=TEXT_BODY,
                                font_size=11,
                                weight="medium",
                                tooltip="从访达选择任意位置的 .app 应用",
                                action={
                                    "type": "json",
                                    "src": {
                                        "opendialog": {
                                            "canchoosefiles": True,
                                            "canchoosefolders": False,
                                            "filetypes": ["com.apple.application-bundle"],
                                            "folder": "/Applications",
                                            "prompt": "选择应用",
                                            "message": "请选择要添加到 Workspace Manager 的 .app 应用",
                                            "setvariable": "picked_app_path",
                                            "action": {
                                                "type": "script",
                                                "src": "bridge",
                                                "args": [
                                                    "pick-dialog",
                                                    "{var:picked_app_path}",
                                                    "{var:select_mode}",
                                                    "{var:selected_apps_json}",
                                                    "{var:editing_kind}",
                                                    "{var:editing_entry_id}",
                                                ],
                                            },
                                        }
                                    },
                                },
                            )
                        ],
                    },
                ],
            },
            {
                "constraints": {"region": "centre"},
                "id": "installedApps",
                "type": "dataview",
                "placeholder": "没有匹配的应用",
                "spacing": 2,
                "behaviour": {"selection": {"wrap": "vertical"}},
                "events": [
                    {
                        "triggers": "changed",
                        "action": {
                            "type": "script",
                            "src": "bridge",
                            "args": [
                                "pick-installed",
                                "{value:self.selected.app_path}",
                                "{value:self.selected.app_name}",
                                "{var:select_mode}",
                                "{var:selected_apps_json}",
                                "{var:editing_kind}",
                                "{var:editing_entry_id}",
                            ],
                        },
                    },
                    {
                        "triggers": "actioned",
                        "action": {
                            "type": "script",
                            "src": "bridge",
                            "args": [
                                "ensure-installed",
                                "{value:self.selected.app_path}",
                                "{value:self.selected.app_name}",
                                "{var:select_mode}",
                                "{var:selected_apps_json}",
                                "{var:editing_kind}",
                                "{var:editing_entry_id}",
                            ],
                        },
                    },
                ],
                "cell": {
                    "height": 34,
                    "init": {
                        "instCell.background": None,
                        "instTitle.colour": TEXT_PRIMARY,
                        "instTag.colour": EMERALD,
                    },
                    "selected": {
                        "instCell.background": EMERALD_SOFT,
                        "instTitle.colour": EMERALD_INK,
                        "instTag.colour": EMERALD_DARK,
                    },
                    "root": {
                        "id": "instCell",
                        "type": "view",
                        "layout": "border",
                        "padding": 6,
                        "spacing": 8,
                        "cornerradius": RADIUS_CONTROL,
                        "components": [
                            {
                                "constraints": {
                                    "region": "left",
                                    "position": "centre",
                                    "size": {"width": 20, "height": 20},
                                },
                                "id": "instIcon",
                                "type": "imageview",
                                "resize": "fit",
                            },
                            {
                                "constraints": {
                                    "region": "centre",
                                    "position": "centre",
                                    "stretch": "horizontal",
                                },
                                "id": "instTitle",
                                "type": "label",
                                "colour": TEXT_PRIMARY,
                                "font": {"size": 13, "weight": "medium"},
                                "linebreak": "truncatetail",
                            },
                            {
                                "constraints": {"region": "right", "position": "centre"},
                                "id": "instTag",
                                "type": "label",
                                "colour": EMERALD,
                                "textalign": "right",
                                "font": {"size": 11, "weight": "semibold"},
                            },
                        ],
                    },
                },
                "data": installed_data(inst_rows),
            },
        ],
    }

    editor_card: dict[str, object] = {
        "type": "view",
        "layout": "inline",
        "direction": "vertical",
        "padding": 12,
        "spacing": 8,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "components": [
            {
                "type": "view",
                "layout": "border",
                "spacing": 8,
                "components": [
                    build_selected_apps_bar(selected_paths, active_app),
                    {
                        "constraints": {"region": "right", "position": "centre"},
                        "type": "view",
                        "layout": "stack",
                        "components": [
                            script_pill_button(
                                "清空",
                                ["clear-selected-apps", "{var:select_mode}"],
                                background=BG_SUBTLE,
                                tint=TEXT_MUTED,
                                padding=5,
                                radius=7,
                                font_size=11,
                                weight="medium",
                            )
                        ],
                    },
                ],
            },
            {
                "type": "view",
                "layout": "border",
                "spacing": 6,
                "components": [
                    input_box(
                        "keywordField",
                        text=initial_key,
                        placeholder="关键词 (cs/fe) · ⌘K",
                        submit_args=_SAVE_ENTRY_ARGS,
                        padding=7,
                        radius=RADIUS_CONTROL,
                        font_size=12,
                        monospaced=True,
                        constraints={"region": "left", "size": {"width": 135}},
                    ),
                    input_box(
                        "entryNameField",
                        text=initial_name,
                        placeholder="组合名称（多选可填）",
                        submit_args=_SAVE_ENTRY_ARGS,
                        padding=7,
                        radius=RADIUS_CONTROL,
                        font_size=12,
                        constraints={"region": "centre"},
                    ),
                    {
                        "constraints": {"region": "right", "position": "centre"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "horizontal",
                        "spacing": 6,
                        "components": [
                            script_pill_button(
                                "设为终端",
                                ["set-terminal", "{var:selected_apps_json}"],
                                background=BG_SUBTLE,
                                tint=TEXT_BODY,
                                tooltip="将当前单选应用设为 ⌥+回车 默认终端",
                            ),
                            script_pill_button(
                                "保存",
                                _SAVE_ENTRY_ARGS,
                                background=INDIGO,
                                tint=BG_CARD,
                                weight="semibold",
                                shortcut="⌘S",
                            ),
                        ],
                    },
                ],
            },
        ],
    }

    workspaces_card: dict[str, object] = {
        "type": "view",
        "layout": "border",
        "padding": 12,
        "spacing": 8,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "constraints": {"size": {"height": 138}},
        "components": [
            {
                "constraints": {"region": "top"},
                "type": "view",
                "layout": "border",
                "spacing": 8,
                "components": [
                    section_header_left(
                        "工作区目录",
                        "wsCountBadge",
                        len(ws_rows),
                        title_size=13,
                        badge_bg=EMERALD_SOFT,
                        badge_colour=EMERALD_DARK,
                    ),
                    {
                        "constraints": {"region": "right", "position": "centre"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "horizontal",
                        "spacing": 6,
                        "components": [
                            pill_button(
                                "+ 添加目录",
                                background=EMERALD_SOFT,
                                tint=EMERALD_DARK,
                                padding=5,
                                radius=7,
                                font_size=11,
                                weight="semibold",
                                action={
                                    "type": "json",
                                    "src": {
                                        "opendialog": {
                                            "canchoosefiles": False,
                                            "canchoosefolders": True,
                                            "folder": "~",
                                            "prompt": "添加工作区",
                                            "message": "选择要加入 Workspace Manager 的工作区目录",
                                            "setvariable": "picked_ws_folder",
                                            "action": {
                                                "type": "script",
                                                "src": "bridge",
                                                "args": [
                                                    "add-workspace",
                                                    "{var:picked_ws_folder}",
                                                    "{var:ui_workspaces}",
                                                ],
                                            },
                                        }
                                    },
                                },
                            ),
                            script_pill_button(
                                "移除",
                                [
                                    "remove-workspace",
                                    "{value:workspacesList.selected.ws_path}",
                                    "{var:ui_workspaces}",
                                ],
                                background=DANGER_SOFT,
                                tint=DANGER,
                                padding=5,
                                radius=7,
                                font_size=11,
                                weight="medium",
                            ),
                        ],
                    },
                ],
            },
            {
                "constraints": {"region": "centre"},
                "id": "workspacesList",
                "type": "dataview",
                "placeholder": "暂未配置工作区目录，点击右上角「+ 添加目录」",
                "spacing": 2,
                "cell": {
                    "height": 26,
                    "init": {"wsCell.background": None, "wsTitle.colour": TEXT_BODY},
                    "selected": {"wsCell.background": INDIGO_SOFT, "wsTitle.colour": INDIGO_DARK},
                    "root": {
                        "id": "wsCell",
                        "type": "view",
                        "layout": "border",
                        "padding": 4,
                        "spacing": 6,
                        "cornerradius": 6,
                        "components": [
                            {
                                "constraints": {
                                    "region": "left",
                                    "position": "centre",
                                    "size": {"width": 16, "height": 16},
                                },
                                "id": "wsIcon",
                                "type": "imageview",
                                "resize": "fit",
                            },
                            {
                                "constraints": {
                                    "region": "centre",
                                    "position": "centre",
                                    "stretch": "horizontal",
                                },
                                "id": "wsTitle",
                                "type": "label",
                                "colour": TEXT_BODY,
                                "font": {"size": 12, "monospaced": True},
                                "linebreak": "truncatetail",
                            },
                        ],
                    },
                },
                "data": {"type": "basic", "src": ws_rows},
            },
        ],
    }

    return {
        "id": "mainContent",
        "constraints": {"region": "centre"},
        "type": "view",
        "layout": "border",
        "spacing": 12,
        "shortcuts": [
            {
                "shortcut": "⌘F",
                "action": {
                    "type": "json",
                    "src": {"update": {"ids": {"appSearchField": {"focus": True}}}},
                },
            },
            {
                "shortcut": "⌘K",
                "action": {
                    "type": "json",
                    "src": {"update": {"ids": {"keywordField": {"focus": True}}}},
                },
            },
        ],
        "components": [
            left_pane,
            {
                "constraints": {"region": "centre"},
                "type": "view",
                "layout": "border",
                "spacing": 10,
                "components": [
                    installed_card,
                    {
                        "constraints": {"region": "bottom"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "vertical",
                        "spacing": 10,
                        "components": [editor_card, workspaces_card],
                    },
                ],
            },
        ],
    }
