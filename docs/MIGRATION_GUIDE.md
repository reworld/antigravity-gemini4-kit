# 跨机器迁移与实施指南（Migration Guide）

本文档用于把 `antigravity-gemini4-kit` 完整落地到另一台装有 Antigravity 的电脑（macOS 或 Linux），并顺带清理目标机器的上下文冗余。

---

## 1. 环境前置要求

| 能力 | 最低依赖 | 可选增强 |
| :--- | :--- | :--- |
| 核心插件、Hooks、`agy-doctor`、`handoff-init`、`clip-save` | Python 3.9+（仅用标准库） | 无 |
| `render-preview html`（全页高清截图） | 本机 Chrome / Chromium + Node 20+（内置 `WebSocket` / `fetch`） | 无（零 Playwright 依赖） |
| `render-preview pdf` | macOS 原生 `swift`（PDFKit）或 Linux `pdftoppm` | `brew install poppler` |
| `render-preview doc`（Word/PPT/Excel） | macOS 原生 `qlmanage`（首页预览） | `brew install --cask libreoffice`（启用完整多页高清渲染） |
| `clip-web`（Chrome 图文剪藏） | `~/.gemini/config/mcp_config.json` 已配 `chrome-devtools` MCP | Chrome 开启远程调试或 `--autoConnect` |

---

## 2. 标准 4 步实施流程

### 第一步：安装套件
```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh
```

确认 `~/.local/bin` 已加入 shell `PATH`（若未加入，把 `export PATH="$HOME/.local/bin:$PATH"` 写入 `~/.zshrc` 或 `~/.bashrc`）。

### 第二步：用 `agy-doctor` 体检目标机器
```bash
agy-doctor
```
重点处理以下 4 类常见问题：
1. **重复 MCP**：若 `~/.gemini/config/mcp_config.json` 与 `~/.gemini/config/plugins/*/mcp_config.json` 配了同名服务（如同时手动配了 `context7` 又装了 `context7` 插件），删除手动配置中的重复项。
2. **重复 Skill**：若 `~/.agents/skills/` 与某个插件下出现同名 Skill，保留唯一来源（跨工具共用放 `~/.agents/skills/`，Antigravity 专属放插件内）。
3. **高噪音插件与平铺杂项**：
   * 若已单独在 `mcp_config.json` 配了 `chrome-devtools` MCP，可在 `config.json` 将 `chrome-devtools-plugin` 设为 `"enabled": false`（可立省 6 个超长首轮调试 Skill，且不影响控制 Chrome）。
   * 清理 `~/.agents/skills/` 下与 Antigravity 无关的第三方平台专用 Skill 或旧版平铺 `.md` 文件。
4. **陈旧权限**：清理 `~/.gemini/config/config.json` 中 `globalPermissionGrants.allow` 残留的历史一次性多行脚本授权。

### 第三步：把业务专属 Skill 下沉到项目根目录
遵循 Antigravity 的分层发现机制，**全局目录只留真正跨项目通用的技能（建议 ≤ 10 个）**：

```text
~/.agents/skills/                   # 跨项目通用（如 grill-me、research）
~/.gemini/config/plugins/           # 全局通用套件（如 gemini4-workflow、Office 套件）
<项目A>/.agents/skills/             # 仅在项目 A 及其子目录下自动加载
<项目B>/.agents/skills/             # 仅在项目 B 及其子目录下自动加载
```

> 提示：如果项目目录是 Git 仓库且不希望把个人 Skill 提交给团队，可在该项目 `.gitignore` 中加入 `.agents/skills/`；若希望团队共享，直接随仓库提交即可。

### 第四步：新开会话验收
打开一个新的 Antigravity 对话：
1. 确认首轮 Skill 列表精简且无重名。
2. 随便对一个本地 HTML 运行 `render-preview html <file> --viewport desktop --full-page`，确认输出 PNG 并能用 `read_file` 查看。
3. 确认高危命令守卫生效（测试 `echo '{"toolCall":{"name":"run_command","args":{"CommandLine":"git push --force"}}}' | python3 ~/.gemini/config/plugins/gemini4-workflow/scripts/safety_guard.py` 应输出 `force_ask`）。

---

## 3. Chrome DevTools MCP 参考配置（供 `clip-web` 使用）

如需在目标机器启用 `clip-web` 控制本机 Chrome 剪藏文章，可在 `~/.gemini/config/mcp_config.json` 中加入：

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": ["-y", "chrome-devtools-mcp@latest", "--autoConnect"]
    }
  }
}
```
*(若 `npx` 不在默认 PATH 中，请替换为绝对路径并在 `env.PATH` 中补齐 Node 路径。)*

---

## 4. 一键交给目标机器 Antigravity 执行的迁移提示词

直接把下面这段复制到新机器的 Antigravity 对话框里：

```text
请帮我把 antigravity-gemini4-kit 迁移并落到本机：
1. 克隆 https://github.com/reworld/antigravity-gemini4-kit.git 并运行 ./install.sh。
2. 运行 agy-doctor，结合本机 ~/.gemini/config/ 与 ~/.agents/skills/ 给我出一份清理与项目级 Skill 隔离清单（先列出方案，不要未经我确认直接删文件）。
3. 等我确认后执行清理，再复跑 agy-doctor 确认 0 错误。
```
