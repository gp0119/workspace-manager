from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from dataclasses import asdict, dataclass
from typing import Mapping, Optional, Sequence

from workspace_manager.cache import atomic_write_json, get_data_dir
from workspace_manager.finder import normalize_to_directory
from workspace_manager.opener import app_launch_env


@dataclass
class WorkspaceProfile:
    id: str
    name: str
    app_paths: list[str]
    key: str = ""
    active_app: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "WorkspaceProfile":
        raw_apps = data.get("app_paths", [])
        apps = [str(p).strip() for p in raw_apps if str(p).strip()] if isinstance(raw_apps, list) else []
        return cls(
            id=str(data.get("id", "")).strip(),
            name=str(data.get("name", "")).strip(),
            app_paths=apps,
            key=str(data.get("key", "")).strip(),
            active_app=str(data.get("active_app", "")).strip(),
        )


def get_profiles_path() -> str:
    return os.path.join(get_data_dir(), "profiles.json")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", name.strip().lower()).strip("-")
    return slug or f"profile-{int(time.time())}"


def load_profiles() -> list[WorkspaceProfile]:
    path = get_profiles_path()
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, list):
            return []
        return [
            WorkspaceProfile.from_dict(item)
            for item in raw
            if isinstance(item, dict) and item.get("name") and item.get("app_paths")
        ]
    except Exception:
        return []


def compute_profiles_signature(profiles: Sequence[WorkspaceProfile]) -> str:
    payload = [p.to_dict() for p in profiles]
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]


def save_profiles(profiles: Sequence[WorkspaceProfile]) -> None:
    atomic_write_json(get_profiles_path(), [p.to_dict() for p in profiles])


def resolve_active_app(app_paths: Sequence[str], active_app: str = "") -> str:
    """Resolve the designated foreground app within app_paths, defaulting to the first app."""
    if not app_paths:
        return ""
    if active_app:
        exp_active = os.path.expanduser(active_app.strip())
        real_active = os.path.realpath(exp_active) if exp_active and os.path.exists(exp_active) else exp_active
        for p in app_paths:
            exp = os.path.expanduser(p.strip())
            real = os.path.realpath(exp) if exp and os.path.exists(exp) else exp
            if real == real_active:
                return p
    return app_paths[0]


def upsert_profile(
    name: str,
    app_paths: Sequence[str],
    profile_id: Optional[str] = None,
    keyword: str = "",
    active_app: str = "",
    sync_alfred: bool = True,
) -> tuple[WorkspaceProfile, list[WorkspaceProfile]]:
    cleaned_name = name.strip()
    cleaned_key = keyword.strip()
    deduped_apps: list[str] = []
    seen: set[str] = set()
    for p in app_paths:
        expanded = os.path.expanduser(p.strip())
        if not expanded:
            continue
        real = os.path.realpath(expanded) if os.path.exists(expanded) else expanded
        if real not in seen:
            seen.add(real)
            deduped_apps.append(expanded)

    resolved_active = resolve_active_app(deduped_apps, active_app)
    profiles = load_profiles()
    pid = (profile_id or "").strip() or _slugify(cleaned_name)
    new_profile = WorkspaceProfile(
        id=pid,
        name=cleaned_name,
        app_paths=deduped_apps,
        key=cleaned_key,
        active_app=resolved_active,
    )

    updated: list[WorkspaceProfile] = []
    replaced = False
    for existing in profiles:
        if existing.id == pid or existing.name.lower() == cleaned_name.lower():
            updated.append(new_profile)
            replaced = True
        else:
            if cleaned_key and existing.key == cleaned_key:
                updated.append(
                    WorkspaceProfile(
                        id=existing.id,
                        name=existing.name,
                        app_paths=existing.app_paths,
                        key="",
                        active_app=existing.active_app,
                    )
                )
            else:
                updated.append(existing)
    if not replaced:
        updated.append(new_profile)

    save_profiles(updated)
    if sync_alfred:
        from workspace_manager.store import sync_all_dynamic_keywords

        sync_all_dynamic_keywords()
    return new_profile, updated


def delete_profile(
    profile_id: str,
    sync_alfred: bool = True,
) -> tuple[Optional[WorkspaceProfile], list[WorkspaceProfile]]:
    profiles = load_profiles()
    removed: Optional[WorkspaceProfile] = None
    remaining: list[WorkspaceProfile] = []
    for p in profiles:
        if p.id == profile_id:
            removed = p
        else:
            remaining.append(p)
    if removed is not None:
        save_profiles(remaining)
        if sync_alfred:
            from workspace_manager.store import sync_all_dynamic_keywords

            sync_all_dynamic_keywords()
    return removed, remaining


def launch_profile(
    folder_path: str,
    app_paths: Sequence[str],
    active_app: str = "",
) -> int:
    """Open a folder in all apps of a profile, keeping non-active apps in background (-g)
    and bringing the designated active app to foreground."""
    target_dir = normalize_to_directory(folder_path)
    if not target_dir or not os.path.exists(target_dir):
        return 1

    valid_apps: list[str] = []
    for app_path in app_paths:
        expanded = os.path.expanduser(app_path.strip())
        if expanded and os.path.exists(expanded):
            valid_apps.append(expanded)
    if not valid_apps:
        return 1

    fg_app = resolve_active_app(valid_apps, active_app)
    fg_real = os.path.realpath(fg_app)
    bg_apps = [p for p in valid_apps if os.path.realpath(p) != fg_real]

    # Launch background apps first with -g (do not steal foreground focus)
    env = app_launch_env()
    for app_path in bg_apps:
        subprocess.Popen(
            ["open", "-g", "-a", app_path, target_dir],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )

    # Launch the designated active app last in the foreground
    subprocess.Popen(
        ["open", "-a", fg_app, target_dir],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    return 0
