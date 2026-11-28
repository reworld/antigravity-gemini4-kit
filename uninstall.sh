#!/usr/bin/env bash
set -euo pipefail

PLUGIN_NAME="gemini4-workflow"
PLUGIN_DEST="${HOME}/.gemini/config/plugins/${PLUGIN_NAME}"
CONFIG_JSON="${HOME}/.gemini/config/config.json"
SKILLS_DEST="${HOME}/.agents/skills"
BIN_DEST="${HOME}/.local/bin"

REMOVE_OPTIONAL=0

usage() {
  cat <<'EOF'
Usage: ./uninstall.sh [--remove-optional-skills]

Uninstall the gemini4-workflow plugin, hooks, and CLI symlinks.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --remove-optional-skills) REMOVE_OPTIONAL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

echo "==> Removing plugin directory ${PLUGIN_DEST}"
rm -rf "${PLUGIN_DEST}"

echo "==> Removing CLI symlinks from ${BIN_DEST}"
rm -f "${BIN_DEST}/render-preview" "${BIN_DEST}/agy-doctor" "${BIN_DEST}/clip-save" "${BIN_DEST}/handoff-init" \
      "${BIN_DEST}/render-preview.cmd" "${BIN_DEST}/agy-doctor.cmd" "${BIN_DEST}/clip-save.cmd" "${BIN_DEST}/handoff-init.cmd"

find_python() {
  local cand
  for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; assert sys.version_info >= (3, 9)' >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
  if command -v py >/dev/null 2>&1 && py -3 -c 'import sys; assert sys.version_info >= (3, 9)' >/dev/null 2>&1; then
    echo "py -3"
    return 0
  fi
  echo "ERROR: No usable Python 3.9+ found." >&2
  exit 1
}

if [[ -f "${CONFIG_JSON}" ]]; then
  echo "==> Removing ${PLUGIN_NAME} entry from ${CONFIG_JSON}"
  PYTHON_CMD="$(find_python)"
  ${PYTHON_CMD} - "${CONFIG_JSON}" "${PLUGIN_NAME}" <<'PY'
import json, shutil, sys
from pathlib import Path

cfg_path = Path(sys.argv[1])
plugin_name = sys.argv[2]
shutil.copy2(cfg_path, cfg_path.with_suffix(".json.bak"))
data = json.loads(cfg_path.read_text(encoding="utf-8"))
plugins = data.get("plugins")
if isinstance(plugins, dict) and plugin_name in plugins:
    del plugins[plugin_name]
    cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Removed {plugin_name} from {cfg_path}.")
PY
fi

if [[ "$REMOVE_OPTIONAL" -eq 1 ]]; then
  echo "==> Removing optional skills (grill-me, research) from ${SKILLS_DEST}"
  rm -rf "${SKILLS_DEST}/grill-me" "${SKILLS_DEST}/research"
fi

echo "Uninstalled cleanly. Start a new Antigravity conversation to apply."
