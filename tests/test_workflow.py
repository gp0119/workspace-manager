from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from workspace_manager import (
    alfred,
    cache,
    cli,
    config,
    finder,
    history,
    opener,
    profiles,
    project_meta,
    scanner,
    store,
    ui_manager,
)


def _make_fake_app(base: Path, name: str) -> Path:
    app = base / f"{name}.app"
    app.mkdir(parents=True, exist_ok=True)
    return app


def test_parse_list_and_extra_apps() -> None:
    assert config.parse_list_setting(" ~/a , ~/b \n ~/c ") == ["~/a", "~/b", "~/c"]
    extra = """
    # comment
    zed=/Applications/Zed.app
    gh: /Applications/Ghostty.app
    /Applications/Sublime Text.app
    Cursor
    """
    assert config.parse_extra_apps(extra) == [
        ("zed", "/Applications/Zed.app"),
        ("gh", "/Applications/Ghostty.app"),
        ("", "/Applications/Sublime Text.app"),
        ("", "Cursor"),
    ]


def test_config_signature_changes_on_edit() -> None:
    base = {"workspace": "~/work", "key1": "vs", "app1": "/Applications/VSCode.app"}
    sig1 = config.compute_config_signature(base)
    sig2 = config.compute_config_signature({**base, "exclude": "tmp"})
    sig3 = config.compute_config_signature({**base, "extra_apps": "zed=/Applications/Zed.app"})
    assert sig1 != sig2
    assert sig1 != sig3


def test_scanner_depth_git_and_exclude(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / ".hidden").mkdir(parents=True)
    (ws / "not_a_dir.txt").write_text("hi", encoding="utf-8")
    (ws / "Bob's Project").mkdir(parents=True)
    (ws / "skip_me").mkdir(parents=True)
    (ws / "org" / "repo-a" / ".git").mkdir(parents=True)
    (ws / "org" / "repo-a" / "subpkg").mkdir(parents=True)
    (ws / "org" / "archive").mkdir(parents=True)

    # Depth 1
    depth1 = scanner.scan_projects(
        [str(ws), str(tmp_path / "does-not-exist")],
        exclude=["skip_me"],
        max_depth=1,
    )
    names_d1 = [p.name for p in depth1]
    assert names_d1 == ["Bob's Project", "org"]

    # Depth 2 with git boundary + relative exclude
    depth2 = scanner.scan_projects(
        [str(ws)],
        exclude=["skip_me", "org/archive"],
        max_depth=2,
        stop_at_git=True,
    )
    names_d2 = [p.name for p in depth2]
    assert "Bob's Project" in names_d2
    assert "repo-a" in names_d2
    assert "subpkg" not in names_d2
    assert "archive" not in names_d2
    assert "org" not in names_d2


def test_cache_signature_invalidation_and_ttl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path))
    cache.save_cache("projects", [{"name": "demo"}], "sig-a")

    data, fresh = cache.load_cache("projects", "sig-a", ttl=60)
    assert data == [{"name": "demo"}]
    assert fresh is True

    # Config changed -> immediate invalidation
    data_mismatch, fresh_mismatch = cache.load_cache("projects", "sig-b", ttl=60)
    assert data_mismatch is None
    assert fresh_mismatch is False

    # Expired TTL -> returns stale data with fresh=False
    cache_file = Path(cache.get_cache_path("projects"))
    raw = json.loads(cache_file.read_text(encoding="utf-8"))
    raw["timestamp"] = time.time() - 500
    cache_file.write_text(json.dumps(raw), encoding="utf-8")

    stale_data, is_fresh = cache.load_cache("projects", "sig-a", ttl=60)
    assert stale_data == [{"name": "demo"}]
    assert is_fresh is False


