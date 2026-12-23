from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from typing import Mapping, Optional

from workspace_manager.cache import atomic_write_json, get_cache_dir, get_data_dir

WORKFLOW_BUNDLE_ID = "com.gp.openByAlfred"

SCAN_APP_DIRS = (
    "/Applications",
    "~/Applications",
    "~/Applications/JetBrains Toolbox",
)

EXTRA_BUILTIN_APPS = (
    "/System/Applications/Utilities/Terminal.app",
)

FOLDER_UTIS = frozenset({"public.folder", "public.directory"})
FOLDER_OSTYPES = frozenset({"fold", "****"})

DEV_APP_NAME_HINTS = (
    "code",
    "cursor",
    "windsurf",
    "antigravity",
    "zed",
    "xcode",
    "sublime",
    "idea",
    "webstorm",
    "pycharm",
    "goland",
    "clion",
    "rider",
    "rustrover",
    "phpstorm",
    "datagrip",
    "fleet",
    "android studio",
    "nova",
    "neovide",
    "emacs",
    "macvim",
    "warp",
    "iterm",
    "ghostty",
    "wezterm",
    "kitty",
    "alacritty",
    "terminal",
    "tabby",
    "hyper",
    "fork",
    "tower",
    "sourcetree",
    "gitkraken",
    "gitclient",
    "github desktop",
    "gitup",
    "sublime merge",
    "orca",
    "devtools",
    "开发者工具",
)

NON_PROJECT_APP_NAMES = frozenset({
    "jetbrains toolbox",
    "skim",
    "chatgpt",
    "xcodes",
})


@dataclass
class DynamicAppRecord:
    key: str
    name: str
    path: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "DynamicAppRecord":
        path = str(data.get("path", "")).strip()
        name = str(data.get("name", "")).strip()
        if not name and path:
            base = os.path.basename(path.rstrip("/"))
            name = base[:-4] if base.lower().endswith(".app") else base
        return cls(
            key=str(data.get("key", "")).strip(),
            name=name,
            path=path,
        )


def get_apps_store_path() -> str:
    return os.path.join(get_data_dir(), "apps.json")


def load_dynamic_apps() -> list[DynamicAppRecord]:
    path = get_apps_store_path()
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, list):
            return []
        return [DynamicAppRecord.from_dict(item) for item in raw if isinstance(item, dict) and item.get("path")]
    except Exception:
        return []


def save_dynamic_apps(records: list[DynamicAppRecord]) -> None:
    atomic_write_json(get_apps_store_path(), [r.to_dict() for r in records])


def compute_dynamic_apps_signature(records: list[DynamicAppRecord]) -> str:
    payload = [r.to_dict() for r in records]
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]


def build_dynamic_keywords_value(
    records: list[DynamicAppRecord],
    extra_keywords: Optional[list[str]] = None,
) -> str:
    seen: set[str] = set()
    keywords: list[str] = []
    for r in records:
        kw = r.key.strip()
        if kw and kw not in seen:
            seen.add(kw)
            keywords.append(kw)
    for kw_raw in extra_keywords or []:
        kw = kw_raw.strip()
        if kw and kw not in seen:
            seen.add(kw)
            keywords.append(kw)
    return "||".join(keywords)


def sync_alfred_config_var(var_name: str, value: str) -> bool:
    """Set an Alfred workflow configuration variable via AppleScript."""
    bundle_id = os.getenv("alfred_workflow_bundleid", WORKFLOW_BUNDLE_ID)
    escaped_var = var_name.replace("\\", "\\\\").replace('"', '\\"')
    escaped_val = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped_bid = bundle_id.replace("\\", "\\\\").replace('"', '\\"')

    script = (
        f'tell application id "com.runningwithcrayons.Alfred" '
        f'to set configuration "{escaped_var}" to value "{escaped_val}" '
        f'in workflow "{escaped_bid}"'
    )
    try:
        res = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception as exc:
        sys.stderr.write(f"Failed to sync {var_name} to Alfred: {exc}\n")
        return False


