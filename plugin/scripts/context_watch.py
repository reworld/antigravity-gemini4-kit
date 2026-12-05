#!/usr/bin/env python3
"""Smart Antigravity PreInvocation context-weight & phase-shift watcher.

Signals (all computed locally in <10ms):
1. Transcript size calibrated to Gemini 4 Neon's 1M window & ~500k compaction ceiling:
   - Level 1 (MODERATE): >= 900 KB (~260k est. tokens) -> gentle overlap-based routing check (once).
   - Level 2 (HEAVY):    >= 1.6 MB (~450k est. tokens) -> strong routing nudge: `/compact` for
     high-overlap same-module continuation with clean history, or `phase-handoff` for new modules,
     major phase shifts, or noisy dead-end debug history (once).
2. Phase-shift awareness:
   - When transcript >= 450 KB AND >= 6 user turns AND `lastUserInput` clearly shifts
     into a new phase (e.g., design -> implementation -> testing / review / new task),
     fires a single phase-boundary hint even before 900 KB; stays silent during hot same-phase edits.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Tuple


PHASE_SHIFT_MIN_BYTES = int(os.environ.get("AGY_CTX_PHASE_BYTES", 450_000))  # ~130k est. tokens
PHASE_SHIFT_MIN_TURNS = int(os.environ.get("AGY_CTX_PHASE_TURNS", 6))
MODERATE_BYTES = int(os.environ.get("AGY_CTX_MODERATE_BYTES", 900_000))      # ~260k est. tokens
HEAVY_BYTES = int(os.environ.get("AGY_CTX_HEAVY_BYTES", 1_600_000))          # ~450k est. tokens
REMIND_DELTA_BYTES = int(os.environ.get("AGY_CTX_REMIND_DELTA_BYTES", 300_000))  # ~85k est. tokens

PHASE_SHIFT_PATTERN = re.compile(
    r"(下一阶段|下一个阶段|进入.{0,6}阶段|阶段.{0,4}完成|方案(已)?确认|设计(已)?定稿|调研(已)?完成|"
    r"开始正式|开始开发|开始实现|开始测试|进入联调|开始评审|现在开始做|写(一份)?复盘|换(一)?个(新)?任务|"
    r"next phase|move on to|design approved|spec finalized|start implementing|move to testing|switch to a new task)",
    re.I,
)


def state_file_for(conv_id: str) -> Path:
    safe_id = "".join(c for c in conv_id if c.isalnum() or c in "-_")[:64] or "default"
    return Path(tempfile.gettempdir()) / f"agy-ctx-watch-{safe_id}.json"


def load_state(path: Path) -> dict:
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"level": 0, "phaseHinted": False}


def save_state(path: Path, state: dict) -> None:
    try:
        path.write_text(json.dumps(state), encoding="utf-8")
    except Exception:
        pass


def inspect_transcript(transcript_path: str) -> Tuple[int, int]:
    """Return (full_size_bytes, user_turn_count) quickly without heavy JSON parsing."""
    if not transcript_path:
        return 0, 0
    p = Path(transcript_path)
    full_p = p.with_name("transcript_full.jsonl")
    size_target = full_p if full_p.exists() else p
    try:
        size_bytes = size_target.stat().st_size if size_target.exists() else 0
    except OSError:
        size_bytes = 0

    user_turns = 0
    count_target = p if p.exists() else full_p
    if size_bytes >= PHASE_SHIFT_MIN_BYTES and count_target.exists():
        try:
            text = count_target.read_text(encoding="utf-8", errors="ignore")
            # Match user input records in compact transcript jsonl
            user_turns = len(re.findall(r'"(?:userInput|user_input|role"\s*:\s*"user")', text))
            if user_turns == 0:
                # Fallback heuristic: ~15 transcript lines per user turn
                user_turns = max(1, text.count("\n") // 15)
        except OSError:
            pass
    return size_bytes, user_turns


def existing_handoff_hint(workspace_paths: list) -> str:
    for ws in workspace_paths or []:
        candidate = Path(ws) / ".handoff" / "CURRENT.md"
        if candidate.exists():
            return f" Active handoff exists at `{candidate}` (update in place via `handoff-init`)."
    return ""


def handoff_updated_since(workspace_paths: list, since_ts: float) -> bool:
    for ws in workspace_paths or []:
        candidate = Path(ws) / ".handoff" / "CURRENT.md"
        try:
            if candidate.exists() and candidate.stat().st_mtime >= since_ts:
                return True
        except OSError:
            continue
    return False


def evaluate(payload: dict) -> dict:
    conv_id = str(payload.get("conversationId", ""))
    transcript_raw = str(payload.get("transcriptPath", ""))
    size_bytes, user_turns = inspect_transcript(transcript_raw)
    if size_bytes < PHASE_SHIFT_MIN_BYTES:
        return {}

    st_path = state_file_for(conv_id)
    state = load_state(st_path)
    prev_level = int(state.get("level", 0))
    phase_hinted = bool(state.get("phaseHinted", False))
    last_input = str(payload.get("lastUserInput", ""))
    workspaces = payload.get("workspacePaths", [])

    est_k_tokens = max(1, round(size_bytes / 3500))
    hint = existing_handoff_hint(workspaces)

    # Priority 1: Weight thresholds (900 KB / 1.6 MB)
    target_level = 2 if size_bytes >= HEAVY_BYTES else (1 if size_bytes >= MODERATE_BYTES else 0)
    if target_level > prev_level:
        state["level"] = target_level
        state["bytes"] = size_bytes
        state["triggeredAt"] = os.path.getmtime(transcript_raw) if transcript_raw and Path(transcript_raw).exists() else 0.0
        state["reminded"] = False
        save_state(st_path, state)
        if target_level == 1:
            msg = (
                f"[Context Watch] Transcript reached ~{size_bytes // 1024} KB (~{est_k_tokens}k est. tokens). "
                f"Keep hot cache while finishing the current step. Once this step closes, route by overlap: "
                f"if the next step continues the same module with high overlap and clean history, recommend `/compact` in place; "
                f"if switching to a new/different module, crossing a major phase, or clearing dead-end debug noise, confirm the next "
                f"direction via `ask_question` (when unspecified) and run `handoff-init` to write `.handoff/CURRENT.md` before offering a fresh session.{hint}"
            )
        else:
            msg = (
                f"[Context Watch] Transcript is heavy (~{size_bytes // 1024} KB, ~{est_k_tokens}k est. tokens, near 500k ceiling). "
                f"As soon as the current atomic step is verified, reduce context by overlap: "
                f"for high-overlap same-module continuation with clean history, recommend `/compact` in place (with brief focus notes); "
                f"for a new/different module, major phase shift, or heavy dead-end debug noise, confirm the next direction via `ask_question` "
                f"if unspecified, run `handoff-init` to write `.handoff/CURRENT.md`, and end with its `suggestedOpener`.{hint}"
            )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

    # Priority 1b: Single anti-dilution nudge if transcript grew another +300 KB after Level 1
    # without `.handoff/CURRENT.md` being updated yet.
    if (
        prev_level == 1
        and not state.get("reminded")
        and size_bytes >= int(state.get("bytes", 0)) + REMIND_DELTA_BYTES
        and not handoff_updated_since(workspaces, float(state.get("triggeredAt", 0.0)))
    ):
        state["reminded"] = True
        save_state(st_path, state)
        msg = (
            f"[Context Watch] Context grew to ~{size_bytes // 1024} KB (~{est_k_tokens}k est. tokens) with no "
            f"`.handoff/CURRENT.md` update yet. When closing this milestone, recommend `/compact` for high-overlap same-module work "
            f"with clean history, or confirm the next step via `ask_question` and run `handoff-init` before suggesting a fresh session for a new module/phase."
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

    # Priority 2: Smart phase-shift detection on moderately grown sessions (450 KB - 900 KB)
    if (
        not phase_hinted
        and prev_level == 0
        and user_turns >= PHASE_SHIFT_MIN_TURNS
        and PHASE_SHIFT_PATTERN.search(last_input)
    ):
        state["phaseHinted"] = True
        state["bytes"] = size_bytes
        save_state(st_path, state)
        msg = (
            f"[Context Watch] Detected a likely phase shift after {user_turns} turns (~{size_bytes // 1024} KB, ~{est_k_tokens}k est. tokens). "
            f"If moving to a distinct module/phase where earlier raw exploration would pollute context, confirm the next direction via `ask_question` "
            f"if unspecified, then run `handoff-init` to write `.handoff/CURRENT.md` before offering a fresh session; "
            f"if staying tightly coupled to the current module with clean history, keep working (or use `/compact` when heavy).{hint}"
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

    return {}


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return
    if not isinstance(payload, dict):
        print("{}")
        return
    print(json.dumps(evaluate(payload), ensure_ascii=False))


if __name__ == "__main__":
    main()
