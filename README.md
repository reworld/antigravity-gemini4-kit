# Antigravity + Gemini 4 Neon Workflow Kit

**English** | [简体中文](README.zh-CN.md)

A lean context-engineering and workflow automation kit for **Google Antigravity** and **Gemini 4 Neon**, with one-command installation across **macOS, Linux, and Windows** (and both English & Chinese skill packs).

Inspired by Philipp Schmid's (`@_philschmid`, Google DeepMind Staff Engineer) *"5 Habits I changed when working with Gemini 4 Neon"*, engineered on top of Antigravity's native plugins, lifecycle hooks, and on-demand skills:

1. **Subtract rules instead of stacking bans**: Global rules stay under one screen (~250–300 tokens) with zero rigid style bans and zero rule conflicts.
2. **State tool interfaces once with controlled output**: Every CLI provides typed `argparse` flags, actionable errors, and compact JSON output instead of dumping raw logs into the conversation.
3. **Load lightweight skills on demand & isolate by project**: Core workflows live in lean on-demand skills; project-specific skills stay scoped under `<project>/.agents/skills/`.
4. **Make visual self-inspection muscle memory**: Built-in zero-dependency `render-preview` CLI renders HTML/URLs, PDFs, Office docs, and Markdown to PNG for direct image inspection.
5. **Overlap-aware context routing (`/compact` vs. phase handoff)**: Dual-signal `PreInvocation` context/phase hook routes heavy sessions by overlap—recommending in-place `/compact` for high-overlap same-module continuation (with clean history) and one-shot `.handoff/CURRENT.md` fresh-session handoffs for new/unrelated modules, major phase shifts, or noisy dead-end debugging.

---

## What's Included

| Layer | Components | Path | Purpose |
| :--- | :--- | :--- | :--- |
| **Global Rules** | `AGENTS.md` | `plugin/rules/AGENTS.md` | 7 concise cross-session principles under one screen (confirm external/destructive writes, monitor long jobs, verify primary sources, match local style, visually inspect deliverables, proactive handoff, concise replies) |
| **Lifecycle Hooks** | `safety_guard.py`<br>`context_watch.py`<br>`handoff_guard.py` | `plugin/hooks.json`<br>`plugin/scripts/` | `PreToolUse`: hard-blocks root/home/disk wipes (POSIX + Windows PowerShell/CMD) and forces confirmation on `git push --force`, `git reset --hard`, `curl \| bash`, `irm \| iex`, etc.<br>`PreInvocation`: silent context-size & phase-shift watcher (450 KB phase check / 900 KB gentle nudge / 1.6 MB strong nudge)<br>`Stop`: prevents empty "start a fresh session" advice when `.handoff/CURRENT.md` wasn't written (ignores quoted examples/code blocks) |
| **Core Skills** | `phase-handoff`<br>`render-preview` | `plugin/skills/`<br>`locales/zh-CN/plugin/skills/` | Overlap-aware context routing (`/compact` for high-overlap same-module work vs. `ask_question` + one-shot `.handoff/CURRENT.md` / `--tbd` checkpoint for module/phase shifts), plus unified visual preview verification (English default; `--lang zh` / `-Lang zh` for Chinese) |
| **Global CLIs** | `render-preview`<br>`agy-doctor`<br>`handoff-init` | `~/.local/bin/` (symlinks on macOS/Linux; `.cmd` wrappers on Windows) | 3 zero-dependency Python 3 stdlib CLIs usable directly from terminal or agent tool calls |
| **Optional Skills** | `grill-me`<br>`research` | `skills-optional/`<br>`locales/zh-CN/skills-optional/` | Decision-tree frontier grilling and primary-source research skills adapted from `mattpocock/skills` (MIT) for Antigravity |

---

## Quick Install

### Option 1: Local One-Command Install (30 seconds)

#### macOS / Linux
```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh              # English skills (default)
# ./install.sh --lang zh  # Simplified Chinese skills
```

