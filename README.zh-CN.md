# Antigravity + Gemini 4 Neon 工作流套件

[English](README.md) | **简体中文**

一套面向 **Google Antigravity** 与 **Gemini 4 Neon** 的精简上下文工程与自动化工作流套件，支持 **macOS / Linux / Windows** 一键安装与跨机迁移，同时提供中英文双语技能包。

设计理念源自 Google DeepMind Staff Engineer Philipp Schmid（`@_philschmid`）总结的《5 Habits I changed when working with Gemini 4 Neon》，并结合 Antigravity 原生插件、生命周期 Hooks 与按需 Skill 体系完成工程化落地：

1. **做减法而非堆禁令**：全局规则严格控制在一屏以内（约 250–300 tokens），零死板代码风格禁令、零规则冲突。
2. **工具接口一次说清、输出受控**：全部配套脚本提供强类型 CLI 参数、清晰报错与精简 JSON 输出，不向对话灌大段原始日志。
3. **按需加载与项目域隔离**：核心能力封装为轻量按需 Skill，业务专属 Skill 下沉到各自项目的 `.agents/skills/`。
4. **视觉自检成为肌肉记忆**：内置零外部依赖的 `render-preview` CLI，直接把 HTML/URL、PDF、Office 文档与 Markdown 渲染为 PNG 供模型看图验收。
5. **按重叠度智能路由上下文（`/compact` vs. 阶段交接）**：用 `PreInvocation` 阶段/体量双感知 Hook 做上下文分流——同模块高重叠且脉络干净时优先原地 `/compact` 保留细节连续性；切换到新模块、跨大阶段或需清理大量试错噪音时，再由 `handoff-init` 一轮直出 `.handoff/CURRENT.md` 换干净会话防污染。

---

## 套件清单

| 层级 | 组件 | 路径 | 作用 |
| :--- | :--- | :--- | :--- |
| **全局规则** | `AGENTS.md` | `plugin/rules/AGENTS.md` | 一屏以内的 7 条跨会话核心原则（确认边界、长任务监控、一手核验、遵循局部风格、视觉自检、主动交接、简洁结论） |
| **生命周期 Hooks** | `safety_guard.py`<br>`context_watch.py`<br>`handoff_guard.py` | `plugin/hooks.json`<br>`plugin/scripts/` | `PreToolUse`：硬拦截删根/删家目录（含 Windows PowerShell `Remove-Item -Recurse -Force` / `format`），对 `git push --force`、`git reset --hard`、`curl \| bash`、`irm \| iex` 等强制弹窗确认<br>`PreInvocation`：零噪音监测会话体积与切阶段信号（450 KB 切阶段感知 / 900 KB 温和提醒 / 1.6 MB 强提醒）<br>`Stop`：兜底拦截“未写 `.handoff/CURRENT.md` 却空口建议新开会话”（自动忽略代码块/引号引用，避免元讨论误伤） |
| **按需核心 Skills** | `phase-handoff`<br>`render-preview` | `plugin/skills/`<br>`locales/zh-CN/plugin/skills/` | 上下文重叠度路由（同模块高重叠优先 `/compact`；新模块/跨阶段/清试错噪音或待定时通过 `ask_question` + 一轮直出 `.handoff/CURRENT.md`）与统一视觉渲染验收（默认英文，传 `--lang zh` / `-Lang zh` 安装中文版） |
| **全局 CLI 工具** | `render-preview`<br>`agy-doctor`<br>`handoff-init` | macOS/Linux 软链至 `~/.local/bin/`<br>Windows 生成 `%USERPROFILE%\.local\bin\*.cmd` | 3 个 Python 3 标准库零依赖脚本，直接支持命令行调用与 Agent 工具调用 |
| **可选通用 Skills** | `grill-me`<br>`research` | `skills-optional/`<br>`locales/zh-CN/skills-optional/` | 参考 `mattpocock/skills`（MIT）优化的决策树前沿质询与一手信源调研技能，已适配 Antigravity 并提供中英文双语版本 |

---

## 快速安装

### 方式一：本地一键安装（30 秒）

#### macOS / Linux
```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh --lang zh    # 安装中文版技能（省略 --lang 默认英文版）
```

