# 架构与调优说明（Architecture）

[English](ARCHITECTURE.md) | **简体中文**

## 1. 与《5 Habits I changed when working with Gemini 4 Neon》的映射关系

| 原文习惯 | 核心痛点 | 本套件对应实现 |
| :--- | :--- | :--- |
| **1. 删除死板规则** | 历史禁令与当前请求冲突，白耗思考 token | [AGENTS.md](../plugin/rules/AGENTS.md) 仅 7 条通用准则（<300 tokens），用“匹配周边风格”替代硬性禁令 |
| **2. 工具规则只写一次 + 输出受控** | 提示词与工具描述重复，大段 stdout 污染上下文 | 3 个 CLI 均自带强类型 `argparse` 接口、明确报错与精简 JSON 输出；`PreToolUse` 安全守卫用确定性脚本替代口头反复叮嘱 |
| **3. 按需加载轻量 Skill** | 臃肿的项目文档和首轮全量 Skill 挤压有效上下文 | 全部技能采用“一句话触发边界 + 按需读取”；配 `agy-doctor` 持续监控超长 `SKILL.md` 与重复项 |
| **4. 视觉参考与验收闭环** | 文字描述 UI/排版误差大，交付前缺乏看图检查 | `render-preview` CLI + 轻量 `render-preview` Skill，一键产出 PNG 并强制 `read_file` 看图核验 |
| **5. 按重叠度治理上下文（`/compact` vs. 交接）** | 盲目压缩会丢细节，而同模块强行换会话又要冷启动重读文件 | `context_watch.py` + `phase-handoff` 按重叠度分流：同模块高重叠且历史干净优先原地 `/compact`；新模块、跨阶段或清试错噪音则走 `.handoff/CURRENT.md` 换干净会话 |

---

## 2. Hooks 生命周期设计

配置文件位于 `plugin/hooks.json`，严格遵循 Antigravity 原生插件规范（置于插件根目录，运行目录为插件根）。

