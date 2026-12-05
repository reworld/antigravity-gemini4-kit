# Architecture & Tuning Guide

**English** | [简体中文](ARCHITECTURE.zh-CN.md)

## 1. Mapping to *"5 Habits I changed when working with Gemini 4 Neon"*

| Habit | Pain Point | Implementation in This Kit |
| :--- | :--- | :--- |
| **1. Delete rigid rules** | Legacy bans clash with current requests and waste reasoning tokens | [AGENTS.md](../plugin/rules/AGENTS.md) stays within 7 concise guidelines (<300 tokens), preferring local conventions over hard bans |
| **2. Define tool rules once + control output** | Repeated tool instructions and huge stdout logs pollute context | All 3 CLIs provide typed `argparse` flags, clear errors, and compact JSON output; `PreToolUse` safety guard replaces repeated verbal warnings with deterministic checks |
| **3. Load lightweight skills on demand** | Bloated project docs and verbose Turn-1 skills crowd working memory | Every skill uses one-sentence trigger boundaries and on-demand reading; `agy-doctor` continuously audits oversized `SKILL.md` files and duplicates |
| **4. Visual references & self-inspection** | Text descriptions miss layout/alignment defects before delivery | `render-preview` CLI + lean `render-preview` skill renders deliverables to PNG for direct `read_file` verification |
| **5. Context hygiene over blind compaction** | Blind mid-task compaction loses details, while forcing a fresh session mid-module wastes cold-start reads | `context_watch.py` + `phase-handoff` route by overlap: `/compact` in place for high-overlap same-module continuation with clean history; `.handoff/CURRENT.md` fresh-session handoff for new/different modules, major phase shifts, or noisy debug history |

---

## 2. Lifecycle Hooks Design

Configured in `plugin/hooks.json` following Antigravity's native plugin spec (root of plugin directory; commands execute with plugin root as working directory).

### 2.1 `PreToolUse` Safety Guard (`scripts/safety_guard.py`)
* **Matcher**: `run_command`
* **Latency**: Pure Python stdlib (~15–25ms per call).
* **Policy tiers**:
  * `deny` (hard block): recursive deletion of `/`, `~` / `$HOME` / `$env:USERPROFILE`, or drive roots (`Remove-Item -Recurse -Force C:\`, `rd /s /q C:\`), plus `mkfs.*`, `dd ... of=/dev/disk`, `format C:`.
  * `force_ask` (explicit confirmation even under `EAGER` auto-execution): `git push --force/-f/--force-with-lease`, `git reset --hard`, `git clean -fd`, `curl/wget ... | sh/bash/zsh`, PowerShell `iwr/irm ... | iex/Invoke-Expression`, `chmod -R 777`, and recursive deletion inside `~/.gemini` or `~/.agents` (POSIX and PowerShell).
  * `allow`: all normal commands pass silently.

### 2.2 `PreInvocation` Context & Phase Watcher (`scripts/context_watch.py`)
* **Signals**: Locally measures `transcript_full.jsonl` (fallback `transcript.jsonl`) byte size, user turn count, and whether `lastUserInput` indicates a phase transition (e.g., "design approved", "spec finalized", "start implementing", "next phase", "move to testing", etc.).
* **Silence & anti-spam guarantees**:
  * Below `450 KB`: returns `{}` (zero tokens injected, warm prompt cache untouched).
  * Within `450 KB – 900 KB` during same-phase edits: returns `{}` to preserve hot cache.
  * Each trigger level (phase hint / Level 1 / Level 2) is tracked in `<system-temp>/agy-ctx-watch-<conversationId>.json` (`tempfile.gettempdir()`) and fires **at most once per conversation**.
* **Environment tuning** (calibrated for Gemini 4 Neon's 1M context window and ~500k compaction threshold):

| Env Var | Default | Meaning |
| :--- | :--- | :--- |
| `AGY_CTX_PHASE_BYTES` | `450000` (~130k tokens) | Minimum transcript size to enable phase-shift detection |
| `AGY_CTX_PHASE_TURNS` | `6` | Minimum user turns to enable phase-shift detection |
| `AGY_CTX_MODERATE_BYTES` | `900000` (~260k tokens) | Level 1 gentle reminder (evaluate handoff once current milestone closes) |
| `AGY_CTX_REMIND_DELTA_BYTES` | `300000` (~85k tokens) | Single anti-dilution nudge if transcript grows this much past Level 1 without updating `.handoff/CURRENT.md` |
| `AGY_CTX_HEAVY_BYTES` | `1600000` (~450k tokens) | Level 2 strong handoff recommendation (approaching 500k ceiling) |

### 2.3 `Stop` Handoff Guard (`scripts/handoff_guard.py`)
* **Trigger**: Runs on normal turn completion (`terminationReason == "NO_TOOL_CALL"`) when `continuationActive` is `false`.
* **Goal**: Prevents empty "start a fresh session" advice when `.handoff/CURRENT.md` was never written or updated in the current session.
* **Mechanism & safety**:
  * Reads only the last `64 KB` of `transcript.jsonl` to inspect the latest final `PLANNER_RESPONSE` (<15ms, pure stdlib).
  * Strips fenced code blocks, inline code, blockquotes, and short quoted literals before matching so meta-discussions about the handoff mechanism never trigger false positives, and allows explicit pre-handoff next-step confirmation questions.
  * Fires `{"decision": "continue", "reason": ...}` **only** when the actionable reply advises opening a fresh/new session AND no `.handoff/CURRENT.md` was created/updated since the session started.
  * Checks `continuationActive` so it can never loop; fails open (`{}`) on any non-normal stop or parse error.

---

## 3. Context Routing & Handoff Lifecycle (`.handoff/CURRENT.md`)

1. **Overlap-based routing (`/compact` vs. Handoff)**:
   * **High overlap + clean history** (continuing the same tightly coupled module when context grows heavy): stay in the current session and recommend `/compact` with brief focus bullets—preserving fine-grained working memory and avoiding cold-start re-reads.
   * **Low overlap / module or phase shift / noisy dead-end debug history**: hand off to a fresh session via `.handoff/CURRENT.md` so stale code or abandoned hypotheses cannot pollute the next task.
2. **Interactive next-step confirmation**: When the next phase is not yet stated by the user, `phase-handoff` calls `ask_question` first (2–3 concrete recommendations, a "Not decided yet" checkpoint option, plus the UI's built-in `Other` custom input) within the same turn—skipping the prompt if the user already specified the next step—and routes the result to `/compact`, confirmed `handoff-init`, or `--tbd` checkpoint accordingly.
3. **Single canonical file**: Every workspace maintains one `.handoff/CURRENT.md` so fresh sessions never guess which dated file is authoritative.
4. **One-shot write with thorough session notes & tailored next-phase framing**: `handoff-init` accepts `--goal`, `--note`, `--decision`, `--key-file`, `--verified`, `--risk`, `--next`, plus `--tbd` / `--candidate` (auto-detecting English vs. Chinese, or accepting `--lang en|zh`). Both confirmed and TBD modes preserve equally detailed session notes, while `--tbd` writes candidate directions and a restore-context-only `suggestedOpener` so the fresh session waits before editing code.
5. **Incremental updates & automatic archiving**: When `.handoff/CURRENT.md` already exists, `handoff-init`:
   * Archives the prior version verbatim to `.handoff/archive/YYYYMMDD-HHMMSS-<old-topic>.md`.
   * Extracts and deduplicates prior locked decisions automatically across both v1 (`## 2.`) and v2 (`## 3.`) templates (pass `--replace-decisions` to start fresh).
   * Returns a ready-to-paste `suggestedOpener` for the new conversation.
