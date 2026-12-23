<div align="center">
  <img src="./icon.png" width="112" height="112" alt="Workspace Manager Icon" />
  <h1>Workspace Manager</h1>
  <p>快速、零第三方依赖的 Alfred Workflow —— 一键使用任意 IDE、Git 客户端或终端打开工作区项目与访达目录。</p>
  <p>
    <img src="https://img.shields.io/badge/Alfred-6%20UI%20%2F%205%2B-5C1F87?style=flat-square&logo=alfred&logoColor=white" alt="Alfred 6 UI / 5+" />
    <img src="https://img.shields.io/badge/macOS-Universal-000000?style=flat-square&logo=apple&logoColor=white" alt="macOS" />
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+" />
    <img src="https://img.shields.io/badge/Dependencies-Zero-2EA44F?style=flat-square" alt="Zero Dependencies" />
  </p>
</div>

---

## 核心特性

- **Alfred 6 原生可视化配置中心（`wm`）**：配置面板默认仅保留 1 组应用；输入 `wm` 打开浅色原生分栏窗口，内含两个 Tab：
  - **应用与工作区（`⌘1`）**：统一管理所有启动入口与工作区目录——支持「**单选应用**」与「**多选组合**」自由切换：选 1 个应用即为单开快捷入口（如 `wa` → Warp），选 2 个及以上应用即为多工具一键组合启动（如 `fe` → VS Code + Warp），同时支持设为默认终端、浏览任意 `.app` 以及增量增删工作区目录
  - **项目分组与别名（`⌘2`）**：支持按工作区文件夹 / 分组 / 置顶筛选，为项目设置醒目别名（展示为 `目录名 — 别名`，置顶时前加 `★`）、归属分组（`[分组]`）、置顶优先排序与补充标签；**自动通过 macOS 原生 ICU 生成中文全拼与拼音首字母**，英文输入法下也能秒搜中文别名和分组
- **极速项目搜索（`p`）**：跨多个工作区模糊搜索项目（支持目录名、别名、分组、`#分组`、拼音首字母与自定义标签），自动记住**每个项目上次使用的应用**
- **原生应用图标**：通过 Alfred 原生 `fileicon` 自动提取 `.app` 图标，开箱支持 VS Code、Cursor、JetBrains 全家桶、Zed、Warp、Ghostty、iTerm2、Git 客户端等任意 macOS 应用，零图标维护成本
- **智能访达联动 & Universal Action**：`op` 自动识别访达选中项（文件自动取父目录）或当前访达窗口并支持打字筛选应用；支持对 Alfred 中任意文件/文件夹按 `→` 直接调用
- **灵活项目扫描**：支持多工作区、1~3 层扫描深度、`.git` 仓库边界探测、通配符 `exclude` 排除规则
- **智能缓存**：配置变更自动失效缓存，过期缓存采用原子写 + 节流后台异步刷新。

---

## 快速开始

### 安装方式

