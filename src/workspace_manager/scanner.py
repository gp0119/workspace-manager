from __future__ import annotations

import fnmatch
import os
from dataclasses import asdict, dataclass
from typing import Mapping, Sequence


@dataclass
class Project:
    name: str
    path: str
    display_path: str
    workspace: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "Project":
        path = str(data.get("path", ""))
        return cls(
            name=str(data.get("name", os.path.basename(path))),
            path=path,
            display_path=str(data.get("display_path", contract_home(path))),
            workspace=str(data.get("workspace", "")),
        )


def contract_home(path: str) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    prefix = home + os.sep
    if path.startswith(prefix):
        return "~/" + path[len(prefix):]
    return path


def is_excluded(
    entry_name: str,
    rel_path: str,
    full_path: str,
    patterns: Sequence[str],
) -> bool:
    if entry_name.startswith("."):
        return True
    if not patterns:
        return False
    norm_rel = rel_path.replace(os.sep, "/")
    norm_full = full_path.replace(os.sep, "/")
    for raw_pattern in patterns:
        pattern = raw_pattern.strip().strip("/")
        if not pattern:
            continue
        if (
            fnmatch.fnmatch(entry_name, pattern)
            or fnmatch.fnmatch(norm_rel, pattern)
            or fnmatch.fnmatch(norm_full, f"*/{pattern}")
            or fnmatch.fnmatch(norm_full, pattern)
        ):
            return True
    return False


def _has_git_marker(path: str) -> bool:
    return os.path.exists(os.path.join(path, ".git"))


def _scan_dir(
    current_dir: str,
    root_dir: str,
    workspace_name: str,
    exclude: Sequence[str],
    depth: int,
    max_depth: int,
    stop_at_git: bool,
    results: list[Project],
    seen_realpaths: set[str],
) -> bool:
    """Scan subdirectories under current_dir. Returns True if any project was added."""
    try:
        entries = list(os.scandir(current_dir))
    except OSError:
        return False

    added_any = False
    for entry in entries:
        try:
            if not entry.is_dir(follow_symlinks=True):
                continue
        except OSError:
            continue

        rel_path = os.path.relpath(entry.path, root_dir)
        if is_excluded(entry.name, rel_path, entry.path, exclude):
            continue

        def _record(target_path: str, target_name: str) -> None:
            real = os.path.realpath(target_path)
            if real in seen_realpaths:
                return
            seen_realpaths.add(real)
            results.append(
                Project(
                    name=target_name,
                    path=target_path,
                    display_path=contract_home(target_path),
                    workspace=workspace_name,
                )
            )

        if max_depth == 1:
            _record(entry.path, entry.name)
            added_any = True
            continue

        if stop_at_git and _has_git_marker(entry.path):
            _record(entry.path, entry.name)
            added_any = True
            continue

        if depth < max_depth:
            child_added = _scan_dir(
                current_dir=entry.path,
                root_dir=root_dir,
                workspace_name=workspace_name,
                exclude=exclude,
                depth=depth + 1,
                max_depth=max_depth,
                stop_at_git=stop_at_git,
                results=results,
                seen_realpaths=seen_realpaths,
            )
            if child_added:
                added_any = True
                if not stop_at_git:
                    _record(entry.path, entry.name)
            else:
                # Non-git folder or leaf directory: keep it visible
                _record(entry.path, entry.name)
                added_any = True
        else:
            _record(entry.path, entry.name)
            added_any = True

    return added_any


def scan_projects(
    workspaces: Sequence[str],
    exclude: Sequence[str] = (),
    max_depth: int = 1,
    stop_at_git: bool = True,
) -> list[Project]:
    projects: list[Project] = []
    seen_realpaths: set[str] = set()

    for ws_path in workspaces:
        if not ws_path or not os.path.isdir(ws_path):
            continue
        workspace_name = os.path.basename(ws_path.rstrip(os.sep)) or ws_path
        _scan_dir(
            current_dir=ws_path,
            root_dir=ws_path,
            workspace_name=workspace_name,
            exclude=exclude,
            depth=1,
            max_depth=max_depth,
            stop_at_git=stop_at_git,
            results=projects,
            seen_realpaths=seen_realpaths,
        )

    projects.sort(key=lambda p: (p.name.lower(), p.display_path.lower()))
    return projects
