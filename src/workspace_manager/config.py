from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import asdict, dataclass
from typing import Mapping, Optional

from workspace_manager.store import (
    DynamicAppRecord,
    compute_dynamic_apps_signature,
    get_apps_store_path,
    load_dynamic_apps,
    save_dynamic_apps,
    sync_alfred_dynamic_keywords,
)

MAX_LEGACY_SLOTS = 6

TERMINAL_KEYWORDS = (
    "warp",
    "iterm",
    "terminal",
    "ghostty",
    "wezterm",
    "kitty",
    "alacritty",
    "hyper",
    "tabby",
    "rio",
)

COMMON_APP_DIRS = (
    "/Applications",
    "~/Applications",
    "~/Applications/JetBrains Toolbox",
    "/System/Applications",
    "/System/Applications/Utilities",
)

CONFIG_ENV_KEYS = (
    "workspace",
    "exclude",
    "scan_depth",
    "stop_at_git",
    "extra_apps",
    "terminal_app",
    "dynamic_keywords",
    *(f"key{i}" for i in range(1, MAX_LEGACY_SLOTS + 1)),
    *(f"app{i}" for i in range(1, MAX_LEGACY_SLOTS + 1)),
)


@dataclass
class AppConfig:
    key: str
    name: str
    path: str
    is_terminal: bool = False
    is_default: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "AppConfig":
        return cls(
            key=str(data.get("key", "")),
            name=str(data.get("name", "")),
            path=str(data.get("path", "")),
            is_terminal=bool(data.get("is_terminal", False)),
            is_default=bool(data.get("is_default", False)),
        )


@dataclass
class WorkflowConfig:
    workspaces: list[str]
    exclude: list[str]
    scan_depth: int
    stop_at_git: bool
    default_app: Optional[tuple[str, str]]
    dynamic_apps: list[DynamicAppRecord]
    extra_apps: list[tuple[str, str]]
    terminal_app: str
    signature: str


def parse_list_setting(raw: str) -> list[str]:
    if not raw:
        return []
    items: list[str] = []
    for line in raw.replace("\r\n", "\n").split("\n"):
        for part in line.split(","):
            cleaned = part.strip()
            if cleaned:
                items.append(cleaned)
    return items


def expand_path(path: str) -> str:
    return os.path.expanduser(os.path.expandvars(path.strip()))


def parse_extra_apps(raw: str) -> list[tuple[str, str]]:
    """Parse newline-separated extra app definitions."""
    if not raw:
        return []
    results: list[tuple[str, str]] = []
    for raw_line in raw.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key = ""
        app_spec = line
        if "=" in line:
            left, right = line.split("=", 1)
            if left.strip() and right.strip():
                key, app_spec = left.strip(), right.strip()
        elif ":" in line and not line.startswith("/") and not line.startswith("~"):
            left, right = line.split(":", 1)
            if left.strip() and right.strip():
                key, app_spec = left.strip(), right.strip()
        results.append((key, app_spec))
    return results


def is_terminal_app(app_name: str, app_path: str = "") -> bool:
    haystack = f"{app_name} {os.path.basename(app_path)}".lower()
    return any(term in haystack for term in TERMINAL_KEYWORDS)


def extract_app_name(app_spec: str) -> str:
    base = os.path.basename(app_spec.rstrip("/"))
    if base.lower().endswith(".app"):
        return base[:-4]
    return base


