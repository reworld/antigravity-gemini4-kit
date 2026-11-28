#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_NAME="gemini4-workflow"
PLUGIN_DEST="${HOME}/.gemini/config/plugins/${PLUGIN_NAME}"
CONFIG_JSON="${HOME}/.gemini/config/config.json"
SKILLS_DEST="${HOME}/.agents/skills"
BIN_DEST="${HOME}/.local/bin"

INSTALL_OPTIONAL=1
FORCE_SKILLS=0
DRY_RUN=0
SKILL_LANG="en"

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Install the Antigravity + Gemini 4 workflow plugin, CLI tools, hooks, and optional skills.

Options:
  --lang <en|zh>  Language for installed SKILL.md files (default: en; also accepts zh-CN).
  --plugin-only   Install only the gemini4-workflow plugin and CLIs (skip grill-me & research).
  --force         Overwrite existing optional skills in ~/.agents/skills if present.
  --dry-run       Show planned actions without modifying any files.
  -h, --help      Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --lang)
      [[ $# -ge 2 ]] || { echo "Missing value for --lang (expected en or zh)" >&2; exit 1; }
      case "$2" in
        en|EN) SKILL_LANG="en" ;;
        zh|ZH|zh-CN|zh_CN) SKILL_LANG="zh" ;;
        *) echo "Unsupported --lang value: $2 (use en or zh)" >&2; exit 1 ;;
      esac
      shift 2
      ;;
    --plugin-only) INSTALL_OPTIONAL=0; shift ;;
    --force) FORCE_SKILLS=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

run() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

IS_WINDOWS=0
case "$(uname -s 2>/dev/null || echo "")" in
  MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;;
esac

find_python() {
  local cand
  for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; assert sys.version_info >= (3, 9)' >/dev/null 2>&1; then
        echo "$cand"
        return 0
      fi
    fi
  done
  if [[ "$IS_WINDOWS" -eq 1 ]] && command -v py >/dev/null 2>&1; then
    if py -3 -c 'import sys; assert sys.version_info >= (3, 9)' >/dev/null 2>&1; then
      echo "py -3"
      return 0
    fi
  fi
  echo "ERROR: No usable Python 3.9+ found (on Windows, prefer .\\install.ps1 or ensure real python is in PATH)." >&2
  exit 1
}

PYTHON_CMD="$(find_python)"
PYTHON_EXE="$(${PYTHON_CMD} -c 'import sys; print(sys.executable)')"
echo "==> Using Python: ${PYTHON_EXE}"

echo "==> Installing ${PLUGIN_NAME} (${SKILL_LANG}) into ${PLUGIN_DEST}"
run mkdir -p "${PLUGIN_DEST}" "${BIN_DEST}" "$(dirname "${CONFIG_JSON}")"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] sync ${REPO_DIR}/plugin/ -> ${PLUGIN_DEST}/"
  if [[ "$SKILL_LANG" == "zh" ]]; then
    echo "[dry-run] overlay ${REPO_DIR}/locales/zh-CN/plugin/ -> ${PLUGIN_DEST}/"
  fi
else
  rm -rf "${PLUGIN_DEST}"
  mkdir -p "${PLUGIN_DEST}"
  cp -R "${REPO_DIR}/plugin/." "${PLUGIN_DEST}/"
  if [[ "$SKILL_LANG" == "zh" && -d "${REPO_DIR}/locales/zh-CN/plugin" ]]; then
    cp -R "${REPO_DIR}/locales/zh-CN/plugin/." "${PLUGIN_DEST}/"
  fi
  find "${PLUGIN_DEST}" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
  find "${PLUGIN_DEST}" -name ".DS_Store" -delete 2>/dev/null || true
  chmod +x "${PLUGIN_DEST}/scripts/"*.py
  if [[ "$IS_WINDOWS" -eq 1 && -f "${PLUGIN_DEST}/hooks.json" ]]; then
    ${PYTHON_CMD} - "${PLUGIN_DEST}/hooks.json" "${PYTHON_EXE}" <<'PY'
import json, re, sys
from pathlib import Path

hooks_path = Path(sys.argv[1])
py_exe = sys.argv[2]
py_cmd = f'"{py_exe}"' if " " in py_exe else py_exe
data = json.loads(hooks_path.read_text(encoding="utf-8"))
for hook_cfg in data.values():
    if not isinstance(hook_cfg, dict):
        continue
    for phase in ("SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"):
        for entry in hook_cfg.get(phase, []) or []:
            sub = entry.get("hooks", [entry]) if isinstance(entry, dict) else []
            for h in sub:
                if isinstance(h, dict) and isinstance(h.get("command"), str):
                    h["command"] = re.sub(r"^python3(?=\s)", lambda _: py_cmd, h["command"])
