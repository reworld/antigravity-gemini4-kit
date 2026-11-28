# Antigravity + Gemini 4 Neon Workflow Kit

一套面向 **Google Antigravity** 与 **Gemini 4 Neon** 的精简上下文工程与自动化工作流套件，可直接一键安装并迁移到任意 macOS / Linux 上的 Antigravity 环境。

设计理念源自 Google DeepMind Staff Engineer Philipp Schmid（`@_philschmid`）总结的《5 Habits I changed when working with Gemini 4 Neon》，并结合 Antigravity 原生插件、生命周期 Hooks 与按需 Skill 体系完成工程化落地：

1. **做减法而非堆禁令**：全局规则严格控制在一屏以内（约 250–300 tokens），零死板代码风格禁令、零规则冲突。
2. **工具接口一次说清、输出受控**：全部配套脚本提供强类型 CLI 参数、清晰报错与精简 JSON 输出，不向对话灌大段原始日志。
3. **按需加载与项目域隔离**：核心能力封装为轻量按需 Skill，业务专属 Skill 下沉到各自项目的 `.agents/skills/`。
4. **视觉自检成为肌肉记忆**：内置零外部依赖的 `render-preview` CLI，直接把 HTML/URL、PDF、Office 文档与 Markdown 渲染为 PNG 供模型看图验收。
5. **主动阶段交接替代中途压缩**：用 `PreInvocation` 阶段/体量双感知 Hook + `handoff-init` 一轮直出 `.handoff/CURRENT.md`，保护 Prompt Cache 并避免长会话失忆。

---

## 套件清单

| 层级 | 组件 | 路径 | 作用 |
| :--- | :--- | :--- | :--- |
| **全局规则** | `AGENTS.md` | `plugin/rules/AGENTS.md` | 一屏以内的 7 条跨会话核心原则（确认边界、长任务监控、一手核验、遵循局部风格、视觉自检、主动交接、简洁结论） |
| **生命周期 Hooks** | `safety_guard.py`<br>`context_watch.py` | `plugin/hooks.json`<br>`plugin/scripts/` | `PreToolUse`：硬拦截删根/删家目录，对 `git push --force`、`git reset --hard`、`curl \| bash` 等强制弹窗确认<br>`PreInvocation`：零噪音监测会话体积与切阶段信号（450 KB 切阶段感知 / 900 KB 温和提醒 / 1.6 MB 强提醒） |
| **按需核心 Skills** | `phase-handoff`<br>`render-preview`<br>`clip-web` | `plugin/skills/` | 阶段交接自判与一轮直出、统一视觉渲染验收、通过 Chrome DevTools MCP 剪藏 X 长文/公众号/网页图文为本地离线 Markdown |
| **全局 CLI 工具** | `render-preview`<br>`agy-doctor`<br>`clip-save`<br>`handoff-init` | 安装后软链至 `~/.local/bin/` | 4 个 Python 3 标准库零依赖脚本，直接支持命令行调用与 Agent 工具调用 |
| **可选通用 Skills** | `grill-me`<br>`research` | `skills-optional/` | 参考 `mattpocock/skills`（MIT）优化的决策树前沿质询与一手信源调研技能，已清除跨平台幽灵引用并适配 Antigravity |

---

## 快速安装

### 方式一：本地一键安装（30 秒）

```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh
```

常用参数：
* `./install.sh --dry-run`：仅预览变更，不改任何文件
* `./install.sh --plugin-only`：只装 `gemini4-workflow` 插件与 4 个 CLI，不装 `grill-me` / `research`
* `./install.sh --force`：强制覆盖已存在的 `grill-me` / `research`
* `./uninstall.sh`：一键卸载插件、Hooks 与 CLI 软链（加 `--remove-optional-skills` 连同可选技能一并移除）

安装脚本会自动备份原有 `~/.gemini/config/config.json` 为 `config.json.bak`，合并启用 `gemini4-workflow`，并在末尾自动跑一遍 `agy-doctor` 体检。**新开一个 Antigravity 会话即可生效。**

### 方式二：让目标机器上的 Antigravity 自动完成迁移（推荐）

在新机器上打开 Antigravity，直接发下面这段提示词即可：

> 请克隆私有仓库 `https://github.com/reworld/antigravity-gemini4-kit.git` 到本地并运行 `./install.sh`，然后执行 `agy-doctor` 检查我当前机器的 Antigravity 配置；对照 `docs/MIGRATION_GUIDE.md` 列出本机存在的重复 MCP、重复 Skill、高噪音插件与项目专属 Skill 迁移建议，等我确认后再清理。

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
* HTML 全页高清截图自动使用本机 Chrome + Node 24 原生 CDP（无需安装 Playwright）。
* PDF 渲染优先用 `pdftoppm`，在 macOS 上自动回退原生 PDFKit（无需额外安装依赖）。
* Office 文档（`.docx` / `.pptx` / `.xlsx`）在装有 LibreOffice 时支持多页高清渲染，未装时在 macOS 自动回退 QuickLook 预览。

### 3. 一轮直出阶段交接文档
```bash
handoff-init \
  --topic "功能迭代" \
  --from-phase "原型评审" \
  --to-phase "PRD撰写" \
  --goal "基于已确认原型产出可交付 PRD" \
  --decision "采用三栏交互结构" \
  --key-file "demo/index.html（已确认原型）" \
  --verified "桌面/移动端渲染验收通过" \
  --next "起草第 1-8 章 PRD"
```
* 固定维护工作区唯一的 `.handoff/CURRENT.md`；更新时自动归档旧版到 `.handoff/archive/` 并保留历史已锁定决策。

### 4. Chrome 图文剪藏
前提：已在 `~/.gemini/config/mcp_config.json` 配置 `chrome-devtools` MCP。在 Antigravity 中直接说“通过 Chrome 把这篇文章图文保存为本地 md”即可自动触发 `clip-web` 技能，调用 `extract_article.js` + `clip-save` 下载原图并生成离线 Markdown。

---

## 详细文档

* [迁移与实施指南（MIGRATION_GUIDE.md）](docs/MIGRATION_GUIDE.md)：如何在另一台机器完成全量减负、项目级 Skill 隔离与依赖配置
* [架构与调优说明（ARCHITECTURE.md）](docs/ARCHITECTURE.md)：5 大习惯映射、Hooks 协议、上下文阈值环境变量调优

---

## 许可与致谢

* 本仓库核心插件、脚本与文档采用 [MIT License](LICENSE)。
* `skills-optional/grill-me` 与 `skills-optional/research` 改编自 [mattpocock/skills](https://github.com/mattpocock/skills)（MIT License），各自目录内保留原始 `LICENSE.txt`。
* 核心方法论启发自 Philipp Schmid（`@_philschmid`）关于 Gemini 4 Neon 上下文工程的公开分享。
