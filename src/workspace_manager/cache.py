from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Optional

DEFAULT_CACHE_TTL = 300  # seconds
REFRESH_COOLDOWN = 10  # seconds between background refresh spawns


def get_cache_dir() -> str:
    cache_dir = os.getenv("alfred_workflow_cache")
    if cache_dir:
        return cache_dir
    return os.path.expanduser("~/Library/Caches/com.gp.openByAlfred")


def get_data_dir() -> str:
    data_dir = os.getenv("alfred_workflow_data")
    if data_dir:
        return data_dir
    return os.path.expanduser("~/Library/Application Support/Alfred/Workflow Data/com.gp.openByAlfred")


def atomic_write_json(path: str, payload: Any) -> None:
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def get_cache_path(cache_name: str) -> str:
    return os.path.join(get_cache_dir(), f"{cache_name}.json")


def load_cache(
    cache_name: str,
    expected_signature: str,
    ttl: int = DEFAULT_CACHE_TTL,
) -> tuple[Optional[Any], bool]:
    """Load cached payload.

    Returns (data, is_fresh). If cache is missing, corrupted, or belongs to a
    different config signature, returns (None, False) so callers refresh synchronously.
    """
    path = get_cache_path(cache_name)
    if not os.path.exists(path):
        return None, False

    try:
        with open(path, "r", encoding="utf-8") as fh:
            envelope = json.load(fh)
    except Exception:
        return None, False

    if not isinstance(envelope, dict):
        return None, False
    if envelope.get("signature") != expected_signature:
        return None, False

    timestamp = float(envelope.get("timestamp", 0))
    is_fresh = (time.time() - timestamp) < ttl
    return envelope.get("data"), is_fresh


def save_cache(cache_name: str, data: Any, signature: str) -> None:
    path = get_cache_path(cache_name)
    try:
        atomic_write_json(
            path,
            {
                "signature": signature,
                "timestamp": time.time(),
                "data": data,
            },
        )
    except Exception as exc:
        sys.stderr.write(f"Error saving {cache_name} cache: {exc}\n")


def should_spawn_refresh(cooldown: int = REFRESH_COOLDOWN) -> bool:
    stamp_path = os.path.join(get_cache_dir(), ".refresh.stamp")
    now = time.time()
    try:
        if os.path.exists(stamp_path):
            mtime = os.path.getmtime(stamp_path)
            if now - mtime < cooldown:
                return False
        os.makedirs(os.path.dirname(stamp_path), exist_ok=True)
        with open(stamp_path, "w", encoding="utf-8") as fh:
            fh.write(str(now))
        return True
    except OSError:
        return False


def spawn_background_refresh() -> None:
    if not should_spawn_refresh():
        return
    env = os.environ.copy()
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    existing_pypath = env.get("PYTHONPATH", "")
    if src_dir not in existing_pypath.split(os.pathsep):
        env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing_pypath}" if existing_pypath else src_dir
    try:
        subprocess.Popen(
            [sys.executable, "-m", "workspace_manager", "refresh"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
    except Exception as exc:
        sys.stderr.write(f"Failed to spawn background refresh: {exc}\n")