hooks_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Patched {hooks_path} to use {py_exe}")
PY
  fi
fi

echo "==> Symlinking CLI tools into ${BIN_DEST}"
run ln -sf "${PLUGIN_DEST}/scripts/render_preview.py" "${BIN_DEST}/render-preview"
run ln -sf "${PLUGIN_DEST}/scripts/agy_doctor.py" "${BIN_DEST}/agy-doctor"
run ln -sf "${PLUGIN_DEST}/scripts/handoff_init.py" "${BIN_DEST}/handoff-init"

if [[ "$IS_WINDOWS" -eq 1 && "$DRY_RUN" -eq 0 ]]; then
  ${PYTHON_CMD} - "${BIN_DEST}" "${PLUGIN_DEST}/scripts" "${PYTHON_EXE}" <<'PY'
import sys
from pathlib import Path

bin_dir = Path(sys.argv[1])
scripts_dir = Path(sys.argv[2])
py_exe = sys.argv[3]
cli_map = {
    "render-preview": "render_preview.py",
    "agy-doctor": "agy_doctor.py",
    "handoff-init": "handoff_init.py",
}
for cli, py_name in cli_map.items():
    target = scripts_dir / py_name
    (bin_dir / f"{cli}.cmd").write_text(f'@echo off\r\n"{py_exe}" "{target}" %*\r\n', encoding="utf-8")
print(f"Created Windows .cmd wrappers in {bin_dir}")
PY
fi

echo "==> Enabling plugin in ${CONFIG_JSON}"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] merge plugins.${PLUGIN_NAME}.enabled=true into ${CONFIG_JSON}"
else
  ${PYTHON_CMD} - "${CONFIG_JSON}" "${PLUGIN_NAME}" <<'PY'
import json, shutil, sys
from pathlib import Path

cfg_path = Path(sys.argv[1])
plugin_name = sys.argv[2]

if cfg_path.exists():
    shutil.copy2(cfg_path, cfg_path.with_suffix(".json.bak"))
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
else:
    data = {}

plugins = data.setdefault("plugins", {})
entry = plugins.get(plugin_name, {})
if not isinstance(entry, dict):
    entry = {}
entry["enabled"] = True
plugins[plugin_name] = entry

cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Updated {cfg_path} (backup saved if existed).")
PY
fi

if [[ "$INSTALL_OPTIONAL" -eq 1 ]]; then
  echo "==> Installing optional universal skills (grill-me, research) into ${SKILLS_DEST}"
  run mkdir -p "${SKILLS_DEST}"
  for skill in grill-me research; do
    if [[ -d "${SKILLS_DEST}/${skill}" && "$FORCE_SKILLS" -eq 0 ]]; then
      echo "    Skipped ${skill} (already exists; pass --force to overwrite)"
    else
      if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] install ${skill} (${SKILL_LANG}) -> ${SKILLS_DEST}/${skill}"
      else
        rm -rf "${SKILLS_DEST}/${skill}"
        cp -R "${REPO_DIR}/skills-optional/${skill}" "${SKILLS_DEST}/${skill}"
        if [[ "$SKILL_LANG" == "zh" && -d "${REPO_DIR}/locales/zh-CN/skills-optional/${skill}" ]]; then
          cp -R "${REPO_DIR}/locales/zh-CN/skills-optional/${skill}/." "${SKILLS_DEST}/${skill}/"
        fi
        echo "    Installed ${skill} (${SKILL_LANG})"
      fi
    fi
  done
fi

case ":${PATH}:" in
  *":${BIN_DEST}:"*) ;;
  *)
    echo ""
    echo "NOTE: ${BIN_DEST} is not currently in your PATH. Add this to ~/.zshrc or ~/.bashrc:"
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
    ;;
esac

if [[ "$DRY_RUN" -eq 0 ]]; then
  echo ""
  echo "==> Running agy-doctor to verify your Antigravity configuration"
  ${PYTHON_CMD} "${PLUGIN_DEST}/scripts/agy_doctor.py" || true
fi

echo ""
echo "Done! Start a new Antigravity conversation for rules, skills, and hooks to take effect."
