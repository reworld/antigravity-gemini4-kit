# Cross-Machine Migration & Cleanup Guide

**English** | [简体中文](MIGRATION_GUIDE.zh-CN.md)

Use this guide to deploy `antigravity-gemini4-kit` onto another Antigravity machine (**macOS, Linux, or Windows**) and prune context bloat at the same time.

---

## 1. Environment Prerequisites

| Capability | Minimum Requirement | Optional Enhancement |
| :--- | :--- | :--- |
| Core plugin, Hooks, `agy-doctor`, `handoff-init` | Python 3.9+ (stdlib only; on Windows, install real Python and avoid Microsoft Store `python3` stubs) | None |
| `render-preview html` (full-page screenshots) | Local Chrome / Chromium / Edge + Node 20+ (built-in `WebSocket` / `fetch`) | None (zero Playwright dependency) |
| `render-preview pdf` | Native macOS `swift` (PDFKit) or `pdftoppm` | macOS `brew install poppler` / Linux `apt install poppler-utils` / Windows `winget install oschwartz10612.Poppler` |
| `render-preview doc` (Word/PPT/Excel) | Native macOS `qlmanage` (overview) or LibreOffice | macOS `brew install --cask libreoffice` / Windows `winget install TheDocumentFoundation.LibreOffice` |

---

## 2. Standard 4-Step Rollout

### Step 1: Install the Kit

**macOS / Linux:**
```bash
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
./install.sh              # or ./install.sh --lang zh
```
Ensure `~/.local/bin` is in your shell `PATH` (`export PATH="$HOME/.local/bin:$PATH"` in `~/.zshrc` or `~/.bashrc`).

**Windows (PowerShell, Recommended):**
```powershell
git clone https://github.com/reworld/antigravity-gemini4-kit.git
cd antigravity-gemini4-kit
.\install.ps1             # or .\install.ps1 -Lang zh
```
Ensure `%USERPROFILE%\.local\bin` is in your user `PATH` (if missing, `install.ps1` prints the one-line PowerShell command to add it).
> Note: Do **not** run `./install.sh` inside WSL `bash` on Windows—that writes to Linux `$HOME` instead of `C:\Users\<User>\.gemini`. Running `./install.sh` under Git Bash works and automatically generates `.cmd` wrappers and patches `hooks.json`.

### Step 2: Audit the Target Machine with `agy-doctor`
```bash
agy-doctor
```
Focus on these 5 common sources of context bloat or breakage:
1. **Duplicate MCP servers**: If `~/.gemini/config/mcp_config.json` and `~/.gemini/config/plugins/*/mcp_config.json` define the same server (e.g., manual `context7` + `context7` plugin), remove the duplicate manual entry.
2. **Duplicate skills**: If a skill appears in both `~/.agents/skills/` and a plugin, keep a single source of truth (cross-tool universal skills in `~/.agents/skills/`, Antigravity-specific skills inside plugins).
3. **High-noise plugins & stray files**:
   * If you already configure `chrome-devtools` MCP directly in `mcp_config.json`, set `"enabled": false` on `chrome-devtools-plugin` in `config.json` (instantly saves 6 verbose Turn-1 debugging skills without losing Chrome control).
   * Disable heavy document plugins (e.g., `gdocs`, `gsheets` with 300–500+ line `SKILL.md` files) when not used daily; re-enable whenever needed.
   * Clean up stray non-`SKILL.md` files or leftover hidden metadata folders (such as `.skill-learning/`) under `~/.agents/skills/`.
4. **Stale permission grants**: Prune historical multiline one-off script entries from `globalPermissionGrants.allow` in `~/.gemini/config/config.json`.
5. **Windows bare-`python3` hook alias (Windows only)**: If `agy-doctor` flags an active plugin hook invoking bare `python3` that resolves to `WindowsApps`, re-run `.\install.ps1` or replace `python3` in `hooks.json` with the absolute `python.exe` path.

### Step 3: Scope Project-Specific Skills to Project Roots
Leverage Antigravity's layered skill discovery—**keep global skills lean and truly cross-project (recommended: ≤ 10)**:

```text
~/.agents/skills/                   # Cross-project universal (e.g., grill-me, research)
~/.gemini/config/plugins/           # Global workflow plugins (e.g., gemini4-workflow)
<ProjectA>/.agents/skills/          # Auto-loaded only inside ProjectA and subdirectories
<ProjectB>/.agents/skills/          # Auto-loaded only inside ProjectB and subdirectories
```