- **方式一（推荐）**：从 [Releases](https://github.com/gp0119/workspace-manager/releases) 下载最新的 `.alfredworkflow` 双击导入。
- **方式二（源码安装 / 本地开发）**：将仓库软链接到 Alfred Workflows 目录：
  ```bash
  git clone git@github.com:gp0119/workspace-manager.git
  ln -s "$(pwd)/workspace-manager" \
    "$HOME/Library/Application Support/Alfred/Alfred.alfredpreferences/workflows/workspace-manager"
  ```

### 初次配置（2 步完成）

1. 在 Alfred 偏好设置中打开本 Workflow 的 **Configure Workflow**，填写 **`工作区路径`**（如 `~/Projects, ~/Work`），默认自带 `vs` → `Visual Studio Code`。
2. 需要更多工具时，直接在 Alfred 中输入 **`wm`** 打开配置中心，在 **「应用与工作区」**（`⌘1`）右侧搜索并点选本机应用，输入快捷关键词（如 `cs`、`wa`、`git`）后按 `⌘S` 保存即可生效；切到「**多选**」可勾选多个应用保存为组合启动入口。

---

## 使用指南

### 命令总览

| 触发方式 | 作用 | 示例 |
| :--- | :--- | :--- |
| `wm` | 打开 **可视化配置中心**：统一管理单应用/多工具组合与工作区（`⌘1`）、项目分组别名（`⌘2`） | `wm` |
| `p [项目名]` | 极速统一搜索所有工作区项目（优先用该项目上次打开的应用） | `p workspace` |
| `<关键词> [项目名]` | 使用指定应用或组合直达打开项目（默认 `vs` + 通过 `wm` 添加的应用/组合关键词） | `wa web`、`fe api` |
| `op [筛选]` | 智能打开访达选中项（文件取父目录）；无选中则打开当前访达窗口（支持应用与组合） | `op wa`、`op fe` |
| `opc [筛选]` | 明确打开当前活动的访达窗口目录 | `opc vs` |
| Universal Action（`→`） | 对 Alfred 中任意文件或文件夹选择「使用 Workspace Manager 打开」 | 选中目录按 `→` |
| `refresh` | 手动强制刷新项目与应用缓存（带系统通知） | `refresh` |

### 快捷键速查

| 修饰键 | 在 `p`（统一项目搜索）中 | 在 `<关键词>`（直达应用）中 | 在 `op` / `opc` / 应用选择器中 | 在 `wm`（配置中心）中 |
| :---: | :--- | :--- | :--- | :--- |
| `Enter` | 用上次使用的应用打开 | 用该关键词对应应用打开 | 用选中的应用打开目录 | 表单内回车保存当前编辑项 |
| `⌘ + Enter` | 选择其他应用打开 | 在访达中显示 | 复制目录路径 | — |
| `⌥ + Enter` | 在终端中打开 | 在终端中打开 | — | — |
| `⌃ + Enter` | 在访达中显示 | 复制项目路径 | 在访达中显示 | — |
| `⇧ + Enter` | 复制项目路径 | 选择其他应用打开 | — | — |

> **`wm` 配置中心内快捷键**：`⌘1` 应用与工作区 · `⌘2` 项目分组与别名 · `⌘F` 搜索（按当前 Tab 自动定位） · `⌘K` 聚焦关键词（Tab 1） · `⌘N` 新建入口（Tab 1） · `⌘⌫` 移除入口（Tab 1） · `⌘S` 保存 · `⌘R` 刷新当前 Tab · `⎋` / `⌘W` 关闭窗口。

### 效果预览

<p align="center">
  <img src="./assets/search-preview.png" width="580" alt="项目搜索预览" />
</p>
<p align="center">
  <img src="./assets/config-apps.png" width="760" alt="配置中心：应用与工作区" />
</p>
<p align="center">
  <img src="./assets/config-projects.png" width="760" alt="配置中心：项目分组与别名" />
</p>

---

## 配置项说明

在 Alfred 的 **Workflow Configuration** 面板中可调整以下选项（修改后缓存会自动失效，无需手动刷新）：

| 变量名 | 必填 | 默认值 | 说明 |
| :--- | :---: | :--- | :--- |
| `workspace` | 是 | — | 工作区目录路径，多个用英文逗号分隔，如 `~/Projects, ~/Work` |
| `exclude` | 否 | — | 排除的目录名或通配符规则，如 `node_modules, archive/*` |
| `scan_depth` | 否 | `1` | 目录扫描深度（`1` / `2` / `3` 层） |
| `stop_at_git` | 否 | `true` | 遇到 `.git` 仓库时停止继续向下扫描（深度 > 1 时推荐开启） |
| `key1` / `app1` | 否 | `vs` / `Visual Studio Code` | 默认快捷关键词与应用（无历史记录时也作为 `p` 的默认应用） |
| `manage_keyword` | 否 | `wm` | 打开可视化配置中心（管理应用、工作区目录与多工具组合启动） |
| `project_keyword` | 否 | `p` | 统一项目搜索关键词 |
| `open` | 否 | `op` | 智能访达打开关键词 |
| `open_current` | 否 | `opc` | 打开当前活动访达窗口的关键词（留空则禁用） |
| `terminal_app` | 否 | 自动识别 | `⌥ + Enter` 使用的终端应用（留空自动匹配已配置的 Warp / iTerm / Ghostty / WezTerm / Kitty / Alacritty / Hyper / Tabby / Rio 等终端应用，兜底系统终端） |

---

## 使用小贴士

- **VS Code 记住窗口大小 / 合并全屏标签页**：如果打开新文件夹时 VS Code 总是恢复为默认小窗口，可在 VS Code 的 `settings.json` 中设置 `"window.newWindowDimensions": "inherit"`（或 `"offset"` / `"maximized"`）；习惯全屏使用时推荐开启 `"window.nativeTabs": true`。
- **运行环境**：[工作流入口](./run.sh) 和 [管理界面](./manager.alfredui/bridge) 直接使用 `/usr/bin/python3`，需要 Python 3.9 或更高版本。可运行 `/usr/bin/python3 --version` 检查版本。如系统提示安装命令行工具，请先完成安装。
- **外部修改 `info.plist` 后未生效**：若通过源码软链接开发，修改 `info.plist` 后可执行以下命令让 Alfred 热重载：
  ```bash
  osascript -e 'tell application id "com.runningwithcrayons.Alfred" to reload workflow "com.gp.openByAlfred"'
  ```

---

## 项目结构与本地开发

<details>
<summary>展开查看目录结构与测试命令</summary>

```text
workspace-manager/
├── info.plist                    # Alfred 触发器、Universal Action 与 wm 配置中心入口
├── manager.alfredui/             # Alfred 6 UI：可视化配置中心（应用/工作区 + 多工具组合）
├── pyproject.toml                # Python 项目配置（零运行时依赖）
├── run.sh                        # 工作流启动器（/usr/bin/python3）
├── icon.png                      # Workflow 图标
├── src/workspace_manager/
│   ├── cli.py                    # Script Filter / Action 子命令入口
│   ├── ui_manager.py             # wm 配置中心动作分发与入口
│   ├── ui_theme.py               # wm 统一设计 token、组件构建器与快捷键提示
│   ├── ui_data.py                # wm 数据加载、筛选、行构建与冲突校验
│   ├── ui_apps_view.py           # wm Tab 1（应用、组合启动与工作区）视图
│   ├── ui_projects_view.py       # wm Tab 2（项目分组、别名与置顶）视图
│   ├── project_meta.py           # 项目别名、分组、置顶持久化与 macOS 原生拼音生成
│   ├── profiles.py               # Workspace Profile 持久化与并发多开
│   ├── store.py                  # 动态应用与工作区持久化、目录能力识别、Alfred 同步
│   ├── config.py                 # 环境变量解析、.app 路径解析、配置签名
│   ├── scanner.py                # 扫描深度、.git 边界与通配符排除
│   ├── cache.py                  # 配置签名缓存、原子写文件、节流后台异步刷新
│   ├── history.py                # 按项目记录上次使用的应用
│   ├── finder.py                 # AppleScript 获取访达选中项与当前窗口
│   ├── opener.py                 # 安全的 macOS `open -a` 启动器
│   └── alfred.py                 # Alfred JSON 条目与修饰键构建（原生 fileicon）
└── tests/
    └── test_workflow.py          # 单元测试与 CLI 端到端测试
```

在项目根目录创建独立开发环境并运行测试，无需激活虚拟环境。

```bash
/usr/bin/python3 -m venv .venv
.venv/bin/python -m pip install '.[dev]'
.venv/bin/python -m pytest -v
```

</details>
