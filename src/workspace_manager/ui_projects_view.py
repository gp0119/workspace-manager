from __future__ import annotations

import os
from typing import TYPE_CHECKING, Optional, Sequence

from workspace_manager.ui_data import (
    build_project_meta_rows,
    collect_project_folders,
    format_preview_line,
    get_projects_cached,
    pinyin_hint_text,
    project_scopes,
)
from workspace_manager.ui_theme import (
    AMBER_SOFT,
    BG_CARD,
    BG_INPUT,
    BG_SUBTLE,
    DANGER,
    DANGER_SOFT,
    INDIGO,
    INDIGO_ACTIVE_TEXT,
    INDIGO_DARK,
    INDIGO_INK,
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
    script_pill_button,
    search_box,
    section_header_left,
)

if TYPE_CHECKING:
    from workspace_manager.project_meta import ProjectMeta
    from workspace_manager.scanner import Project

QUICK_FILTERS = {
    "__all__": "全部",
    "__pinned__": "★ 置顶",
    "__configured__": "已配置",
    "__ungrouped__": "未分组",
}

ANCHOR_OFFSET = 11
SCOPE_TRIGGER_WIDTH = 352
PRESET_TRIGGER_WIDTH = 150

_SAVE_PROJECT_META_ARGS = [
    "save-project-meta",
    "{var:editing_project_path}",
    "{value:projAliasField.text}",
    "{value:projGroupField.text}",
    "{value:projTagsField.text}",
    "{var:editing_project_pinned}",
    "{var:project_group_filter}",
]


def _menu_event(*args: str, trigger: str = "actioned") -> dict[str, object]:
    return {"triggers": trigger, "action": {"type": "script", "src": "bridge", "args": list(args)}}


def _estimate_menu_text_width(text: str) -> float:
    import unicodedata

    total = 0.0
    for ch in text:
        if ch in (" ", "\u00a0"):
            total += 3.6
        elif ch in ".,:;|!'`ilIjtfr·":
            total += 4.2
        elif unicodedata.east_asian_width(ch) in ("W", "F"):
            total += 12.9
        elif ch.isupper() or ch in "@%&WM":
            total += 8.6
        else:
            total += 7.1
    return total