def _mdfind_app_path(app_name: str) -> Optional[str]:
    escaped = app_name.replace("\\", "\\\\").replace("'", "\\'")
    query = (
        f"kMDItemContentType == 'com.apple.application-bundle' && "
        f"(kMDItemDisplayName == '{escaped}'c || kMDItemFSName == '{escaped}.app'c)"
    )
    try:
        result = subprocess.run(
            ["mdfind", query],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
    except Exception:
        return None
    candidates = [line.strip() for line in result.stdout.splitlines() if line.strip().endswith(".app")]
    if not candidates:
        return None
    candidates.sort(key=lambda p: (not p.startswith("/Applications/"), len(p)))
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return None


def resolve_app_path(app_spec: str, use_mdfind: bool = True) -> Optional[str]:
    raw = app_spec.strip()
    if not raw:
        return None

    if "/" in raw or raw.startswith("~") or raw.lower().endswith(".app"):
        expanded = expand_path(raw)
        if os.path.exists(expanded):
            return expanded
        name = extract_app_name(expanded if "/" in raw else raw)
    else:
        name = raw

    for directory in COMMON_APP_DIRS:
        candidate = os.path.join(expand_path(directory), f"{name}.app")
        if os.path.exists(candidate):
            return candidate

    if use_mdfind:
        return _mdfind_app_path(name)
    return None


def _maybe_migrate_legacy_slots(source: Mapping[str, str]) -> list[DynamicAppRecord]:
    """One-time migration from legacy key2..6 / app2..6 env vars into apps.json."""
    store_path = get_apps_store_path()
    if os.path.exists(store_path):
        return load_dynamic_apps()

    migrated: list[DynamicAppRecord] = []
    seen_paths: set[str] = set()
    for i in range(2, MAX_LEGACY_SLOTS + 1):
        app_spec = source.get(f"app{i}", "").strip()
        key = source.get(f"key{i}", "").strip()
        if not app_spec:
            continue
        resolved = resolve_app_path(app_spec, use_mdfind=False)
        if not resolved:
            continue
        real = os.path.realpath(resolved)
        if real in seen_paths:
            continue
        seen_paths.add(real)
        migrated.append(DynamicAppRecord(key=key, name=extract_app_name(resolved), path=resolved))

    if migrated:
        save_dynamic_apps(migrated)
        if os.getenv("alfred_workflow_bundleid"):
            sync_alfred_dynamic_keywords(migrated)
    return migrated


def compute_config_signature(
    env: Mapping[str, str],
    dynamic_apps: Optional[list[DynamicAppRecord]] = None,
) -> str:
    payload: dict[str, object] = {k: env.get(k, "") for k in CONFIG_ENV_KEYS}
    if dynamic_apps is not None:
        payload["_dynamic_apps"] = compute_dynamic_apps_signature(dynamic_apps)
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def load_workflow_config(env: Optional[Mapping[str, str]] = None) -> WorkflowConfig:
    source = os.environ if env is None else env

    workspaces = [expand_path(p) for p in parse_list_setting(source.get("workspace", ""))]
    exclude = parse_list_setting(source.get("exclude", ""))

    raw_depth = source.get("scan_depth", "1").strip()
    try:
        scan_depth = max(1, min(5, int(raw_depth)))
    except ValueError:
        scan_depth = 1

    stop_at_git_raw = source.get("stop_at_git", "1").strip().lower()
    stop_at_git = stop_at_git_raw not in ("0", "false", "no", "off")

    key1 = source.get("key1", "").strip()
    app1 = source.get("app1", "").strip()
    default_app = (key1, app1) if app1 else None

    dynamic_apps = _maybe_migrate_legacy_slots(source)
    extra_apps = parse_extra_apps(source.get("extra_apps", ""))
    terminal_app = source.get("terminal_app", "").strip()

    return WorkflowConfig(
        workspaces=workspaces,
        exclude=exclude,
        scan_depth=scan_depth,
        stop_at_git=stop_at_git,
        default_app=default_app,
        dynamic_apps=dynamic_apps,
        extra_apps=extra_apps,
        terminal_app=terminal_app,
        signature=compute_config_signature(source, dynamic_apps),
    )


def resolve_configured_apps(
    cfg: WorkflowConfig,
    use_mdfind: bool = True,
) -> tuple[dict[str, AppConfig], list[AppConfig]]:
    """Return (keyword -> AppConfig mapping, deduplicated ordered list of all installed apps)."""
    key_map: dict[str, AppConfig] = {}
    all_apps: list[AppConfig] = []
    seen_paths: set[str] = set()

    ordered_specs: list[tuple[str, str, bool]] = []
    if cfg.default_app:
        ordered_specs.append((cfg.default_app[0], cfg.default_app[1], True))
    for rec in cfg.dynamic_apps:
        ordered_specs.append((rec.key, rec.path, False))
    for key, app_spec in cfg.extra_apps:
        ordered_specs.append((key, app_spec, False))

    for key, app_spec, is_default in ordered_specs:
        resolved_path = resolve_app_path(app_spec, use_mdfind=use_mdfind)
        if not resolved_path:
            continue
        name = extract_app_name(resolved_path)
        app = AppConfig(
            key=key,
            name=name,
            path=resolved_path,
            is_terminal=is_terminal_app(name, resolved_path),
            is_default=is_default,
        )
        if key:
            key_map[key] = app
        norm_path = os.path.realpath(resolved_path)
        if norm_path not in seen_paths:
            seen_paths.add(norm_path)
            all_apps.append(app)

    return key_map, all_apps


def resolve_terminal_app(
    cfg: WorkflowConfig,
    apps: list[AppConfig],
    use_mdfind: bool = True,
) -> AppConfig:
    if cfg.terminal_app:
        resolved = resolve_app_path(cfg.terminal_app, use_mdfind=use_mdfind)
        if resolved:
            return AppConfig(
                key="terminal",
                name=extract_app_name(resolved),
                path=resolved,
                is_terminal=True,
            )

    for app in apps:
        if app.is_terminal:
            return app

    fallback = "/System/Applications/Utilities/Terminal.app"
    return AppConfig(key="terminal", name="Terminal", path=fallback, is_terminal=True)
