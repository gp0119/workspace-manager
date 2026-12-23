from __future__ import annotations

import os
import subprocess
import sys


def _run_applescript(script: str) -> str:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if result.returncode != 0:
            return ""
        return result.stdout.strip()
    except Exception as exc:
        sys.stderr.write(f"Error running AppleScript: {exc}\n")
        return ""


def normalize_to_directory(path: str) -> str:
    cleaned = path.strip()
    if not cleaned:
        return ""
    expanded = os.path.expanduser(cleaned)
    if os.path.isfile(expanded):
        return os.path.dirname(expanded)
    return expanded.rstrip("/") or "/"


def get_finder_selection() -> str:
    script = """
    tell application "Finder"
        try
            set theItems to selection
            if (count of theItems) > 0 then
                return POSIX path of (item 1 of theItems as alias)
            end if
        end try
    end tell
    return ""
    """
    return normalize_to_directory(_run_applescript(script))


def get_finder_active_window() -> str:
    script = """
    tell application "Finder"
        if (count of windows) > 0 then
            try
                return POSIX path of (target of front window as alias)
            on error
                return ""
            end try
        end if
    end tell
    return ""
    """
    return normalize_to_directory(_run_applescript(script))


def get_finder_folder(mode: str = "smart") -> str:
    if mode == "selection":
        return get_finder_selection()
    if mode == "active":
        return get_finder_active_window()
    # Smart mode: prefer selected item (file -> parent dir), fallback to active Finder window
    selected = get_finder_selection()
    if selected:
        return selected
    return get_finder_active_window()
