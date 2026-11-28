# 跨机器迁移与实施指南（Migration Guide）

本文档用于把 `antigravity-gemini4-kit` 完整落地到另一台装有 Antigravity 的电脑（**macOS、Linux 或 Windows**），并顺带清理目标机器的上下文冗余。

---

## 1. 环境前置要求

| 能力 | 最低依赖 | 可选增强 |
| :--- | :--- | :--- |
| 核心插件、Hooks、`agy-doctor`、`handoff-init`、`clip-save` | Python 3.9+（仅用标准库；Windows 需安装真实 Python，避免 Microsoft Store `python3` 占位符） | 无 |
| `render-preview html`（全页高清截图） | 本机 Chrome / Chromium / Edge + Node 20+（内置 `WebSocket` / `fetch`） | 无（零 Playwright 依赖） |
| `render-preview pdf` | macOS 原生 `swift`（PDFKit）或 `pdftoppm` | macOS `brew install poppler` / Linux `apt install poppler-utils` / Windows `winget install oschwartz10612.Poppler` |
| `render-preview doc`（Word/PPT/Excel） | macOS 原生 `qlmanage`（首页预览）或 LibreOffice | macOS `brew install --cask libreoffice` / Windows `winget install TheDocumentFoundation.LibreOffice` |
| `clip-web`（Chrome 图文剪藏） | `~/.gemini/config/mcp_config.json` 已配 `chrome-devtools` MCP | Chrome 开启远程调试或 `--autoConnect` |

---

## 2. 标准 4 步实施流程

### 第一步：安装套件

**macOS / Linux：**
```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh
```
确认 `~/.local/bin` 已加入 shell `PATH`（若未加入，把 `export PATH="$HOME/.local/bin:$PATH"` 写入 `~/.zshrc` 或 `~/.bashrc`）。

**Windows（PowerShell，推荐）：**
```powershell
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
.\install.ps1
```
确认 `%USERPROFILE%\.local\bin` 已加入用户 `PATH`（如未加入，脚本会在末尾给出单行 PowerShell 添加命令）。
> 注意：Windows 请勿在 WSL `bash` 中运行 `./install.sh`，否则会写入 Linux `$HOME` 而非 `C:\Users\<User>\.gemini`。如在 Git Bash 下运行 `./install.sh`，脚本也会自动生成 `.cmd` 包装器并修补 `hooks.json`。

### 第二步：用 `agy-doctor` 体检目标机器
```bash
agy-doctor
```
重点处理以下 5 类常见问题：
1. **重复 MCP**：若 `~/.gemini/config/mcp_config.json` 与 `~/.gemini/config/plugins/*/mcp_config.json` 配了同名服务（如同时手动配了 `context7` 又装了 `context7` 插件），删除手动配置中的重复项。
2. **重复 Skill**：若 `~/.agents/skills/` 与某个插件下出现同名 Skill，保留唯一来源（跨工具共用放 `~/.agents/skills/`，Antigravity 专属放插件内）。
3. **高噪音插件与平铺杂项**：
   * 若已单独在 `mcp_config.json` 配了 `chrome-devtools` MCP，可在 `config.json` 将 `chrome-devtools-plugin` 设为 `"enabled": false`（可立省 6 个超长首轮调试 Skill，且不影响控制 Chrome）。
   * 若不常用超长文档型插件（如 `gdocs`、`gsheets` 等超 150 行 `SKILL.md`），可先设为 `"enabled": false`，需要时再开启。
   * 清理 `~/.agents/skills/` 下与 Antigravity 无关的第三方平台专用 Skill、旧版平铺 `.md` 文件或遗留隐藏元数据目录（如 `.skill-learning/`）。
4. **陈旧权限**：清理 `~/.gemini/config/config.json` 中 `globalPermissionGrants.allow` 残留的历史一次性多行脚本授权。
5. **Windows Hook `python3` 占位符（仅 Windows）**：若 `agy-doctor` 报告某插件的 `hooks.json` 调用裸 `python3` 且命中 `WindowsApps` 别名，重新运行 `.\install.ps1` 或将 `hooks.json` 改为真实 `python.exe` 绝对路径。

### 第三步：把业务专属 Skill 下沉到项目根目录
遵循 Antigravity 的分层发现机制，**全局目录只留真正跨项目通用的技能（建议 ≤ 10 个）**：

```text
~/.agents/skills/                   # 跨项目通用（如 grill-me、research）
~/.gemini/config/plugins/           # 全局通用套件（如 gemini4-workflow、codex-dev-skills 通用部分）
<项目A>/.agents/skills/             # 仅在项目 A 及其子目录下自动加载
<项目B>/.agents/skills/             # 仅在项目 B 及其子目录下自动加载
```

> 提示：
> * 迁移前先确认疑似项目专属 Skill 的来源（例如早期从 `~/.codex/skills/` 或其他工具迁移打包而来）以及对应本地业务项目路径（可查 `~/.gemini/config/projects/*.json`），确认有价值再下沉到对应项目或其父工作区根目录的 `.agents/skills/`。
> * 如果项目目录是 Git 仓库且不希望把个人 Skill 提交给团队，可在该项目 `.gitignore` 中加入 `.agents/skills/`；若希望团队共享，直接随仓库提交即可。