def apply_menu_min_width(menu: list[dict[str, object]], min_width: int) -> list[dict[str, object]]:
    """Pad the widest text item with em/en spaces so native NSMenu matches trigger width."""
    text_items = [
        item for item in menu if item.get("type") == "text" and isinstance(item.get("text"), str)
    ]
    if not text_items:
        return menu
    has_checked = any(item.get("state") == "on" for item in text_items)
    chrome = 46.0 if has_checked else 32.0
    widest_item = max(text_items, key=lambda item: _estimate_menu_text_width(str(item["text"])))
    widest_text = str(widest_item["text"])
    deficit = (min_width - chrome) - _estimate_menu_text_width(widest_text)
    if deficit <= 3.0:
        return menu
    em = int(deficit // 12.9)
    en = 1 if (deficit - em * 12.9) >= 6.4 else 0
    if em == 0 and en == 0:
        return menu
    # Trailing U+2060 (word joiner, 0pt, non-whitespace) prevents whitespace trimming.
    widest_item["text"] = widest_text + ("\u2003" * em) + ("\u2002" * en) + "\u2060"
    return menu


def _popup_trigger(
    key: str,
    *,
    title: str,
    icon: str,
    width: int,
    height: int,
    menu_arg: str,
    enabled: bool = True,
    active: bool = False,
    tooltip: Optional[str] = None,
    linebreak: str = "truncatetail",
    outer_id: Optional[str] = None,
    outer_region: Optional[str] = None,
) -> dict[str, object]:
    """Rounded pill trigger + bottom 1px transparent anchor for native popupmenu."""
    outer_constraints: dict[str, object] = {
        "size": {"width": width, "height": height + ANCHOR_OFFSET + 1},
    }
    if outer_region:
        outer_constraints["region"] = outer_region
        outer_constraints["position"] = "top"

    trigger: dict[str, object] = {
        "type": "view",
        "layout": "stack",
        "constraints": outer_constraints,
        "components": [
            {
                "id": f"{key}Anchor",
                "type": "view",
                "constraints": {"position": "bottom", "size": {"width": width, "height": 1}},
            },
            {
                "id": f"{key}Pill",
                "type": "view",
                "layout": "stack",
                "background": INDIGO_SOFT if active else BG_INPUT,
                "cornerradius": RADIUS_CONTROL,
                "constraints": {"position": "top", "size": {"width": width, "height": height}},
                "components": [
                    {
                        "type": "view",
                        "layout": "border",
                        "padding": 7,
                        "spacing": 6,
                        "components": [
                            {
                                "type": "imageview",
                                "opacity": (0.7 if active else 0.55) if enabled else 0.3,
                                "image": {"type": "symbol", "src": icon},
                                "constraints": {
                                    "region": "left",
                                    "position": "centre",
                                    "size": {"width": 13, "height": 13},
                                },
                            },
                            {
                                "id": f"{key}Label",
                                "type": "label",
                                "text": title,
                                "linebreak": linebreak,
                                "colour": (
                                    (INDIGO_ACTIVE_TEXT if active else TEXT_BODY)
                                    if enabled
                                    else TEXT_FAINT
                                ),
                                "font": {"size": 12, "weight": "medium"},
                                "constraints": {
                                    "region": "centre",
                                    "position": "centre",
                                    "stretch": "horizontal",
                                },
                            },
                            {
                                "type": "imageview",
                                "opacity": 0.55 if enabled else 0.25,
                                "image": {"type": "symbol", "src": "chevron.down"},
                                "constraints": {
                                    "region": "right",
                                    "position": "centre",
                                    "size": {"width": 10, "height": 10},
                                },
                            },
                        ],
                    },
                    {
                        "id": f"{key}Btn",
                        "type": "button",
                        "bordered": False,
                        "text": "",
                        "tooltip": tooltip if tooltip is not None else title,
                        "enabled": enabled,
                        "events": [_menu_event("menu", key, menu_arg)] if enabled else [],
                    },
                ],
            },
        ],
    }
    if outer_id:
        trigger["id"] = outer_id
    return trigger


def group_presets(groups: Sequence[str]) -> dict[str, dict[str, object]]:
    has_groups = bool(groups)
    button = _popup_trigger(
        "preset",
        title="选择已有分组" if has_groups else "暂无分组",
        icon="tag",
        width=PRESET_TRIGGER_WIDTH,
        height=32,
        menu_arg="{value:projGroupField.text}",
        enabled=has_groups,
        tooltip="选择已有分组" if has_groups else "保存项目分组后可在此快速复用",
        linebreak="truncatetail",
        outer_id="presetButton",
        outer_region="right",
    )
    return {"presetButton": button}


def project_filters(scopes: dict[str, str], selected: str) -> dict[str, dict[str, object]]:
    row_height = 28
    gap = 5
    scope_outer_height = row_height + ANCHOR_OFFSET + 1
    height = row_height + gap + scope_outer_height if scopes else row_height + 8
    buttons = []
    for key, title in QUICK_FILTERS.items():
        active = key == selected
        buttons.append(
            {
                "type": "view",
                "layout": "stack",
                "cornerradius": 7,
                "background": INDIGO if active else BG_INPUT,
                "constraints": {"size": {"width": 85, "height": row_height}},
                "components": [
                    {
                        "type": "button",
                        "text": title,
                        "bordered": False,
                        "font": {"size": 12, "weight": "medium"},
                        "contenttintcolour": BG_CARD if active else TEXT_SECONDARY,
                        "events": [_menu_event("filter-project-group", key)],
                    }
                ],
            }
        )
    parts: list[dict[str, object]] = [
        {
            "type": "view",
            "layout": "inline",
            "direction": "horizontal",
            "constraints": {"size": {"height": row_height}},
            "spacing": 4,
            "components": buttons,
        }
    ]
    if scopes:
        categories = {key: "文件夹" if key.startswith("folder:") else "分组" for key in scopes}
        active_scope = selected in scopes
        title = f"{categories[selected]} · {scopes[selected]}" if active_scope else "文件夹与分组"
        parts.append(
            _popup_trigger(
                "scope",
                title=title,
                icon="folder",
                width=SCOPE_TRIGGER_WIDTH,
                height=row_height,
                menu_arg="{var:project_group_filter}",
                enabled=True,
                active=active_scope,
                tooltip=title,
                linebreak="truncatemiddle",
            )
        )
    root = {
        "id": "projectFilters",
        "type": "view",
        "layout": "inline",
        "constraints": {"region": "top", "size": {"height": height}},
        "direction": "vertical",
        "spacing": gap,
        "components": parts,
    }
    return {"projectFilters": root}


def handle_menu(key: str, selected: str) -> dict[str, object]:
    if key == "preset":
        from workspace_manager.project_meta import list_all_groups

        groups = list_all_groups()
        if not groups:
            return {}
        menu: list[dict[str, object]] = [
            {
                "type": "text",
                "text": group,
                "state": "on" if group == selected else "off",
                "action": {
                    "type": "json",
                    "src": {
                        "update": {
                            "ids": {
                                "projGroupField": {"text": group},
                                "statusLabel": {"text": f"已填入分组「{group}」· 按 ⌘S 保存"},
                            }
                        }
                    },
                },
            }
            for group in groups
        ]
        apply_menu_min_width(menu, PRESET_TRIGGER_WIDTH)
        return {"popupmenu": {"src": "presetAnchor", "menu": menu}}

    if key == "scope":
        from workspace_manager.config import load_workflow_config
        from workspace_manager.project_meta import list_all_groups

        cfg = load_workflow_config()
        projects, _ = get_projects_cached(cfg)
        folders = collect_project_folders(projects, cfg.workspaces)
        groups = list_all_groups()

        menu = []
        for path, display, count in folders:
            item_key = f"folder:{path}"
            menu.append(
                {
                    "type": "text",
                    "text": f"文件夹 · {display}  ({count})",
                    "state": "on" if item_key == selected else "off",
                    "action": {
                        "type": "script",
                        "src": "bridge",
                        "args": ["filter-project-group", item_key],
                    },
                }
            )
        if folders and groups:
            menu.append({"type": "separator"})
        for group in groups:
            item_key = f"group:{group}"
            menu.append(
                {
                    "type": "text",
                    "text": f"分组 · {group}",
                    "state": "on" if selected in (item_key, group) else "off",
                    "action": {
                        "type": "script",
                        "src": "bridge",
                        "args": ["filter-project-group", item_key],
                    },
                }
            )
        if not menu:
            return {}
        apply_menu_min_width(menu, SCOPE_TRIGGER_WIDTH)
        return {"popupmenu": {"src": "scopeAnchor", "menu": menu}}

    return {}


def build_projects_tab_view(
    pairs: Sequence[tuple[Project, ProjectMeta]],
    groups: Sequence[str],
    folders: Sequence[tuple[str, str, int]],
    group_filter: str,
    selected_project: Optional[Project],
    selected_meta: ProjectMeta,
) -> dict[str, object]:
    filters = project_filters(project_scopes(groups, folders), group_filter)
    presets = group_presets(groups)
    sel_path = selected_project.path if selected_project else ""
    sel_name = selected_project.name if selected_project else ""
    sel_display = (
        selected_project.display_path
        if selected_project
        else "暂无项目，请先在「应用与工作区」中添加工作区目录"
    )
    sel_icon = (
        {"type": "fileicon", "src": sel_path, "size": {"width": 32, "height": 32}}
        if sel_path and os.path.exists(sel_path)
        else {"type": "symbol", "src": "folder", "size": {"width": 32, "height": 32}}
    )
    pinyin_hint = pinyin_hint_text(selected_meta.pinyin)

    left_pane: dict[str, object] = {
        "constraints": {"region": "left", "size": {"width": 380}},
        "type": "view",
        "layout": "border",
        "padding": 14,
        "spacing": 8,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "shortcuts": [
            {
                "shortcut": "↑",
                "action": {"type": "function", "src": "projectsList", "args": "selectprevious"},
            },
            {
                "shortcut": "↓",
                "action": {"type": "function", "src": "projectsList", "args": "selectnext"},
            },
        ],
        "components": [
            {
                "constraints": {"region": "top"},
                "type": "view",
                "layout": "inline",
                "direction": "vertical",
                "spacing": 8,
                "components": [
                    {
                        "type": "view",
                        "layout": "border",
                        "spacing": 8,
                        "components": [
                            section_header_left("项目列表", "projectsCountBadge", len(pairs)),
                            {
                                "constraints": {"region": "right", "position": "centre"},
                                "type": "view",
                                "layout": "stack",
                                "components": [
                                    icon_button(
                                        "arrow.clockwise",
                                        background=BG_SUBTLE,
                                        tint=TEXT_SECONDARY,
                                        tooltip="重新扫描项目缓存 (⌘R)",
                                        action_args=["refresh", "projects"],
                                        shortcut="⌘R",
                                    )
                                ],
                            },
                        ],
                    },
                    search_box(
                        "projSearchField",
                        "projectsList",
                        "搜索项目名、别名、分组或拼音 · ⌘F",
                        padding=7,
                        radius=RADIUS_ROW,
                        constraints={"size": {"height": 32}},
                    ),
                ],
            },
            {
                "constraints": {"region": "centre"},
                "type": "view",
                "layout": "border",
                "spacing": 0,
                "components": [
                    filters["projectFilters"],
                    {
                        "constraints": {"region": "centre"},
                        "type": "view",
                        "layout": "stack",
                        "components": [
                            {
                                "id": "projectsList",
                                "type": "dataview",
                                "placeholder": "没有匹配的项目",
                                "spacing": 2,
                                "behaviour": {"selection": {"wrap": "vertical"}},
                                "events": [
                                    {
                                        "triggers": "changed",
                                        "action": {
                                            "type": "script",
                                            "src": "bridge",
                                            "args": [
                                                "select-project-meta",
                                                "{value:self.selected.project_path}",
                                                "{value:self.selected.project_name}",
                                            ],
                                        },
                                    }
                                ],
                                "cell": {
                                    "height": 46,
                                    "init": {
                                        "pmCell.background": None,
                                        "pmTitle.colour": TEXT_PRIMARY,
                                        "pmSub.colour": TEXT_FAINT,
                                        "pmGroup.colour": INDIGO,
                                    },
                                    "selected": {
                                        "pmCell.background": INDIGO_SOFT,
                                        "pmTitle.colour": INDIGO_INK,
                                        "pmSub.colour": INDIGO,
                                        "pmGroup.colour": INDIGO_DARK,
                                    },
                                    "root": {
                                        "id": "pmCell",
                                        "type": "view",
                                        "layout": "border",
                                        "padding": 7,
                                        "spacing": 8,
                                        "cornerradius": RADIUS_ROW,
                                        "components": [
                                            {
                                                "constraints": {
                                                    "region": "left",
                                                    "position": "centre",
                                                    "size": {"width": 24, "height": 24},
                                                },
                                                "id": "pmIcon",
                                                "type": "imageview",
                                                "resize": "fit",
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
                                                        "id": "pmTitle",
                                                        "type": "label",
                                                        "colour": TEXT_PRIMARY,
                                                        "font": {"size": 13, "weight": "semibold"},
                                                        "linebreak": "truncatetail",
                                                    },
                                                    {
                                                        "id": "pmSub",
                                                        "type": "label",
                                                        "colour": TEXT_FAINT,
                                                        "font": {"size": 10},
                                                        "linebreak": "truncatetail",
                                                    },
                                                ],
                                            },
                                            {
                                                "constraints": {
                                                    "region": "right",
                                                    "position": "centre",
                                                },
                                                "id": "pmGroup",
                                                "type": "label",
                                                "colour": INDIGO,
                                                "textalign": "right",
                                                "font": {"size": 11, "weight": "medium"},
                                            },
                                        ],
                                    },
                                },
                                "data": {
                                    "type": "basic",
                                    "filter": {
                                        "type": "basic",
                                        "args": "match",
                                        "match": "{value:projSearchField.text}",
                                        "matchmode": "wordmatchanyorder",
                                    },
                                    "src": build_project_meta_rows(pairs),
                                },
                            }
                        ],
                    },
                ],
            },
        ],
    }

    detail_pane: dict[str, object] = {
        "constraints": {"region": "centre"},
        "type": "view",
        "layout": "border",
        "padding": 16,
        "spacing": 14,
        "cornerradius": RADIUS_CARD,
        "background": BG_CARD,
        "components": [
            {
                "constraints": {"region": "top"},
                "type": "view",
                "layout": "inline",
                "direction": "vertical",
                "spacing": 10,
                "components": [
                    {
                        "type": "view",
                        "layout": "border",
                        "spacing": 10,
                        "components": [
                            {
                                "constraints": {
                                    "region": "left",
                                    "position": "centre",
                                    "size": {"width": 32, "height": 32},
                                },
                                "id": "pmDetailIcon",
                                "type": "imageview",
                                "resize": "fit",
                                "image": sel_icon,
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
                                "spacing": 2,
                                "components": [
                                    {
                                        "id": "pmDetailName",
                                        "type": "label",
                                        "text": sel_name or "未选择项目",
                                        "colour": TEXT_PRIMARY,
                                        "font": {"size": 16, "weight": "semibold"},
                                        "linebreak": "truncatetail",
                                    },
                                    {
                                        "id": "pmDetailPath",
                                        "type": "label",
                                        "text": sel_display,
                                        "colour": TEXT_MUTED,
                                        "font": {"size": 11, "monospaced": True},
                                        "linebreak": "truncatetail",
                                    },
                                ],
                            },
                        ],
                    },
                    {
                        "type": "view",
                        "layout": "stack",
                        "padding": 8,
                        "cornerradius": RADIUS_CONTROL,
                        "background": INDIGO_SOFT,
                        "components": [
                            {
                                "id": "pmPreviewLabel",
                                "type": "label",
                                "text": format_preview_line(sel_name, selected_meta),
                                "colour": INDIGO_DARK,
                                "font": {"size": 12, "weight": "medium"},
                                "linebreak": "truncatetail",
                            }
                        ],
                    },
                ],
            },
            {
                "constraints": {"region": "centre", "position": "top", "stretch": "horizontal"},
                "type": "view",
                "layout": "inline",
                "direction": "vertical",
                "spacing": 12,
                "components": [
                    {
                        "type": "view",
                        "layout": "inline",
                        "direction": "vertical",
                        "spacing": 4,
                        "components": [
                            {
                                "type": "label",
                                "text": "别名",
                                "colour": TEXT_BODY,
                                "font": {"size": 12, "weight": "semibold"},
                            },
                            input_box(
                                "projAliasField",
                                text=selected_meta.alias,
                                placeholder="如：官网重构 H5、商城小程序（留空则只显示目录名）",
                                submit_args=_SAVE_PROJECT_META_ARGS,
                            ),
                        ],
                    },
                    # spacing=0 because presetButton reserves ANCHOR_OFFSET (11px) below its pill.
                    {
                        "type": "view",
                        "layout": "inline",
                        "direction": "vertical",
                        "spacing": 0,
                        "components": [
                            {
                                "type": "view",
                                "layout": "inline",
                                "direction": "vertical",
                                "spacing": 4,
                                "components": [
                                    {
                                        "type": "label",
                                        "text": "分组",
                                        "colour": TEXT_BODY,
                                        "font": {"size": 12, "weight": "semibold"},
                                    },
                                    {
                                        "type": "view",
                                        "layout": "border",
                                        "spacing": 8,
                                        "components": [
                                            input_box(
                                                "projGroupField",
                                                text=selected_meta.group,
                                                placeholder="如：公司前端 / 个人工具 / 学习实验",
                                                submit_args=_SAVE_PROJECT_META_ARGS,
                                                constraints={
                                                    "region": "centre",
                                                    "position": "top",
                                                    "stretch": "horizontal",
                                                },
                                            ),
                                            presets["presetButton"],
                                        ],
                                    },
                                ],
                            },
                            {
                                "type": "view",
                                "layout": "inline",
                                "direction": "vertical",
                                "spacing": 4,
                                "components": [
                                    {
                                        "type": "label",
                                        "text": "搜索标签（可选）",
                                        "colour": TEXT_BODY,
                                        "font": {"size": 12, "weight": "semibold"},
                                    },
                                    input_box(
                                        "projTagsField",
                                        text=selected_meta.tags,
                                        placeholder="如：gw h5 shop（英文输入法快捷检索补充词）",
                                        submit_args=_SAVE_PROJECT_META_ARGS,
                                        monospaced=True,
                                    ),
                                    {
                                        "id": "pinyinPreviewLabel",
                                        "type": "label",
                                        "text": pinyin_hint,
                                        "colour": TEXT_FAINT,
                                        "font": {"size": 11},
                                        "linebreak": "truncatetail",
                                    },
                                ],
                            },
                        ],
                    },
                    {
                        "type": "view",
                        "layout": "stack",
                        "padding": 10,
                        "cornerradius": RADIUS_ROW,
                        "background": AMBER_SOFT,
                        "components": [
                            {
                                "id": "projPinnedChk",
                                "type": "checkbox",
                                "text": "★ 置顶项目（搜索结果优先靠前）",
                                "checked": selected_meta.pinned,
                                "events": [
                                    {
                                        "triggers": "changed",
                                        "action": {
                                            "type": "script",
                                            "src": "bridge",
                                            "args": ["toggle-project-pinned", "{value:self.checked}"],
                                        },
                                    }
                                ],
                            }
                        ],
                    },
                ],
            },
            {
                "constraints": {"region": "bottom"},
                "type": "view",
                "layout": "border",
                "spacing": 8,
                "components": [
                    {
                        "constraints": {"region": "left", "position": "centre"},
                        "type": "view",
                        "layout": "inline",
                        "direction": "horizontal",
                        "spacing": 8,
                        "components": [
                            script_pill_button(
                                "保存",
                                _SAVE_PROJECT_META_ARGS,
                                background=INDIGO,
                                tint=BG_CARD,
                                padding=8,
                                weight="semibold",
                                shortcut="⌘S",
                            ),
                            script_pill_button(
                                "清除",
                                [
                                    "clear-project-meta",
                                    "{var:editing_project_path}",
                                    "{var:project_group_filter}",
                                ],
                                background=DANGER_SOFT,
                                tint=DANGER,
                                padding=8,
                                weight="medium",
                            ),
                        ],
                    }
                ],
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
                    "src": {"update": {"ids": {"projSearchField": {"focus": True}}}},
                },
            }
        ],
        "components": [left_pane, detail_pane],
    }
