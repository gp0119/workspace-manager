from __future__ import annotations

import os
import subprocess
import sys

from workspace_manager.finder import normalize_to_directory
from workspace_manager.history import record_project_open


def app_launch_env() -> dict[str, str]:
    """Remove only this workflow's Python paths from the app's environment."""
    env = os.environ.copy()
    src = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    if os.path.basename(src) != "src":
        return env

    venv = os.path.join(os.path.dirname(src), ".venv")
    if env.get("VIRTUAL_ENV") and os.path.realpath(env["VIRTUAL_ENV"]) == venv:
        env.pop("VIRTUAL_ENV")
        env.pop("VIRTUAL_ENV_PROMPT", None)

    for key, excluded in (("PATH", os.path.join(venv, "bin")), ("PYTHONPATH", src)):
        if key not in env:
            continue
        entries = env[key].split(os.pathsep)
        kept = [p for p in entries if not p or os.path.realpath(p) != excluded]
        if kept:
            env[key] = os.pathsep.join(kept)
        else:
            env.pop(key)
    return env


def open_in_app(
    folder_path: str,
    app_path: str = "",
    app_name: str = "",
    app_key: str = "",
    record_history: bool = True,
) -> int:
    target_dir = normalize_to_directory(folder_path)
    if not target_dir or not os.path.exists(target_dir):
        sys.stderr.write(f"Target folder does not exist: {folder_path}\n")
        return 1

    target_app = app_path.strip() or app_name.strip()
    if not target_app:
        sys.stderr.write("No application specified\n")
        return 1

    if record_history and app_path:
        record_project_open(
            folder_path=target_dir,
            app_name=app_name or os.path.basename(app_path).removesuffix(".app"),
            app_path=app_path,
            app_key=app_key,
        )

    result = subprocess.run(
        ["open", "-a", target_app, target_dir],
        check=False,
        env=app_launch_env(),
    )
    return result.returncode