### 第四步：新开会话验收
打开一个新的 Antigravity 对话：
1. 确认首轮 Skill 列表精简且无重名。
2. 随便对一个本地 HTML 运行 `render-preview html <file> --viewport desktop --full-page`，确认输出 PNG 并能用 `read_file` 查看。
3. 确认高危命令守卫生效（应输出 `force_ask`）：
   * **macOS / Linux**：
     ```bash
     echo '{"toolCall":{"name":"run_command","args":{"CommandLine":"git push --force"}}}' | python3 ~/.gemini/config/plugins/gemini4-workflow/scripts/safety_guard.py
     ```
   * **Windows（PowerShell）**：
     ```powershell
     '{"toolCall":{"name":"run_command","args":{"CommandLine":"git push --force"}}}' | python "$env:USERPROFILE\.gemini\config\plugins\gemini4-workflow\scripts\safety_guard.py"
     ```

---

## 3. Chrome DevTools MCP 参考配置（供 `clip-web` 使用）

如需在目标机器启用 `clip-web` 控制本机 Chrome 剪藏文章，可在 `~/.gemini/config/mcp_config.json` 中加入：

**macOS / Linux：**
```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": ["-y", "chrome-devtools-mcp@latest", "--autoConnect", "--no-usage-statistics"]
    }
  }
}
```
*(若 `npx` 不在默认 PATH 中，请替换为绝对路径并在 `env.PATH` 中补齐 Node 路径。)*

**Windows：**
```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "C:\\Program Files\\nodejs\\npx.cmd",
      "args": ["-y", "chrome-devtools-mcp@latest", "--autoConnect", "--no-usage-statistics"]
    }
  }
}
```

---

## 4. Windows 专属避坑速查

| 常见坑点 | 原因 | 套件内置解法 |
| :--- | :--- | :--- |
| Hook 报 `exit status 9009: Python was not found` | Windows `python3.exe` 默认指向 Microsoft Store 占位符，或 Hook 运行时最小化 `PATH` 不含 Conda/Python | `install.ps1` 自动探测真实 `python.exe` 并改写本地 `hooks.json` 为绝对路径；`agy-doctor` 也会主动体检报警 |
| 同一轮修改 `hooks.json` 后仍命中旧 Hook | Antigravity 在用户每轮消息开始时加载 Hook 快照 | 安装/修改 `hooks.json` 后，在下一条消息或新开会话中自动生效 |
| PowerShell 中直接输入 `agy-doctor` 提示找不到命令 | Windows 不直接执行无扩展名 Python 脚本 | `install.ps1` 在 `%USERPROFILE%\.local\bin\` 自动生成 `*.cmd` 包装器 |
| `render-preview html --full-page` 失败 | 原版仅查 macOS/Linux Chrome 路径且硬编码 `/tmp/` | 已支持 Windows Chrome / Edge 默认路径与 `os.tmpdir()` 跨平台临时目录 |
| 误用 `bash.exe` 跑到 WSL | `WindowsApps\bash.exe` 默认映射到 WSL 而非 Git Bash | Windows 统一使用 PowerShell 运行 `.\install.ps1` |

---

## 5. 一键交给目标机器 Antigravity 执行的迁移提示词（分端版）

### macOS / Linux 专用提示词
```text
请帮我把 antigravity-gemini4-kit 迁移并落到本机（macOS / Linux）：
1. 克隆 https://github.com/reworld/antigravity-gemini4-kit.git 到本地并运行 ./install.sh。
2. 运行 agy-doctor，结合本机 ~/.gemini/config/ 与 ~/.agents/skills/，对照 docs/MIGRATION_GUIDE.md 给我出一份清理与项目级 Skill 隔离清单（重复 MCP、重复 Skill、高噪音插件、陈旧权限及项目专属 Skill；发现疑似项目专属 Skill 时先查明来源与已注册项目归属，不要未经我确认直接删文件）。
3. 等我确认后执行清理，再复跑 agy-doctor、安全守卫与 render-preview 验收，确认 0 错误。
```

### Windows 专用提示词
```text
请帮我把 antigravity-gemini4-kit 迁移并落到本机（Windows）：
1. 克隆 https://github.com/reworld/antigravity-gemini4-kit.git 到本地，在 PowerShell 中运行 .\install.ps1（自动识别真实 Python 3.9+ 避开 Microsoft Store python3 占位符、生成 %USERPROFILE%\.local\bin\*.cmd 包装器并修补本地 hooks.json；不要使用 WSL bash）。
2. 运行 agy-doctor，结合本机 %USERPROFILE%\.gemini\config\ 与 %USERPROFILE%\.agents\skills\，对照 docs/MIGRATION_GUIDE.md 给我出一份清理与项目级 Skill 隔离清单（重复 MCP、重复 Skill、高噪音插件、陈旧权限及项目专属 Skill；发现疑似项目专属 Skill 时先查明来源与本地项目路径，确认有价值再建议下沉，不要未经我确认直接删文件）。
3. 等我确认后执行清理，再复跑 agy-doctor、安全守卫与 render-preview html 验收，确认 0 错误（如刚安装或修改 hooks.json，新 Hook 将在下一条消息或新会话生效）。
```