def test_unified_projects_remembers_last_app_and_uses_fileicon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    apps_dir = tmp_path / "Apps"
    vscode = _make_fake_app(apps_dir, "Visual Studio Code")
    cursor = _make_fake_app(apps_dir, "Cursor")
    warp = _make_fake_app(apps_dir, "Warp")

    proj_dir = tmp_path / "ws" / "my app"
    proj_dir.mkdir(parents=True)

    history.record_project_open(str(proj_dir), "Cursor", str(cursor), "cs")

    apps = [
        config.AppConfig(key="vs", name="Visual Studio Code", path=str(vscode)),
        config.AppConfig(key="cs", name="Cursor", path=str(cursor)),
        config.AppConfig(key="wa", name="Warp", path=str(warp), is_terminal=True),
    ]
    projects = [scanner.Project(name="my app", path=str(proj_dir), display_path="~/ws/my app", workspace="ws")]

    items = alfred.build_unified_project_items(
        projects=projects,
        apps=apps,
        history=history.load_history(),
        terminal_app=apps[2],
    )
    assert len(items) == 1
    item = items[0]
    assert item["icon"] == {"type": "fileicon", "path": str(cursor)}
    assert "使用 Cursor 打开（上次使用）" in str(item["subtitle"])
    assert item["variables"]["app_path"] == str(cursor)
    assert item["mods"]["cmd"]["variables"]["action"] == "choose_app"
    assert item["mods"]["alt"]["variables"]["app_path"] == str(warp)