def sync_all_dynamic_keywords(records: Optional[list[DynamicAppRecord]] = None) -> bool:
    """Sync combined dynamic app keywords + workspace profile keywords into Alfred."""
    from workspace_manager.profiles import load_profiles

    app_records = load_dynamic_apps() if records is None else records
    profile_keys = [p.key for p in load_profiles() if p.key]
    return sync_alfred_config_var(
        "dynamic_keywords",
        build_dynamic_keywords_value(app_records, extra_keywords=profile_keys),
    )


def sync_alfred_dynamic_keywords(records: list[DynamicAppRecord]) -> bool:
    """Sync dynamic keywords (apps + profiles) into Alfred via AppleScript."""
    return sync_all_dynamic_keywords(records)


def contract_home_path(path: str) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    prefix = home + os.sep
    if path.startswith(prefix):
        return "~/" + path[len(prefix):]
    return path


def update_workspaces_setting(
    current_workspaces: list[str],
    add_path: Optional[str] = None,
    remove_path: Optional[str] = None,
    sync_alfred: bool = True,
) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    remove_real = os.path.realpath(os.path.expanduser(remove_path)) if remove_path else None

    for ws in current_workspaces:
        expanded = os.path.expanduser(ws.strip())
        if not expanded:
            continue
        real = os.path.realpath(expanded)
        if remove_real and real == remove_real:
            continue
        if real not in seen:
            seen.add(real)
            result.append(expanded)

    if add_path:
        expanded_add = os.path.expanduser(add_path.strip())
        if expanded_add and os.path.isdir(expanded_add):
            real_add = os.path.realpath(expanded_add)
            if real_add not in seen:
                seen.add(real_add)
                result.append(expanded_add)

    if sync_alfred:
        serialized = ",".join(contract_home_path(p) for p in result)
        sync_alfred_config_var("workspace", serialized)
    return result


def upsert_dynamic_app(
    app_path: str,
    keyword: str,
    app_name: Optional[str] = None,
    sync_alfred: bool = True,
) -> tuple[DynamicAppRecord, list[DynamicAppRecord]]:
    expanded = os.path.expanduser(app_path.strip())
    base = os.path.basename(expanded.rstrip("/"))
    resolved_name = (app_name or "").strip() or (base[:-4] if base.lower().endswith(".app") else base)
    cleaned_key = keyword.strip()

    records = load_dynamic_apps()
    norm_target = os.path.realpath(expanded) if os.path.exists(expanded) else expanded

    updated: list[DynamicAppRecord] = []
    replaced = False
    for rec in records:
        norm_existing = os.path.realpath(rec.path) if os.path.exists(rec.path) else rec.path
        if norm_existing == norm_target:
            updated.append(DynamicAppRecord(key=cleaned_key, name=resolved_name, path=expanded))
            replaced = True
        else:
            # Clear keyword from another app if user intentionally reassigned the same keyword
            if cleaned_key and rec.key == cleaned_key:
                updated.append(DynamicAppRecord(key="", name=rec.name, path=rec.path))
            else:
                updated.append(rec)

    new_record = DynamicAppRecord(key=cleaned_key, name=resolved_name, path=expanded)
    if not replaced:
        updated.append(new_record)

    save_dynamic_apps(updated)
    if sync_alfred:
        sync_alfred_dynamic_keywords(updated)
    return new_record, updated


def remove_dynamic_app(
    app_path: str,
    sync_alfred: bool = True,
) -> tuple[Optional[DynamicAppRecord], list[DynamicAppRecord]]:
    expanded = os.path.expanduser(app_path.strip())
    norm_target = os.path.realpath(expanded) if os.path.exists(expanded) else expanded

    records = load_dynamic_apps()
    removed: Optional[DynamicAppRecord] = None
    remaining: list[DynamicAppRecord] = []
    for rec in records:
        norm_existing = os.path.realpath(rec.path) if os.path.exists(rec.path) else rec.path
        if norm_existing == norm_target:
            removed = rec
        else:
            remaining.append(rec)

    if removed is not None:
        save_dynamic_apps(remaining)
        if sync_alfred:
            sync_alfred_dynamic_keywords(remaining)
    return removed, remaining