### 2.1 `PreToolUse` 安全守卫（`scripts/safety_guard.py`）
* **匹配器**：`run_command`
* **性能**：纯 Python 标准库，单次执行约 15–25ms。
* **分级策略**：
  * `deny`（硬拦截）：递归删除根目录 `/`、家目录 `~` / `$HOME` / `$env:USERPROFILE`、盘符根目录（如 `Remove-Item -Recurse -Force C:\`、`rd /s /q C:\`），以及 `mkfs.*`、`dd ... of=/dev/disk`、`format C:`。
  * `force_ask`（强制弹窗，即使开启了 `EAGER` 自动执行也必须人工确认）：`git push --force/-f/--force-with-lease`、`git reset --hard`、`git clean -fd`、`curl/wget ... | sh/bash/zsh`、PowerShell `iwr/irm ... | iex/Invoke-Expression`、`chmod -R 777`、递归删除 `~/.gemini` 或 `~/.agents`（含 PowerShell `Remove-Item -Recurse`）。
  * `allow`（放行）：其余全部正常命令，零额外打扰。

### 2.2 `PreInvocation` 上下文体量与阶段感知（`scripts/context_watch.py`）
* **读取信号**：本地直接统计 `transcript_full.jsonl`（回退 `transcript.jsonl`）字节数、用户对话轮数以及 `lastUserInput` 是否包含切阶段意图（如“方案已确认”、“设计已定稿”、“开始实现”、“进入下一阶段”、“写复盘”等）。
* **静默与防刷屏机制**：
  * 低于 `450 KB` 时直接返回 `{}`（零 token 注入、不触动 Prompt Cache）。
  * 同一阶段内处于 `450 KB – 900 KB` 的常规细节迭代同样返回 `{}`，保护热缓存。
  * 每个触发档位（切阶段提醒 / Level 1 / Level 2）通过 `<system-temp>/agy-ctx-watch-<conversationId>.json`（`tempfile.gettempdir()`）记录，**同一会话每档最多触发一次**，绝不反复刷屏。
* **环境变量调优**（默认已针对 Gemini 4 Neon 1M 窗口与 ~500k 兜底经验校准）：

| 环境变量 | 默认值 | 含义 |
| :--- | :--- | :--- |
| `AGY_CTX_PHASE_BYTES` | `450000`（~130k tokens） | 启用切阶段感知的最低会话体积 |
| `AGY_CTX_PHASE_TURNS` | `6` | 启用切阶段感知的最低用户轮数 |
| `AGY_CTX_MODERATE_BYTES` | `900000`（~260k tokens） | Level 1 温和提醒阈值（收尾当前里程碑后评估交接） |
| `AGY_CTX_REMIND_DELTA_BYTES` | `300000`（~85k tokens） | Level 1 触发后再增长该体积且尚未更新 `.handoff/CURRENT.md` 时，补发至多 1 次防稀释短提醒 |
| `AGY_CTX_HEAVY_BYTES` | `1600000`（~450k tokens） | Level 2 强建议交接阈值（贴近 500k 线，避免中途压缩） |

### 2.3 `Stop` 交接兜底守卫（`scripts/handoff_guard.py`）
* **触发时机**：仅在正常结束本轮（`terminationReason == "NO_TOOL_CALL"`）且 `continuationActive` 为 `false` 时执行。
* **解决痛点**：防止模型口头建议“新开干净会话”，却忘了先运行 `handoff-init` 落盘 `.handoff/CURRENT.md`，导致新会话起步扑空。
* **实现与防误报/防死循环保障**：
  * 仅从 `transcript.jsonl` 末尾读取最后 `64 KB` 定位最新最终回复（纯标准库，耗时 <15ms）。
  * 匹配前自动剔除代码块、行内代码、Markdown 引用块与单行引号引用，避免讨论交接机制本身时触发误报，并放行明确的前置下一步确认提问。
  * **仅当**正文存在直接可操作的新开会话建议 **且** 工作区不存在在本会话期间更新过的 `.handoff/CURRENT.md` 时，返回 `{"decision": "continue", "reason": ...}`。
  * 严格检查 `continuationActive` 杜绝死循环；异常或非正常终止一律 fail-open 返回 `{}`。

---

## 3. 上下文路由与阶段交接生命周期（`.handoff/CURRENT.md`）

1. **按重叠度分流（`/compact` vs. Handoff）**：
   * **高重叠 + 历史干净**（上下文偏重，但下一步仍在同一模块紧密续做）：留在当前会话，建议执行 `/compact`（附聚焦保留要点），保住细粒度工作记忆并省去冷启动重读文件。
   * **低重叠 / 新模块 / 跨阶段 / 强试错噪音**：走 `phase-handoff` 写 `.handoff/CURRENT.md` 换新会话，彻底隔绝无关代码与走偏的旧假设，防止上下文污染。
2. **先确认下一步方向再自动分流**：当用户尚未明确下一步要做什么时，`phase-handoff` 会在同一轮内先通过 `ask_question` 弹出 2–3 个具体推荐项 + “暂时没想好”阶段沉淀项 + UI 自带 `Other` 手动输入（若已明确则跳过提问），并根据选择自动路由到原地 `/compact`、已确认 `handoff-init` 或 `--tbd` 阶段沉淀。
3. **单一活跃文件**：每个工作区始终维护唯一的 `.handoff/CURRENT.md`，避免多个带日期文件导致新会话不知该读哪一份。
4. **详实本期笔记 + 差异化下期衔接**：`handoff-init` 接受 `--goal`、`--note`、`--decision`、`--key-file`、`--verified`、`--risk`、`--next` 以及 `--tbd` / `--candidate`（按输入自动适配中英文模板，或显式传 `--lang zh|en`）。无论下一步是否已定，本期任务笔记都保持同样详实；`--tbd` 模式下会自动生成候选方向清单与“先恢复上下文、暂不动代码”的安全 `suggestedOpener`。
5. **增量更新与自动归档**：当 `.handoff/CURRENT.md` 已存在时，再次调用 `handoff-init` 会：
   * 先把上一版原样备份到 `.handoff/archive/YYYYMMDD-HHMMSS-<旧主题>.md`；
   * 自动兼容新旧版模板（`## 2.` / `## 3.`），提取并合并去重上一版已锁定决策（如需清空重来可传 `--replace-decisions`）；
   * 自动输出适配当前模式的 `suggestedOpener`。