@pytest.mark.parametrize("command, keyword", [("list", "vs"), ("list", "fe"), ("projects", "p")])
def test_project_search_priority(
    command: str,
    keyword: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ws = tmp_path / "work"
    for name in (
        "Taby", "Tampermonkey", "factory", "guangcheng", "warehouse",
        "beta", "a-group", "a-label", "z-pin", "other",
    ):
        (ws / name).mkdir(parents=True)
    app = _make_fake_app(tmp_path, "Code")
    monkeypatch.setenv("workspace", str(ws))
    monkeypatch.setenv("key1", "vs")
    monkeypatch.setenv("app1", str(app))
    monkeypatch.setenv("alfred_workflow_keyword", keyword)
    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    profiles.save_profiles([profiles.WorkspaceProfile("combo", "开发", [str(app)], key="fe")])
    for name, alias in [
        ("factory", "太乙后台"), ("guangcheng", "广成后台"),
        ("warehouse", "云仓后台"), ("a-group", "业务"),
    ]:
        project_meta.upsert_project_meta(str(ws / name), alias=alias, group="后台")
    project_meta.upsert_project_meta(str(ws / "a-label"), tags="target")
    project_meta.upsert_project_meta(str(ws / "z-pin"), tags="target", pinned=True)
    project_meta.upsert_project_meta(str(ws / "other"), pinned=True)

    def search(query: str) -> list[str]:
        assert cli.main([command, "--", query]) == 0
        items = json.loads(capsys.readouterr().out)["items"]
        assert all("uid" not in item for item in items)
        return [Path(item["arg"]).name for item in items]

    assert search(" Ta ") == [
        "z-pin", "Taby", "Tampermonkey", "factory", "guangcheng", "warehouse",
        "beta", "a-group", "a-label",
    ]
    assert search("#后台 work 广成") == ["guangcheng"]
    assert search("work ta") == search("ta work")
    assert search("work ta missing") == []
    assert search("  ")[:2] == ["other", "z-pin"]


def test_error_items_are_invalid() -> None:
    empty_projects = alfred.build_keyword_project_items(
        [],
        config.AppConfig(key="vs", name="VS Code", path="/Applications/VSCode.app"),
        config.AppConfig(key="term", name="Terminal", path="/System/Applications/Utilities/Terminal.app"),
    )
    assert empty_projects[0]["valid"] is False

    empty_apps = alfred.build_app_picker_items([], "/tmp")
    assert empty_apps[0]["valid"] is False


def test_opener_handles_spaces_and_records_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    folder = tmp_path / "My Project 'Quoted'"
    folder.mkdir()
    app = _make_fake_app(tmp_path / "Apps", "Visual Studio Code")

    fake_proc = MagicMock(returncode=0)
    with patch("subprocess.run", return_value=fake_proc) as mock_run:
        rc = opener.open_in_app(str(folder), str(app), "Visual Studio Code", "vs")

    assert rc == 0
    mock_run.assert_called_once_with(
        ["open", "-a", str(app), str(folder)], check=False, env=opener.app_launch_env()
    )
    last = history.get_last_app_for_project(str(folder))
    assert last is not None
    assert last["app_path"] == str(app)


def test_normalize_file_to_parent_directory(tmp_path: Path) -> None:
    f = tmp_path / "demo" / "README.md"
    f.parent.mkdir()
    f.write_text("hello", encoding="utf-8")
    assert finder.normalize_to_directory(str(f)) == str(f.parent)


def test_cli_end_to_end(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ws = tmp_path / "workspace"
    (ws / "alpha").mkdir(parents=True)
    (ws / "beta project").mkdir(parents=True)
    apps_dir = tmp_path / "Apps"
    vscode = _make_fake_app(apps_dir, "Visual Studio Code")
    warp = _make_fake_app(apps_dir, "Warp")

    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    monkeypatch.setenv("workspace", str(ws))
    monkeypatch.setenv("key1", "vs")
    monkeypatch.setenv("app1", str(vscode))
    monkeypatch.setenv("extra_apps", f"wa={warp}")
    monkeypatch.setenv("alfred_workflow_keyword", "vs")

    assert cli.main(["list"]) == 0
    out = json.loads(capsys.readouterr().out)
    titles = [item["title"] for item in out["items"]]
    assert titles == ["alpha", "beta project"]
    assert out["items"][0]["icon"] == {"type": "fileicon", "path": str(vscode)}

    assert cli.main(["projects"]) == 0
    out_p = json.loads(capsys.readouterr().out)
    assert len(out_p["items"]) == 2

    assert cli.main(["choose-app", str(ws / "alpha")]) == 0
    out_apps = json.loads(capsys.readouterr().out)
    assert [i["variables"]["app_name"] for i in out_apps["items"]] == ["Visual Studio Code", "Warp"]
    assert out_apps["items"][1]["match"] == "wa Warp"

    assert cli.main(["refresh"]) == 0
    assert "已刷新 2 个项目、2 个应用" in capsys.readouterr().out


def test_dynamic_apps_crud_and_cli_flow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ws = tmp_path / "workspace"
    (ws / "demo").mkdir(parents=True)
    apps_dir = tmp_path / "Apps"
    vscode = _make_fake_app(apps_dir, "Visual Studio Code")
    cursor = _make_fake_app(apps_dir, "Cursor")
    warp = _make_fake_app(apps_dir, "Warp")

    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    monkeypatch.setenv("workspace", str(ws))
    monkeypatch.setenv("key1", "vs")
    monkeypatch.setenv("app1", str(vscode))

    # Initially only default app (vs) + add button
    assert cli.main(["manage-apps"]) == 0
    manage_out = json.loads(capsys.readouterr().out)["items"]
    assert manage_out[0]["variables"]["action"] == "pick_new_app"
    assert len(manage_out) == 2

    # Save Cursor with keyword cs
    assert cli.main(["save-app", "--app-path", str(cursor), "--keyword", "cs", "--no-sync"]) == 0
    assert "已保存：cs → Cursor" in capsys.readouterr().out

    # Save Warp with keyword wa
    assert cli.main(["save-app", "--app-path", str(warp), "--keyword", "wa", "--no-sync"]) == 0
    assert "已保存：wa → Warp" in capsys.readouterr().out

    records = store.load_dynamic_apps()
    assert store.build_dynamic_keywords_value(records) == "cs||wa"

    # Prompt keyword warns on conflict
    monkeypatch.setenv("pending_app_path", str(warp))
    monkeypatch.setenv("pending_app_name", "Warp")
    assert cli.main(["prompt-keyword", "cs"]) == 0
    prompt_out = json.loads(capsys.readouterr().out)["items"]
    assert "原属于 Cursor" in prompt_out[0]["subtitle"]

    # List projects with dynamic keyword 'cs'
    monkeypatch.setenv("alfred_workflow_keyword", "cs")
    assert cli.main(["list"]) == 0
    list_out = json.loads(capsys.readouterr().out)["items"]
    assert list_out[0]["title"] == "demo"
    assert list_out[0]["variables"]["app_path"] == str(cursor)

    # Remove Cursor
    assert cli.main(["remove-app", "--app-path", str(cursor), "--no-sync"]) == 0
    assert "已移除：Cursor" in capsys.readouterr().out
    assert store.build_dynamic_keywords_value(store.load_dynamic_apps()) == "wa"


def test_suggest_keyword() -> None:
    assert store.suggest_keyword("Visual Studio Code", set()) == "vs"
    assert store.suggest_keyword("Visual Studio Code", {"vs"}) == "vsc"
    assert store.suggest_keyword("Cursor", set()) == "cu"
    assert store.suggest_keyword("Cursor", {"cu"}) == "cur"


def test_ui_manager_tabs_and_profile_shortcuts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = tmp_path / "work"
    (ws / "proj-a").mkdir(parents=True)
    (ws / "proj-b").mkdir(parents=True)
    apps_dir = tmp_path / "Apps"
    vscode = _make_fake_app(apps_dir, "Visual Studio Code")
    warp = _make_fake_app(apps_dir, "Warp")

    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    monkeypatch.setenv("workspace", str(ws))
    monkeypatch.setenv("key1", "vs")
    monkeypatch.setenv("app1", str(vscode))

    with patch("workspace_manager.store.sync_alfred_config_var", return_value=True) as mock_sync:
        init_res = ui_manager.handle_action(["init", "apps"])
        assert init_res["variables"]["active_tab"] == "apps"
        assert init_res["variables"]["select_mode"] == "single"
        assert "mainContent" in init_res["replace"]["ids"]

        # Single-select Warp and save as single-app entry ('wa')
        pick_single = ui_manager.handle_action(
            ["pick-installed", str(warp), "Warp", "single", "[]", "new", ""]
        )
        assert json.loads(pick_single["variables"]["selected_apps_json"]) == [str(warp)]
        bar = pick_single["replace"]["ids"]["selectedAppsBar"]
        assert bar["constraints"] == {"region": "centre", "position": "left"}
        save_res = ui_manager.handle_action(
            ["save-entry", json.dumps([str(warp)]), "wa", "", "app", str(warp), "0"]
        )
        assert "wa → Warp" in save_res["update"]["ids"]["statusLabel"]["text"]
        assert len(save_res["update"]["ids"]["configuredEntries"]["data"]["src"]) == 2

        # Switch to multi-select mode in the SAME Tab 1, pick VS Code + Warp, save as combo ('fe')
        mode_res = ui_manager.handle_action(
            ["set-select-mode", "multi", json.dumps([str(vscode)]), "app", str(vscode)]
        )
        assert mode_res["variables"]["select_mode"] == "multi"
        assert "installedApps" not in mode_res["update"]["ids"]
        assert "selectedAppsBar" in mode_res["replace"]["ids"]

        pick_multi = ui_manager.handle_action(
            ["pick-installed", str(warp), "Warp", "multi", json.dumps([str(vscode)]), "app", str(vscode)]
        )
        assert "installedApps" not in pick_multi["update"]["ids"]
        picked_paths = json.loads(pick_multi["variables"]["selected_apps_json"])
        assert picked_paths == [str(vscode), str(warp)]

        # ensure-installed is idempotent (double-click doesn't accidentally uncheck)
        ensure_noop = ui_manager.handle_action(
            ["ensure-installed", str(warp), "Warp", "multi", json.dumps(picked_paths), "new", ""]
        )
        assert ensure_noop == {}

        # Chip removal works in 1 click without touching installedApps
        removed_chip = ui_manager.handle_action(
            ["remove-selected-app", str(warp), "multi", json.dumps(picked_paths), "new", ""]
        )
        assert json.loads(removed_chip["variables"]["selected_apps_json"]) == [str(vscode)]
        assert "installedApps" not in removed_chip["update"]["ids"]

        # Keyword conflict with existing 'wa' is caught cleanly
        conflict_res = ui_manager.handle_action(
            ["save-entry", json.dumps(picked_paths), "wa", "全栈开发", "new", "", "0"]
        )
        assert "已被" in conflict_res["update"]["ids"]["statusLabel"]["text"]

        # Designate Warp as the final foreground (Active) app in the combo
        chips = pick_multi["replace"]["ids"]["selectedAppsBar"]["components"]
        for index, path in enumerate(picked_paths):
            target, remove = chips[index]["components"]
            assert target["layout"] == "stack"
            action = target["components"][-1]["events"][0]["action"]
            assert action["type"] == "json"
            assert action["src"]["variables"] == {"active_app_path": path}
            updates = action["src"]["update"]["ids"]
            assert updates[f"chipName{index}"]["text"].startswith("★")
            assert not updates[f"chipName{1-index}"]["text"].startswith("★")
            assert remove["events"][0]["action"]["args"][:2] == ["remove-selected-app", path]

        # Save multi-app combo with shortcut keyword 'fe' and active_app=Warp
        prof_save = ui_manager.handle_action(
            ["save-entry", json.dumps(picked_paths), "fe", "全栈开发", "new", "", "0", str(warp)]
        )
        assert "全栈开发" in prof_save["update"]["ids"]["statusLabel"]["text"]
        assert "fe" in prof_save["update"]["ids"]["statusLabel"]["text"]
        assert "Warp" in prof_save["update"]["ids"]["statusLabel"]["text"]
        rows = prof_save["update"]["ids"]["configuredEntries"]["data"]["src"]
        assert len(rows) == 3
        assert rows[0]["cfgIcon.image"]["src"] == str(vscode)
        assert rows[0]["cfgFront.image"] is None
        assert rows[-1]["cfgBack.image"]["src"] == str(vscode)
        assert rows[-1]["cfgFront.image"]["src"] == str(warp)
        assert rows[-1]["cfgIcon.image"] is None
        mock_sync.assert_called_with("dynamic_keywords", "wa||fe")

        # Selecting saved combo from left list switches back to multi mode with active_app restored
        sel_combo = ui_manager.handle_action(
            ["select-entry", "profile", prof_save["variables"]["editing_entry_id"]]
        )
        assert sel_combo["variables"]["select_mode"] == "multi"
        assert sel_combo["variables"]["active_app_path"] == str(warp)
        assert len(json.loads(sel_combo["variables"]["selected_apps_json"])) == 2

    assert len(profiles.load_profiles()) == 1
    assert profiles.load_profiles()[0].key == "fe"
    assert profiles.load_profiles()[0].active_app == str(warp)

    # Triggering Alfred with profile keyword 'fe' lists projects bound to that profile
    monkeypatch.setenv("alfred_workflow_keyword", "fe")
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert cli.main(["list"]) == 0
    fe_items = json.loads(buf.getvalue())["items"]
    assert len(fe_items) == 2
    assert "组合启动：全栈开发" in fe_items[0]["subtitle"]
    assert fe_items[0]["variables"]["profile_id"] == profiles.load_profiles()[0].id

    # Fast Script Filter choose-app also includes saved profile
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        assert cli.main(["choose-app", str(ws / "proj-a")]) == 0
    picker_items = json.loads(buf2.getvalue())["items"]
    assert any("全栈开发（组合）" in str(i["title"]) for i in picker_items)

    # Launching via cli.main(["open"]) opens background apps with -g first, then active app in foreground
    monkeypatch.setenv("folder_path", str(ws / "proj-a"))
    monkeypatch.setenv("profile_id", profiles.load_profiles()[0].id)
    root = Path(opener.__file__).resolve().parents[2]
    monkeypatch.setenv("VIRTUAL_ENV", str(root / ".venv"))
    monkeypatch.setenv("VIRTUAL_ENV_PROMPT", ".venv")
    monkeypatch.setenv("PATH", f"{root}/.venv/bin:/usr/bin:{root}/.venv/bin/")
    monkeypatch.setenv("PYTHONPATH", str(root / "src"))
    with patch("subprocess.Popen") as mock_popen:
        assert cli.main(["open"]) == 0
        assert mock_popen.call_count == 2
        for call in mock_popen.call_args_list:
            env = call.kwargs["env"]
            assert "VIRTUAL_ENV" not in env
            assert "VIRTUAL_ENV_PROMPT" not in env
            assert "PYTHONPATH" not in env
            assert env["PATH"] == "/usr/bin"
        assert os.environ["VIRTUAL_ENV"] == str(root / ".venv")
        first_cmd = mock_popen.call_args_list[0].args[0]
        second_cmd = mock_popen.call_args_list[1].args[0]
        assert first_cmd[:3] == ["open", "-g", "-a"]
        assert first_cmd[3] == str(vscode)
        assert second_cmd[:2] == ["open", "-a"]
        assert second_cmd[2] == str(warp)


def test_folder_capable_app_filtering(tmp_path: Path) -> None:
    import plistlib

    # App declaring public.folder in Info.plist -> included
    folder_app = tmp_path / "CustomEditor.app"
    (folder_app / "Contents").mkdir(parents=True)
    with open(folder_app / "Contents" / "Info.plist", "wb") as fh:
        plistlib.dump(
            {"CFBundleDocumentTypes": [{"LSItemContentTypes": ["public.folder"]}]},
            fh,
        )
    assert store.is_folder_capable_app("CustomEditor", str(folder_app)) is True

    # App without folder support -> excluded
    calc_app = tmp_path / "Calculator.app"
    (calc_app / "Contents").mkdir(parents=True)
    with open(calc_app / "Contents" / "Info.plist", "wb") as fh:
        plistlib.dump({"CFBundleDocumentTypes": []}, fh)
    assert store.is_folder_capable_app("Calculator", str(calc_app)) is False

    # Known non-project dev utility -> excluded
    assert store.is_folder_capable_app("Xcodes", str(tmp_path / "Xcodes.app")) is False
    assert store.is_folder_capable_app("Cursor", str(tmp_path / "Cursor.app")) is True



def _trigger_parts(control: dict[str, object], key: str, width: int, pill_height: int):
    assert control["type"] == "view"
    assert control["layout"] == "stack"
    assert control["constraints"]["size"] == {"width": width, "height": pill_height + ui_manager._ANCHOR_OFFSET + 1}
    anchor, pill = control["components"]
    assert anchor == {
        "id": f"{key}Anchor",
        "type": "view",
        "constraints": {"position": "bottom", "size": {"width": width, "height": 1}},
    }
    assert pill["id"] == f"{key}Pill"
    assert pill["layout"] == "stack"
    assert pill["cornerradius"] == 8
    assert pill["constraints"] == {"position": "top", "size": {"width": width, "height": pill_height}}
    inner, button = pill["components"]
    assert inner["layout"] == "border"
    icon, label, chevron = inner["components"]
    assert label["id"] == f"{key}Label"
    assert chevron["image"] == {"type": "symbol", "src": "chevron.down"}
    assert chevron["constraints"]["size"] == {"width": 10, "height": 10}
    assert button["id"] == f"{key}Btn"
    assert button["type"] == "button"
    assert button["bordered"] is False
    return anchor, pill, label, chevron, button


def test_project_meta_pinyin_style_b_pinning_and_ui_tab(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = tmp_path / "work"
    ws2 = tmp_path / "side"
    p1 = ws / "z-repo"
    p2 = ws / "a-repo"
    p3 = ws2 / "b-repo"
    p1.mkdir(parents=True)
    p2.mkdir(parents=True)
    p3.mkdir(parents=True)
    apps_dir = tmp_path / "Apps"
    vscode = _make_fake_app(apps_dir, "Visual Studio Code")

    monkeypatch.setenv("alfred_workflow_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("alfred_workflow_data", str(tmp_path / "data"))
    monkeypatch.setenv("workspace", f"{ws},{ws2}")
    monkeypatch.setenv("key1", "vs")
    monkeypatch.setenv("app1", str(vscode))

    # Switch to projects tab & save meta for z-repo (pinned + Chinese alias/group + tags)
    tab_res = ui_manager.handle_action(["switch-tab", "projects"])
    assert tab_res["variables"]["active_tab"] == "projects"
    assert '"type": "picker"' not in json.dumps(tab_res)

    root = json.loads((Path(ui_manager.__file__).parents[2] / "manager.alfredui/ui.json").read_text())["window"]["root"]
    assert root["layout"] == "border"
    assert all(c.get("id") not in ("scopeOverlay", "presetOverlay") for c in root["components"])

    # Empty preset menu returns {} before any group exists
    assert ui_manager.handle_action(["menu", "preset", ""]) == {}

    save_res = ui_manager.handle_action(
        ["save-project-meta", str(p1), "官网重构 H5", "公司前端", "gw", "1", "__all__"]
    )
    assert "z-repo" in save_res["update"]["ids"]["statusLabel"]["text"]
    filters = save_res["replace"]["ids"]["projectFilters"]["components"]
    assert len(filters) == 2
    buttons = filters[0]["components"]
    assert [b["components"][0]["text"] for b in buttons] == ["全部", "★ 置顶", "已配置", "未分组"]

    _, scope_pill, scope_label, scope_chevron, scope_btn = _trigger_parts(filters[1], "scope", 352, 28)
    assert scope_pill["background"] == "#F5F6F8"
    assert scope_label["text"] == "文件夹与分组"
    assert scope_chevron["opacity"] == 0.55
    assert scope_btn["enabled"] is True
    assert scope_btn["events"][0]["action"]["args"] == ["menu", "scope", "{var:project_group_filter}"]

    scope_menu_res = ui_manager.handle_action(["menu", "scope", "__all__"])
    assert set(scope_menu_res) == {"popupmenu"}
    assert scope_menu_res["popupmenu"]["src"] == "scopeAnchor"
    scope_items = scope_menu_res["popupmenu"]["menu"]
    assert [i["type"] for i in scope_items] == ["text", "text", "separator", "text"]
    assert all(i["state"] == "off" for i in scope_items if i["type"] == "text")
    scope_action_keys = [i["action"]["args"][1] for i in scope_items if i["type"] == "text"]
    assert f"folder:{ws}" in scope_action_keys
    assert f"folder:{ws2}" in scope_action_keys
    assert "group:公司前端" in scope_action_keys

    # Selected scope reflects state="on" in popupmenu
    scope_selected = ui_manager.handle_action(["menu", "scope", "group:公司前端"])
    states = {
        i["action"]["args"][1]: i["state"]
        for i in scope_selected["popupmenu"]["menu"]
        if i["type"] == "text"
    }
    assert states["group:公司前端"] == "on"
    assert states[f"folder:{ws}"] == "off"

    # Preset trigger + popupmenu with zero-latency inline JSON action
    preset = save_res["replace"]["ids"]["presetButton"]
    _, _, preset_label, preset_chevron, preset_btn = _trigger_parts(preset, "preset", 150, 32)
    assert preset_label["text"] == "选择已有分组"
    assert preset_chevron["opacity"] == 0.55
    assert preset_btn["enabled"] is True
    assert preset_btn["events"][0]["action"]["args"] == ["menu", "preset", "{value:projGroupField.text}"]

    for value, expected_state in (("", "off"), ("公司前端", "on")):
        preset_menu_res = ui_manager.handle_action(["menu", "preset", value])
        assert set(preset_menu_res) == {"popupmenu"}
        assert preset_menu_res["popupmenu"]["src"] == "presetAnchor"
        menu_items = preset_menu_res["popupmenu"]["menu"]
        assert len(menu_items) == 1
        item = menu_items[0]
        assert item["type"] == "text"
        assert item["text"].startswith("公司前端")
        assert item["text"].endswith("\u2060")
        assert item["text"].rstrip("\u2002\u2003\u2060") == "公司前端"
        assert item["state"] == expected_state
        assert item["action"]["type"] == "json"
        ids_update = item["action"]["src"]["update"]["ids"]
        assert set(ids_update) == {"projGroupField", "statusLabel"}
        assert ids_update["projGroupField"]["text"] == "公司前端"

    meta = project_meta.get_project_meta(str(p1))
    assert meta.alias == "官网重构 H5"
    assert meta.group == "公司前端"
    assert meta.pinned is True
    assert "guanwang" in meta.pinyin or "gsqd" in meta.pinyin

    # Unified project search renders Style B, puts pinned z-repo BEFORE a-repo, supports group and pinyin searches
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert cli.main(["projects"]) == 0
    items = json.loads(buf.getvalue())["items"]
    assert items[0]["title"] == "★ z-repo  —  官网重构 H5"
    assert items[0]["subtitle"].startswith("[公司前端]  ·  ")
    assert items[1]["title"] == "a-repo"
    for query in ("#公司前端", "gw", "gsqd"):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert cli.main(["projects", query]) == 0
        assert json.loads(buf.getvalue())["items"] == [items[0]]

    # Group filter & folder filter in wm tab
    filtered_group = ui_manager.handle_action(["filter-project-group", "group:公司前端"])
    assert set(filtered_group["replace"]["ids"]) == {"projectFilters"}
    filtered_components = filtered_group["replace"]["ids"]["projectFilters"]["components"]
    assert len(filtered_components) == 2
    _, fg_pill, fg_label, _, fg_btn = _trigger_parts(filtered_components[1], "scope", 352, 28)
    assert fg_pill["background"] == "#EEF2FF"
    assert fg_label["text"] == "分组 · 公司前端"
    assert "公司前端" in fg_btn["tooltip"]
    assert len(filtered_group["update"]["ids"]["projectsList"]["data"]["src"]) == 1

    filtered_folder = ui_manager.handle_action(["filter-project-group", f"folder:{ws2}"])
    folder_rows = filtered_folder["update"]["ids"]["projectsList"]["data"]["src"]
    assert len(folder_rows) == 1
    assert folder_rows[0]["project_name"] == "b-repo"

    # Clear meta resets filter and disables preset trigger when no groups remain
    cleared = ui_manager.handle_action(["clear-project-meta", str(p1), "group:公司前端"])
    assert cleared["variables"]["project_group_filter"] == "__all__"
    assert len(cleared["update"]["ids"]["projectsList"]["data"]["src"]) == 3
    assert project_meta.get_project_meta(str(p1)).is_empty() is True
    _, _, cleared_preset_label, _, cleared_preset_btn = _trigger_parts(
        cleared["replace"]["ids"]["presetButton"], "preset", 150, 32
    )
    assert cleared_preset_label["text"] == "暂无分组"
    assert cleared_preset_btn["enabled"] is False
    assert cleared_preset_btn["events"] == []


@pytest.mark.parametrize("user_venv", [None, "/user/other/.venv"])
def test_run_script_preserves_user_env_when_opening(tmp_path: Path, user_venv: str | None) -> None:
    root = Path(opener.__file__).resolve().parents[2]
    fake_open = tmp_path / "open"
    fake_open.write_text(
        '#!/bin/sh\n'
        'printf "%s\\n" "$PATH" "$PYTHONPATH" "$VIRTUAL_ENV" "$USER_SETTING"\n'
    )
    fake_open.chmod(0o755)
    user_path = f"{tmp_path}:/usr/bin:/bin"
    env = dict(
        os.environ,
        PATH=f"{user_path}:{root}/.venv/bin",
        PYTHONPATH="/user/lib::/other/src",
        USER_SETTING="keep me",
        profile_id="",
        app_path="",
    )
    if user_venv is None:
        env.pop("VIRTUAL_ENV", None)
    else:
        env["VIRTUAL_ENV"] = user_venv
    result = subprocess.run(
        [str(root / "run.sh"), "open", "--folder", str(tmp_path), "--app-name", "Stub"],
        cwd=root, env=env, check=True, capture_output=True, text=True,
    )
    assert result.stdout.splitlines() == [
        user_path, env["PYTHONPATH"], user_venv or "", env["USER_SETTING"]
    ]


@pytest.mark.parametrize("count,height", [(0, 36), (6, 73)])
def test_project_filter_layout(count: int, height: int) -> None:
    scopes = {f"group:{i}": str(i) for i in range(count)}
    filters = ui_manager._project_filters(scopes, "__all__")
    assert set(filters) == {"projectFilters"}
    assert filters["projectFilters"]["constraints"] == {"region": "top", "size": {"height": height}}
    if count:
        _trigger_parts(filters["projectFilters"]["components"][1], "scope", 352, 28)


def test_group_preset_empty_and_enabled() -> None:
    empty = ui_manager._group_presets([])
    assert set(empty) == {"presetButton"}
    _, _, empty_label, empty_chevron, empty_btn = _trigger_parts(empty["presetButton"], "preset", 150, 32)
    assert empty_label["text"] == "暂无分组"
    assert empty_chevron["opacity"] == 0.25
    assert empty_btn["enabled"] is False
    assert empty_btn["events"] == []

    populated = ui_manager._group_presets([f"分组{i}" for i in range(8)])
    _, _, label, chevron, btn = _trigger_parts(populated["presetButton"], "preset", 150, 32)
    assert label["text"] == "选择已有分组"
    assert chevron["opacity"] == 0.55
    assert btn["enabled"] is True
    assert btn["events"][0]["action"]["args"] == ["menu", "preset", "{value:projGroupField.text}"]


def test_menu_min_width_padding() -> None:
    short_off = [{"type": "text", "text": "后台", "state": "off"}]
    ui_manager._apply_menu_min_width(short_off, ui_manager._PRESET_TRIGGER_WIDTH)
    assert short_off[0]["text"].startswith("后台\u2003")
    assert short_off[0]["text"].endswith("\u2060")

    short_on = [{"type": "text", "text": "后台", "state": "on"}]
    ui_manager._apply_menu_min_width(short_on, ui_manager._PRESET_TRIGGER_WIDTH)
    # Checkmark column takes ~14pt so checked menu needs 1 fewer em-space.
    assert len(short_on[0]["text"]) < len(short_off[0]["text"])

    # Already wider than target -> untouched
    wide = [{"type": "text", "text": "这是一个非常非常长超过最小宽度的分组名称", "state": "off"}]
    ui_manager._apply_menu_min_width(wide, ui_manager._PRESET_TRIGGER_WIDTH)
    assert wide[0]["text"] == "这是一个非常非常长超过最小宽度的分组名称"