> Tips:
> * Before moving or deleting a suspected project-specific skill, trace where it came from (e.g., migrated from `~/.codex/skills/` or another agent) and check `~/.gemini/config/projects/*.json` to locate its matching workspace so valuable skills are relocated rather than lost.
> * If the target project is a Git repo and you prefer not to commit personal skills, add `.agents/skills/` to that repo's `.gitignore`.

### Step 4: Verify in a Fresh Conversation
Open a new Antigravity session and check:
1. Turn-1 skill list is lean with zero duplicates.
2. Run `render-preview html <file> --viewport desktop --full-page` and inspect the PNG via `read_file`.
3. Verify the safety guard returns `force_ask`:
   * **macOS / Linux**:
     ```bash
     echo '{"toolCall":{"name":"run_command","args":{"CommandLine":"git push --force"}}}' | python3 ~/.gemini/config/plugins/gemini4-workflow/scripts/safety_guard.py
     ```
   * **Windows (PowerShell)**:
     ```powershell
     '{"toolCall":{"name":"run_command","args":{"CommandLine":"git push --force"}}}' | python "$env:USERPROFILE\.gemini\config\plugins\gemini4-workflow\scripts\safety_guard.py"
     ```

---

## 3. Windows Pitfalls Quick Reference

| Pitfall | Root Cause | Built-in Mitigation |
| :--- | :--- | :--- |
| Hook fails with `exit status 9009: Python was not found` | Windows `python3.exe` defaults to the Microsoft Store alias, or the hook runner uses a minimal `PATH` | `install.ps1` detects real `python.exe` and patches `hooks.json` to its absolute path; `agy-doctor` flags any remaining bare `python3` hook |
| Edited `hooks.json` still runs old hook in the same turn | Antigravity snapshots plugin hooks at the start of each user turn | Changes take effect on the next user message or in a new conversation |
| Typing `agy-doctor` in PowerShell says command not found | Windows does not execute extensionless Python files directly | `install.ps1` generates `*.cmd` wrappers in `%USERPROFILE%\.local\bin\` |
| `render-preview html --full-page` fails on Windows | Hardcoded macOS/Linux Chrome paths or `/tmp/` | Supports Windows Chrome / Edge paths and cross-platform `os.tmpdir()` |
| Accidentally running WSL `bash.exe` | `WindowsApps\bash.exe` maps to WSL instead of Git Bash | Always use PowerShell with `.\install.ps1` on Windows |

---

## 4. Copy-Paste Migration Prompts (by OS)

### macOS / Linux
```text
Please migrate and set up antigravity-gemini4-kit on this machine (macOS / Linux):
1. Clone https://github.com/reworld/antigravity-gemini4-kit.git locally and run ./install.sh.
2. Run agy-doctor and audit ~/.gemini/config/ and ~/.agents/skills/ against docs/MIGRATION_GUIDE.md to produce a cleanup and project-level skill isolation plan (duplicate MCPs, duplicate skills, high-noise plugins, stale permission grants, and project-specific skills; trace the origin and registered project path for suspected project-specific skills before recommending removal or relocation; do not delete any files before I confirm).
3. Once I confirm, execute the cleanup and verify with agy-doctor, the safety guard test, and render-preview so there are 0 errors.
```

### Windows
```text
Please migrate and set up antigravity-gemini4-kit on this machine (Windows):
1. Clone https://github.com/reworld/antigravity-gemini4-kit.git locally and run .\install.ps1 in PowerShell (automatically skips Microsoft Store python3 stubs, generates %USERPROFILE%\.local\bin\*.cmd wrappers, and patches hooks.json; do not use WSL bash).
2. Run agy-doctor and audit %USERPROFILE%\.gemini\config\ and %USERPROFILE%\.agents\skills\ against docs/MIGRATION_GUIDE.md to produce a cleanup and project-level skill isolation plan (duplicate MCPs, duplicate skills, high-noise plugins, stale permission grants, and project-specific skills; trace the origin and matching local project path before recommending relocation; do not delete any files before I confirm).
3. Once I confirm, execute the cleanup and verify with agy-doctor, the safety guard test, and render-preview html so there are 0 errors (newly installed or edited hooks.json takes effect on the next user turn or a fresh session).
```