常用参数：
* `./install.sh --lang zh`：安装简体中文版 `SKILL.md`（默认 `en`）
* `./install.sh --dry-run`：仅预览变更，不改任何文件
* `./install.sh --plugin-only`：只装 `gemini4-workflow` 插件与 3 个 CLI，不装 `grill-me` / `research`
* `./install.sh --force`：强制覆盖已存在的 `grill-me` / `research`
* `./uninstall.sh`：一键卸载插件、Hooks 与 CLI 软链（加 `--remove-optional-skills` 连同可选技能一并移除）

#### Windows（PowerShell，推荐）
```powershell
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
.\install.ps1 -Lang zh    # 安装中文版技能（省略 -Lang 默认英文版）
```

常用参数：
* `.\install.ps1 -Lang zh`：安装简体中文版 `SKILL.md`（默认 `en`）
* `.\install.ps1 -DryRun`：仅预览变更，不改任何文件
* `.\install.ps1 -PluginOnly`：只装插件与 3 个 `.cmd` CLI，不装 `grill-me` / `research`
* `.\install.ps1 -Force`：强制覆盖已存在的 `grill-me` / `research`
* `.\uninstall.ps1`：一键卸载插件、Hooks 与 `.cmd` 包装器（加 `-RemoveOptionalSkills` 一并移除可选技能）

> **Windows 自动适配说明**：`install.ps1` 会自动探测真实 Python 3.9+（跳过 Microsoft Store `WindowsApps\python3.exe` 占位符）、将已安装 `hooks.json` 改写为 Python 绝对路径，并在 `%USERPROFILE%\.local\bin\` 生成 PowerShell 可直接调用的 `.cmd` 包装器。如习惯 Git Bash，运行 `./install.sh --lang zh` 也会自动触发同等 Windows 适配（切勿使用 WSL `bash` 运行）。

安装脚本会自动备份原有 `~/.gemini/config/config.json` 为 `config.json.bak`，合并启用 `gemini4-workflow`，并在末尾自动跑一遍 `agy-doctor` 体检。**新开一个 Antigravity 会话即可生效。**

---

### 方式二：让目标机器上的 Antigravity 自动完成迁移（推荐，分端复制）

按目标机器操作系统直接复制对应提示词发给 Antigravity：

#### macOS / Linux 专用提示词
> 请帮我把 `antigravity-gemini4-kit` 迁移并落到本机（macOS / Linux）：
> 1. 克隆 `https://github.com/reworld/antigravity-gemini4-kit.git` 到本地并运行 `./install.sh --lang zh`。
> 2. 执行 `agy-doctor`，对照 `docs/MIGRATION_GUIDE.zh-CN.md` 列出本机存在的重复 MCP、重复 Skill、高噪音插件、陈旧权限与项目专属 Skill 迁移建议（如发现疑似项目专属 Skill，先核查其来源与已注册项目归属）。
> 3. 先输出清理与迁移清单等我确认，不要未经确认直接删文件；确认后再执行清理并复跑 `agy-doctor`、安全守卫与 `render-preview` 验收。

#### Windows 专用提示词
> 请帮我把 `antigravity-gemini4-kit` 迁移并落到本机（Windows）：
> 1. 克隆 `https://github.com/reworld/antigravity-gemini4-kit.git` 到本地，在 PowerShell 中运行 `.\install.ps1 -Lang zh`（自动识别真实 Python 3.9+ 避开 Microsoft Store `python3` 占位符、生成 `%USERPROFILE%\.local\bin\*.cmd` 包装器并修补本地 `hooks.json`；请勿使用 WSL bash 运行）。
> 2. 执行 `agy-doctor`，对照 `docs/MIGRATION_GUIDE.zh-CN.md` 列出本机存在的重复 MCP、重复 Skill、高噪音插件、陈旧权限与项目专属 Skill 迁移建议（如发现疑似项目专属 Skill，先核查其来源与本地项目路径，确认有价值再建议下沉）。
> 3. 先输出清理与迁移清单等我确认，不要未经确认直接删文件；确认后再执行清理，并复跑 `agy-doctor`、安全守卫与 `render-preview html` 验收（如安装或修改了 `hooks.json`，新 Hook 会在下一条消息或新开会话后生效）。