Common flags:
* `./install.sh --lang zh` — install Simplified Chinese `SKILL.md` files (default: `en`)
* `./install.sh --dry-run` — preview planned actions without changing files
* `./install.sh --plugin-only` — install only the `gemini4-workflow` plugin and 3 CLIs (skip `grill-me` / `research`)
* `./install.sh --force` — overwrite existing `grill-me` / `research` in `~/.agents/skills`
* `./uninstall.sh` — uninstall plugin, hooks, and CLI links (add `--remove-optional-skills` to remove optional skills too)

#### Windows (PowerShell, Recommended)
```powershell
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
.\install.ps1              # English skills (default)
# .\install.ps1 -Lang zh   # Simplified Chinese skills
```

Common flags:
* `.\install.ps1 -Lang zh` — install Simplified Chinese `SKILL.md` files (default: `en`)
* `.\install.ps1 -DryRun` — preview planned actions without changing files
* `.\install.ps1 -PluginOnly` — install only the plugin and 3 `.cmd` CLIs (skip `grill-me` / `research`)
* `.\install.ps1 -Force` — overwrite existing `grill-me` / `research`
* `.\uninstall.ps1` — uninstall plugin, hooks, and `.cmd` wrappers (add `-RemoveOptionalSkills` to remove optional skills too)

> **Automatic Windows adaptation**: `install.ps1` detects a real Python 3.9+ interpreter (skipping Microsoft Store `WindowsApps\python3.exe` aliases), rewrites the installed `hooks.json` to use that absolute Python path, and creates PowerShell-ready `.cmd` wrappers in `%USERPROFILE%\.local\bin\`. Running `./install.sh` inside Git Bash performs the same Windows fixes automatically (do **not** run via WSL `bash`).

The installer backs up `~/.gemini/config/config.json` to `config.json.bak`, enables `gemini4-workflow`, and runs `agy-doctor` automatically. **Start a new Antigravity conversation for rules, skills, and hooks to take effect.**

---

### Option 2: Let Antigravity Migrate & Audit Automatically (OS-Specific Prompts)

Copy the prompt matching your machine's OS into Antigravity:

#### macOS / Linux Prompt
> Please migrate and set up `antigravity-gemini4-kit` on this machine (macOS / Linux):
> 1. Clone `https://github.com/reworld/antigravity-gemini4-kit.git` locally and run `./install.sh` (pass `--lang zh` if you prefer Chinese skills).
> 2. Run `agy-doctor` and audit `~/.gemini/config/` and `~/.agents/skills/` against `docs/MIGRATION_GUIDE.md` for duplicate MCPs, duplicate skills, high-noise plugins, bloated permission grants, and project-specific skills (trace the origin and matching registered project for any suspected project-specific skill).
> 3. Present the cleanup and migration plan for my confirmation before deleting or moving any files; after I confirm, execute the cleanup and re-run `agy-doctor`, the safety guard check, and a `render-preview` smoke test.