def _app_declares_folder_support(app_path: str) -> bool:
    plist_path = os.path.join(app_path, "Contents", "Info.plist")
    if not os.path.isfile(plist_path):
        return False
    try:
        import plistlib

        with open(plist_path, "rb") as fh:
            pl = plistlib.load(fh)
    except Exception:
        return False
    for doc in pl.get("CFBundleDocumentTypes", []) or []:
        if not isinstance(doc, dict):
            continue
        utis = set(doc.get("LSItemContentTypes", []) or [])
        ostypes = set(doc.get("CFBundleTypeOSTypes", []) or [])
        if (utis & FOLDER_UTIS) or (ostypes & FOLDER_OSTYPES):
            return True
    return False


def is_folder_capable_app(app_name: str, app_path: str) -> bool:
    lower = app_name.lower()
    if lower in NON_PROJECT_APP_NAMES:
        return False
    if any(hint in lower for hint in DEV_APP_NAME_HINTS):
        return True
    return _app_declares_folder_support(app_path)


INSTALLED_APPS_CACHE_TTL = 300.0


def list_installed_mac_apps(
    folder_capable_only: bool = True,
    force: bool = False,
) -> list[tuple[str, str]]:
    """Discover installed .app bundles on macOS that can open project folders.

    Results are cached briefly in alfred_workflow_cache/installed_apps.json for instant UI loads.
    """
    cache_path = os.path.join(
        get_cache_dir(),
        "installed_apps_folder.json" if folder_capable_only else "installed_apps_all.json",
    )
    if not force and os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if (
                isinstance(payload, dict)
                and (time.time() - float(payload.get("timestamp", 0))) < INSTALLED_APPS_CACHE_TTL
                and isinstance(payload.get("items"), list)
            ):
                cached = [
                    (str(item[0]), str(item[1]))
                    for item in payload["items"]
                    if isinstance(item, list) and len(item) == 2 and os.path.exists(str(item[1]))
                ]
                if cached:
                    return cached
        except Exception:
            pass

    candidates: list[tuple[str, str]] = []
    seen_realpaths: set[str] = set()

    def _add_candidate(name: str, path: str) -> None:
        real = os.path.realpath(path)
        if real in seen_realpaths:
            return
        if folder_capable_only and not is_folder_capable_app(name, path):
            return
        seen_realpaths.add(real)
        candidates.append((name, path))

    for raw_dir in SCAN_APP_DIRS:
        directory = os.path.expanduser(raw_dir)
        if not os.path.isdir(directory):
            continue
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or not entry.name.lower().endswith(".app"):
                continue
            try:
                if not entry.is_dir(follow_symlinks=True):
                    continue
            except OSError:
                continue
            _add_candidate(entry.name[:-4], entry.path)

    for builtin_path in EXTRA_BUILTIN_APPS:
        if os.path.isdir(builtin_path):
            _add_candidate(os.path.basename(builtin_path)[:-4], builtin_path)

    def _sort_key(pair: tuple[str, str]) -> tuple[int, str]:
        lower = pair[0].lower()
        is_primary_dev = any(hint in lower for hint in DEV_APP_NAME_HINTS)
        return (0 if is_primary_dev else 1, lower)

    candidates.sort(key=_sort_key)
    try:
        atomic_write_json(
            cache_path,
            {"timestamp": time.time(), "items": [[n, p] for n, p in candidates]},
        )
    except Exception:
        pass
    return candidates


def suggest_keyword(app_name: str, existing_keywords: set[str]) -> str:
    """Suggest a short 2-3 letter keyword based on app name."""
    words = [w for w in app_name.replace("-", " ").replace("_", " ").split() if w and w[0].isalpha()]
    candidates: list[str] = []
    if len(words) >= 2:
        candidates.append("".join(w[0].lower() for w in words[:2]))
        candidates.append("".join(w[0].lower() for w in words[:3]))
    if words:
        first = "".join(ch.lower() for ch in words[0] if ch.isalpha())
        if len(first) >= 2:
            candidates.append(first[:2])
        if len(first) >= 3:
            candidates.append(first[:3])

    for cand in candidates:
        if cand and cand not in existing_keywords:
            return cand
    return candidates[0] if candidates else ""