---

## 日常使用速查

### 1. 配置健康体检
```bash
agy-doctor                # 人类可读体检报告
agy-doctor --json         # 供 Agent 读取的结构化 JSON
agy-doctor --strict       # 有错误或告警时返回非零退出码
```

### 2. 统一视觉自检（HTML / PDF / Office / Markdown）
```bash
render-preview html ./demo.html --viewport both --full-page
render-preview html http://127.0.0.1:5173 --viewport desktop --wait-ms 2000
render-preview pdf ./report.pdf --pages 1-5 --dpi 144
render-preview doc ./report.docx --pages 1-5
```
* HTML 全页高清截图自动使用本机 Chrome / Edge + Node 20+ 原生 CDP（无需安装 Playwright，支持 macOS / Linux / Windows）。
* PDF 渲染优先用 `pdftoppm`（Linux `apt install poppler-utils` / macOS `brew install poppler` / Windows `winget install oschwartz10612.Poppler`），在 macOS 上自动回退原生 PDFKit。
* Office 文档（`.docx` / `.pptx` / `.xlsx`）在装有 LibreOffice（macOS `brew install --cask libreoffice` / Windows `winget install TheDocumentFoundation.LibreOffice`）时支持多页高清渲染，未装时在 macOS 自动回退 QuickLook 预览。

### 3. 一轮直出阶段交接文档
```bash
# 已确认下一步方向（方向未明确时，Skill 会先通过 ask_question 询问）
handoff-init \
  --topic "认证模块重构" \
  --from-phase "方案设计" \
  --to-phase "核心实现" \
  --goal "完成 JWT 刷新链路重构并保持现有接口向后兼容" \
  --note "已梳理现有令牌生命周期并在 docs/auth-spec.md 定稿轮换表结构" \
  --decision "Refresh Token 改为单次轮换并写入独立黑名单表" \
  --key-file "src/auth/token.ts（当前签发与校验入口）" \
  --verified "既有登录集成测试 24/24 通过" \
  --next "实现轮换逻辑并补充过期并发单测"

# 用户选“暂时没想好”时的阶段沉淀模式（--tbd + --candidate）
handoff-init \
  --topic "认证模块重构" \
  --from-phase "方案设计" \
  --goal "完成 JWT 刷新链路重构并保持现有接口向后兼容" \
  --note "已梳理现有令牌生命周期并在 docs/auth-spec.md 定稿轮换表结构" \
  --decision "Refresh Token 改为单次轮换并写入独立黑名单表" \
  --key-file "src/auth/token.ts（当前签发与校验入口）" \
  --verified "既有登录集成测试 24/24 通过" \
  --tbd \
  --candidate "开始实现 Refresh Token 轮换逻辑与单测" \
  --candidate "先补齐数据库迁移脚本与灰度开关"
```
* 固定维护工作区唯一的 `.handoff/CURRENT.md`；更新时自动归档旧版到 `.handoff/archive/` 并保留历史已锁定决策。
* 无论下一步是否已定，都通过 `--note` 完整沉淀本期任务笔记；`--tbd` 模式下会自动输出“先恢复上下文、暂不动代码”的安全开场白 `suggestedOpener`。
* 模板语言自动根据输入中英文自适应，也可显式传 `--lang zh` / `--lang en`。

---

## 详细文档

* [迁移与实施指南（MIGRATION_GUIDE.zh-CN.md）](docs/MIGRATION_GUIDE.zh-CN.md) | [English](docs/MIGRATION_GUIDE.md)
* [架构与调优说明（ARCHITECTURE.zh-CN.md）](docs/ARCHITECTURE.zh-CN.md) | [English](docs/ARCHITECTURE.md)

---

## 许可与致谢

* 本仓库核心插件、脚本与文档采用 [MIT License](LICENSE)。
* `skills-optional/grill-me` 与 `skills-optional/research` 改编自 [mattpocock/skills](https://github.com/mattpocock/skills)（MIT License），各自目录内保留原始 `LICENSE.txt`。
* 核心方法论启发自 Philipp Schmid（`@_philschmid`）关于 Gemini 4 Neon 上下文工程的公开分享。
