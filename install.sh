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

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Install the Antigravity + Gemini 4 workflow plugin, CLI tools, hooks, and optional skills.

Options:
  --plugin-only   Install only the gemini4-workflow plugin and CLIs (skip grill-me & research).
  --force         Overwrite existing optional skills in ~/.agents/skills if present.
  --dry-run       Show planned actions without modifying any files.
  -h, --help      Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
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

echo "==> Installing ${PLUGIN_NAME} into ${PLUGIN_DEST}"
run mkdir -p "${PLUGIN_DEST}" "${BIN_DEST}" "$(dirname "${CONFIG_JSON}")"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] sync ${REPO_DIR}/plugin/ -> ${PLUGIN_DEST}/"
else
  rm -rf "${PLUGIN_DEST}"
  mkdir -p "${PLUGIN_DEST}"
  cp -R "${REPO_DIR}/plugin/." "${PLUGIN_DEST}/"
  find "${PLUGIN_DEST}" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
  find "${PLUGIN_DEST}" -name ".DS_Store" -delete 2>/dev/null || true
  chmod +x "${PLUGIN_DEST}/scripts/"*.py
fi

echo "==> Symlinking CLI tools into ${BIN_DEST}"
run ln -sf "${PLUGIN_DEST}/scripts/render_preview.py" "${BIN_DEST}/render-preview"
run ln -sf "${PLUGIN_DEST}/scripts/agy_doctor.py" "${BIN_DEST}/agy-doctor"
run ln -sf "${PLUGIN_DEST}/scripts/clip_save.py" "${BIN_DEST}/clip-save"
run ln -sf "${PLUGIN_DEST}/scripts/handoff_init.py" "${BIN_DEST}/handoff-init"

echo "==> Enabling plugin in ${CONFIG_JSON}"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] merge plugins.${PLUGIN_NAME}.enabled=true into ${CONFIG_JSON}"
else
  python3 - "${CONFIG_JSON}" "${PLUGIN_NAME}" <<'PY'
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
        echo "[dry-run] install ${skill} -> ${SKILLS_DEST}/${skill}"
      else
        rm -rf "${SKILLS_DEST}/${skill}"
        cp -R "${REPO_DIR}/skills-optional/${skill}" "${SKILLS_DEST}/${skill}"
        echo "    Installed ${skill}"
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
  "${BIN_DEST}/agy-doctor" || true
fi

echo ""
echo "Done! Start a new Antigravity conversation for rules, skills, and hooks to take effect."
