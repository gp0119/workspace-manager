from __future__ import annotations

import json
import os
import time
from typing import Optional

from workspace_manager.cache import atomic_write_json, get_data_dir

MAX_HISTORY_ENTRIES = 500


def get_history_path() -> str:
    return os.path.join(get_data_dir(), "history.json")


def load_history() -> dict[str, dict[str, object]]:
    path = get_history_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_last_app_for_project(
    folder_path: str,
    history: Optional[dict[str, dict[str, object]]] = None,
) -> Optional[dict[str, object]]:
    records = load_history() if history is None else history
    norm = os.path.realpath(folder_path) if os.path.exists(folder_path) else folder_path
    return records.get(norm) or records.get(folder_path)


def record_project_open(
    folder_path: str,
    app_name: str,
    app_path: str,
    app_key: str = "",
) -> None:
    if not folder_path or not app_path:
        return
    records = load_history()
    norm = os.path.realpath(folder_path) if os.path.exists(folder_path) else folder_path
    records[norm] = {
        "app_key": app_key,
        "app_name": app_name,
        "app_path": app_path,
        "last_opened": time.time(),
    }

    if len(records) > MAX_HISTORY_ENTRIES:
        sorted_items = sorted(
            records.items(),
            key=lambda kv: float(kv[1].get("last_opened", 0)),
            reverse=True,
        )[:MAX_HISTORY_ENTRIES]
        records = dict(sorted_items)

    try:
        atomic_write_json(get_history_path(), records)
    except Exception:
        pass
