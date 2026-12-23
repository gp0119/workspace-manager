from __future__ import annotations

from typing import Optional

# --- Palette (aligned slate neutrals + indigo primary + emerald/rose/amber semantic accents) ---
BG_CANVAS = "#F5F6F8"
BG_CARD = "#FFFFFF"
BG_SUBTLE = "#F4F6F9"
BG_INPUT = "#F5F6F8"

TEXT_PRIMARY = "#0F172A"
TEXT_BODY = "#334155"
TEXT_SECONDARY = "#475569"
TEXT_MUTED = "#64748B"
TEXT_FAINT = "#94A3B8"

INDIGO = "#4F46E5"
INDIGO_DARK = "#3730A3"
INDIGO_INK = "#1E1B4B"
INDIGO_SOFT = "#EEF2FF"
INDIGO_MUTED = "#6366F1"
INDIGO_ON_DARK = "#E0E7FF"
INDIGO_ACTIVE_TEXT = "#4338CA"

EMERALD = "#059669"
EMERALD_DARK = "#047857"
EMERALD_INK = "#065F46"
EMERALD_SOFT = "#ECFDF5"

DANGER = "#DC2626"
DANGER_SOFT = "#FEF2F2"

AMBER_SOFT = "#FEFCE8"

# --- Radii ---
RADIUS_CARD = 14
RADIUS_ROW = 9
RADIUS_CONTROL = 8
RADIUS_BADGE = 7

# --- Footer shortcut hints (tab-scoped so inactive shortcuts aren't advertised) ---
SHORTCUT_HINT_APPS = "⌘1/⌘2 切页 · ⌘F 搜索 · ⌘K 关键词 · ⌘N 新建 · ⌘S 保存 · ⌘R 刷新 · ⎋ 关闭"
SHORTCUT_HINT_PROJECTS = "⌘1/⌘2 切页 · ⌘F 搜索 · ⌘S 保存 · ⌘R 刷新 · ⎋ 关闭"


def count_badge(
    badge_id: str,
    count: int,
    *,
    background: str = INDIGO_SOFT,
    colour: str = INDIGO_DARK,
) -> dict[str, object]:
    """Compact pill badge showing item count next to section headings."""
    return {
        "constraints": {"position": "centre"},
        "type": "view",
        "layout": "stack",
        "padding": 4,
        "cornerradius": RADIUS_BADGE,
        "background": background,
        "components": [
            {
                "id": badge_id,
                "constraints": {"position": "centre"},
                "type": "label",
                "text": str(count),
                "colour": colour,
                "font": {"size": 10, "weight": "semibold", "monospaced": True},
            }
        ],
    }


def section_header_left(
    title: str,
    badge_id: str,
    count: int,
    *,
    title_size: int = 14,
    badge_bg: str = INDIGO_SOFT,
    badge_colour: str = INDIGO_DARK,
) -> dict[str, object]:
    """Section heading paired with a live count badge."""
    return {
        "constraints": {"region": "left", "position": "centre"},
        "type": "view",
        "layout": "inline",
        "direction": "horizontal",
        "spacing": 6,
        "components": [
            {
                "constraints": {"position": "centre"},
                "type": "label",
                "text": title,
                "colour": TEXT_PRIMARY,
                "font": {"size": title_size, "weight": "semibold"},
            },
            count_badge(badge_id, count, background=badge_bg, colour=badge_colour),
        ],
    }


def icon_button(
    symbol: str,
    *,
    background: str,
    tint: str,
    tooltip: str,
    action_args: list[str],
    shortcut: Optional[str] = None,
    size: int = 28,
) -> dict[str, object]:
    """Square SF Symbol icon button inside a tinted rounded container."""
    btn: dict[str, object] = {
        "constraints": {"position": "centre"},
        "type": "button",
        "bordered": False,
        "contenttintcolour": tint,
        "image": {"type": "symbol", "src": symbol},
        "tooltip": tooltip,
        "events": [
            {
                "triggers": "actioned",
                "action": {"type": "script", "src": "bridge", "args": action_args},
            }
        ],
    }
    if shortcut:
        btn["shortcut"] = shortcut
    return {
        "constraints": {"size": {"width": size, "height": size}},
        "type": "view",
        "layout": "stack",
        "cornerradius": RADIUS_BADGE,
        "background": background,
        "components": [btn],
    }


def pill_button(
    text: str,
    *,
    background: str,
    tint: str,
    action: dict[str, object],
    padding: int = 6,
    radius: int = RADIUS_CONTROL,
    font_size: int = 12,
    weight: str = "medium",
    shortcut: Optional[str] = None,
    tooltip: Optional[str] = None,
    pill_id: Optional[str] = None,
    btn_id: Optional[str] = None,
) -> dict[str, object]:
    """Rounded flat button wrapper supporting consistent padding and active tinting."""
    btn: dict[str, object] = {
        "constraints": {"position": "centre"},
        "type": "button",
        "text": text,
        "bordered": False,
        "contenttintcolour": tint,
        "font": {"size": font_size, "weight": weight},
        "events": [{"triggers": "actioned", "action": action}],
    }
    if btn_id:
        btn["id"] = btn_id
    if shortcut:
        btn["shortcut"] = shortcut
    if tooltip:
        btn["tooltip"] = tooltip

    pill: dict[str, object] = {
        "type": "view",
        "layout": "stack",
        "padding": padding,
        "cornerradius": radius,
        "background": background,
        "components": [btn],
    }
    if pill_id:
        pill["id"] = pill_id
    return pill