#### Windows Prompt
> Please migrate and set up `antigravity-gemini4-kit` on this machine (Windows):
> 1. Clone `https://github.com/reworld/antigravity-gemini4-kit.git` locally and run `.\install.ps1` in PowerShell (pass `-Lang zh` if you prefer Chinese skills; do not use WSL bash — `install.ps1` automatically skips Microsoft Store `python3` stubs, patches `hooks.json` with the real Python path, and generates `%USERPROFILE%\.local\bin\*.cmd` wrappers).
> 2. Run `agy-doctor` and audit `%USERPROFILE%\.gemini\config\` and `%USERPROFILE%\.agents\skills\` against `docs/MIGRATION_GUIDE.md` for duplicate MCPs, duplicate skills, high-noise plugins, bloated permission grants, and project-specific skills (trace the origin and matching local project path before recommending relocation).
> 3. Present the cleanup and migration plan for my confirmation before deleting or moving any files; after I confirm, execute the cleanup and verify with `agy-doctor`, the safety guard test, and `render-preview html` (note: newly installed or edited `hooks.json` takes effect on the next user turn or a fresh conversation).

---

## Daily CLI Reference

### 1. Configuration Health Audit
```bash
agy-doctor                # Human-readable audit report
agy-doctor --json         # Compact JSON for agent inspection
agy-doctor --strict       # Exit non-zero on errors or warnings
```

### 2. Visual Preview Verification (HTML / PDF / Office / Markdown)
```bash
render-preview html ./demo.html --viewport both --full-page
render-preview html http://127.0.0.1:5173 --viewport desktop --wait-ms 2000
render-preview pdf ./report.pdf --pages 1-5 --dpi 144
render-preview doc ./report.docx --pages 1-5
```
* Full-page HTML capture uses local Chrome / Edge + Node 20+ native CDP (no Playwright required; works on macOS, Linux, and Windows).
* PDF rendering prefers `pdftoppm` (`brew install poppler` / `apt install poppler-utils` / `winget install oschwartz10612.Poppler`), falling back to native macOS PDFKit.
* Office documents (`.docx` / `.pptx` / `.xlsx`) use LibreOffice (`brew install --cask libreoffice` / `winget install TheDocumentFoundation.LibreOffice`) for full multi-page rendering, falling back to QuickLook on macOS.

### 3. One-Shot Phase Handoff
```bash
# Confirmed next step (after confirming direction via ask_question when unspecified)
handoff-init \
  --topic "Auth token refactor" \
  --from-phase "Design" \
  --to-phase "Implementation" \
  --goal "Refactor JWT refresh flow while preserving backwards compatibility" \
  --note "Audited token lifecycle and finalized rotation schema in docs/auth-spec.md" \
  --decision "Rotate refresh tokens on every use with a dedicated revocation table" \
  --key-file "src/auth/token.ts (token issuer and verifier)" \
  --verified "Existing auth integration suite 24/24 passing" \
  --next "Implement token rotation and add concurrent refresh unit tests"

# Checkpoint mode when the user has not decided the next step yet (--tbd)
handoff-init \
  --topic "Auth token refactor" \
  --from-phase "Design" \
  --goal "Refactor JWT refresh flow while preserving backwards compatibility" \
  --note "Audited token lifecycle and finalized rotation schema in docs/auth-spec.md" \
  --decision "Rotate refresh tokens on every use with a dedicated revocation table" \
  --key-file "src/auth/token.ts (token issuer and verifier)" \
  --verified "Existing auth integration suite 24/24 passing" \
  --tbd \
  --candidate "Implement refresh token rotation and unit tests" \
  --candidate "Add migration script and rollout feature flag first"
```
* Maintains a single canonical `.handoff/CURRENT.md` per workspace, auto-archiving prior versions to `.handoff/archive/` while merging prior locked decisions.
* Keeps session notes (`--note`) equally thorough in both modes, while adapting next-phase actions and `suggestedOpener` (`--tbd` emits a safe restore-context-only opener so the fresh session waits before editing code).
* Automatically matches English or Chinese output based on your input (or pass `--lang en` / `--lang zh`).

---

## Detailed Documentation

* [Migration & Cleanup Guide (`docs/MIGRATION_GUIDE.md`)](docs/MIGRATION_GUIDE.md) | [中文版](docs/MIGRATION_GUIDE.zh-CN.md)
* [Architecture & Tuning (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md) | [中文版](docs/ARCHITECTURE.zh-CN.md)

---

## License & Acknowledgments

* Core plugin, scripts, and documentation are released under the [MIT License](LICENSE).
* `skills-optional/grill-me` and `skills-optional/research` are adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT License), retaining original `LICENSE.txt` files in each directory.
* Core workflow methodology inspired by Philipp Schmid (`@_philschmid`) on Gemini 4 Neon context engineering.