def script_pill_button(
    text: str,
    action_args: list[str],
    *,
    background: str = BG_SUBTLE,
    tint: str = TEXT_BODY,
    padding: int = 6,
    radius: int = RADIUS_CONTROL,
    font_size: int = 12,
    weight: str = "medium",
    shortcut: Optional[str] = None,
    tooltip: Optional[str] = None,
    pill_id: Optional[str] = None,
    btn_id: Optional[str] = None,
) -> dict[str, object]:
    return pill_button(
        text,
        background=background,
        tint=tint,
        action={"type": "script", "src": "bridge", "args": action_args},
        padding=padding,
        radius=radius,
        font_size=font_size,
        weight=weight,
        shortcut=shortcut,
        tooltip=tooltip,
        pill_id=pill_id,
        btn_id=btn_id,
    )


def search_box(
    field_id: str,
    target_list_id: str,
    placeholder: str,
    *,
    padding: int = 6,
    radius: int = RADIUS_CONTROL,
    constraints: Optional[dict[str, object]] = None,
) -> dict[str, object]:
    """Rounded borderless search field with leading magnifying glass symbol."""
    box: dict[str, object] = {
        "type": "view",
        "layout": "border",
        "padding": padding,
        "spacing": 6,
        "cornerradius": radius,
        "background": BG_INPUT,
        "components": [
            {
                "constraints": {
                    "region": "left",
                    "position": "centre",
                    "size": {"width": 13, "height": 13},
                },
                "type": "imageview",
                "resize": "fit",
                "opacity": 0.45,
                "image": {"type": "symbol", "src": "magnifyingglass"},
            },
            {
                "constraints": {
                    "region": "centre",
                    "position": "centre",
                    "stretch": "horizontal",
                },
                "id": field_id,
                "type": "textfield",
                "colour": TEXT_PRIMARY,
                "placeholder": placeholder,
                "placeholdercolour": TEXT_FAINT,
                "bordered": False,
                "background": None,
                "focus": True,
                "focusring": False,
                "textinsets": {"horizontal": 0, "vertical": 0},
                "font": {"size": 12},
                "events": [
                    {
                        "triggers": "changed",
                        "action": {
                            "type": "function",
                            "src": target_list_id,
                            "args": "filterdata",
                        },
                    }
                ],
            },
        ],
    }
    if constraints:
        box["constraints"] = constraints
    return box


def input_box(
    field_id: str,
    *,
    text: str,
    placeholder: str,
    submit_args: list[str],
    padding: int = 8,
    radius: int = RADIUS_ROW,
    font_size: int = 13,
    monospaced: bool = False,
    constraints: Optional[dict[str, object]] = None,
) -> dict[str, object]:
    """Borderless text input wrapped in a soft rounded container."""
    font: dict[str, object] = {"size": font_size}
    if monospaced:
        font["monospaced"] = True
    box: dict[str, object] = {
        "type": "view",
        "layout": "border",
        "padding": padding,
        "cornerradius": radius,
        "background": BG_INPUT,
        "components": [
            {
                "constraints": {
                    "region": "centre",
                    "position": "centre",
                    "stretch": "horizontal",
                },
                "id": field_id,
                "type": "textfield",
                "text": text,
                "colour": TEXT_PRIMARY,
                "placeholder": placeholder,
                "placeholdercolour": TEXT_FAINT,
                "bordered": False,
                "background": None,
                "focusring": False,
                "textinsets": {"horizontal": 2, "vertical": 0},
                "font": font,
                "events": [
                    {
                        "triggers": "actioned",
                        "action": {
                            "type": "script",
                            "src": "bridge",
                            "args": submit_args,
                        },
                    }
                ],
            }
        ],
    }
    if constraints:
        box["constraints"] = constraints
    return box


def tab_style_updates(active_tab: str) -> dict[str, object]:
    def _pill(is_active: bool) -> dict[str, str]:
        return {"background": INDIGO_SOFT if is_active else BG_SUBTLE}

    def _btn(is_active: bool) -> dict[str, str]:
        return {"contenttintcolour": INDIGO_DARK if is_active else TEXT_SECONDARY}

    hint = SHORTCUT_HINT_PROJECTS if active_tab == "projects" else SHORTCUT_HINT_APPS
    return {
        "tabAppsPill": _pill(active_tab == "apps"),
        "tabAppsBtn": _btn(active_tab == "apps"),
        "tabProjectsPill": _pill(active_tab == "projects"),
        "tabProjectsBtn": _btn(active_tab == "projects"),
        "shortcutsHint": {"text": hint},
    }


def mode_style_updates(select_mode: str) -> dict[str, object]:
    is_multi = select_mode == "multi"
    return {
        "modeSinglePill": {"background": BG_SUBTLE if is_multi else INDIGO_SOFT},
        "modeSingleBtn": {"contenttintcolour": TEXT_SECONDARY if is_multi else INDIGO_DARK},
        "modeMultiPill": {"background": INDIGO_SOFT if is_multi else BG_SUBTLE},
        "modeMultiBtn": {"contenttintcolour": INDIGO_DARK if is_multi else TEXT_SECONDARY},
    }
