#!/usr/bin/env python3
"""Antigravity Stop hook: prevent empty "start a fresh session" advice without `.handoff/CURRENT.md`.

Fires when a turn ends normally (`terminationReason == "NO_TOOL_CALL"`) and is NOT already
a Stop-hook continuation (`continuationActive == false`). If the model's final reply advises
opening a fresh/new session while `.handoff/CURRENT.md` is missing or predates the current
conversation, returns `{"decision": "continue", "reason": ...}` so the agent writes the
canonical handoff via `handoff-init` before finishing.

Pure Python stdlib, reads only the tail of `transcript.jsonl`, runs in <15ms, fails open.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


TAIL_READ_BYTES = int(os.environ.get("AGY_HANDOFF_TAIL_BYTES", 65_536))
FRESH_FALLBACK_SEC = int(os.environ.get("AGY_HANDOFF_FRESH_SEC", 1800))

# Match actionable recommendations to move to a fresh/new conversation session.
# Avoid matching purely passive references (e.g. explaining how handoffs work).
NEW_SESSION_ADVICE_PATTERN = re.compile(
    r"("
    r"(建议|推荐|可以|请|不妨|更好|更干净).{0,16}(新开|另开|开启|切到|切换|进入).{0,8}(一个)?(干净|新)?(的)?会话"
    r"|(新开|另起).{0,6}(一个)?(干净|新)?(的)?会话.{0,12}(继续|承接|接力|开始|更干净|更高效)"
    r"|(recommend|suggest|advise|cleaner|better|prefer).{0,28}(fresh|new)\s+(session|conversation|chat)"
    r"|(start|open|switch\s+to|continue\s+in|move\s+to)\s+a\s+(fresh|clean|new)\s+(session|conversation|chat)"
    r")",
    re.I,
)

# Skip if the final reply already pasted the handoff path AND explicitly reports creating/updating it.
ALREADY_HANDED_OFF_PATTERN = re.compile(
    r"(\.handoff[/\\]CURRENT\.md.*(已生成|已更新|已补生成|created|updated|written)|"
    r"(已生成|已更新|已补生成|created|updated|written).*\.handoff[/\\]CURRENT\.md)",
    re.I | re.S,
)

# Allow explicit pre-handoff confirmation questions (fallback when ask_question is unavailable).
PRE_HANDOFF_CONFIRM_PATTERN = re.compile(
    r"("
    r"((生成|写入|创建|更新).{0,8}交接(文档|文件)|交接).{0,16}(前|之前).{0,24}(确认|告诉我|打算|下一步)"
    r"|before\s+(writing|creating|generating|updating)\s+(the\s+)?handoff.{0,40}(confirm|next\s+step|direction)"
    r")",
    re.I | re.S,
)


def strip_non_actionable_text(text: str) -> str:
    """Remove code blocks, inline code, blockquotes, and short quoted literals to avoid meta-discussion false positives."""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"`[^`\n]+`", " ", cleaned)
    cleaned = "\n".join(line for line in cleaned.splitlines() if not line.lstrip().startswith(">"))
    # Strip single-line quoted phrases (CJK and ASCII quotes)
    for quote_pat in (
        r"“[^”\n]{1,120}”",
        r"「[^」\n]{1,120}」",
        r"『[^』\n]{1,120}』",
        r'"[^"\n]{1,120}"',
    ):
        cleaned = re.sub(quote_pat, " ", cleaned)
    return cleaned


def parse_iso_timestamp(value: str) -> Optional[float]:
    if not value:
        return None
    try:
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def read_session_start_ts(transcript_path: Path) -> Optional[float]:
    """Read the first line of transcript.jsonl to estimate conversation start timestamp."""
    if not transcript_path.exists():
        return None
    try:
        with transcript_path.open("r", encoding="utf-8", errors="ignore") as f:
            for _ in range(5):
                line = f.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                ts = parse_iso_timestamp(str(obj.get("created_at") or obj.get("timestamp") or ""))
                if ts is not None:
                    return ts
    except Exception:
        pass
    try:
        return transcript_path.stat().st_ctime
    except OSError:
        return None


def read_last_assistant_reply(transcript_path: Path) -> str:
    """Read only the tail of transcript.jsonl and return the latest final assistant text."""
    if not transcript_path.exists():
        return ""
    try:
        size = transcript_path.stat().st_size
        with transcript_path.open("rb") as f:
            if size > TAIL_READ_BYTES:
                f.seek(size - TAIL_READ_BYTES)
                f.readline()  # discard partial leading line
            tail_text = f.read().decode("utf-8", errors="ignore")
    except OSError:
        return ""

    for line in reversed(tail_text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        # Stop scanning if we crossed back past the latest user message.
        step_type = str(obj.get("type", "")).upper()
        source = str(obj.get("source", "")).upper()
        if source == "USER" or step_type in ("USER_INPUT", "USER_MESSAGE"):
            break
        if step_type == "PLANNER_RESPONSE" and not obj.get("tool_calls"):
            content = obj.get("content") or obj.get("response") or obj.get("text") or ""
            if isinstance(content, str) and content.strip():
                return content.strip()
        if obj.get("role") == "assistant" and not obj.get("tool_calls"):
            content = obj.get("content") or ""
            if isinstance(content, str) and content.strip():
                return content.strip()
    return ""


def find_fresh_handoff(workspace_paths: list, cwd: str, session_start_ts: Optional[float]) -> Optional[Path]:
    """Return `.handoff/CURRENT.md` if it exists and was updated during this session."""
    candidates = []
    for ws in workspace_paths or []:
        if ws:
            candidates.append(Path(ws))
    if cwd:
        p = Path(cwd)
        if p not in candidates:
            candidates.append(p)

    now = time.time()
    min_mtime = (session_start_ts - 2.0) if session_start_ts is not None else (now - FRESH_FALLBACK_SEC)

    for root in candidates:
        handoff = root / ".handoff" / "CURRENT.md"
        try:
            if handoff.exists() and handoff.stat().st_size > 20:
                if handoff.stat().st_mtime >= min_mtime:
                    return handoff
        except OSError:
            continue
    return None


def evaluate(payload: dict) -> dict:
    # 1. Prevent infinite continuation loops and skip non-normal stops.
    if payload.get("continuationActive") is True:
        return {}
    reason = str(payload.get("terminationReason", "")).upper()
    if reason and reason != "NO_TOOL_CALL":
        return {}

    transcript_raw = str(payload.get("transcriptPath", ""))
    if not transcript_raw:
        return {}
    transcript_path = Path(transcript_raw)

    last_reply = read_last_assistant_reply(transcript_path)
    if not last_reply:
        return {}

    # 2. Only trigger when the reply explicitly recommends starting/moving to a fresh session
    # outside of quoted examples, code blocks, or blockquotes.
    inspectable = strip_non_actionable_text(last_reply)
    if not NEW_SESSION_ADVICE_PATTERN.search(inspectable):
        return {}

    # Allow genuine pre-handoff next-direction confirmation questions when ask_question wasn't used.
    if ("？" in inspectable or "?" in inspectable) and PRE_HANDOFF_CONFIRM_PATTERN.search(inspectable):
        return {}

    # 3. Check whether `.handoff/CURRENT.md` was actually written/updated in this session.
    session_start_ts = read_session_start_ts(transcript_path)
    fresh_handoff = find_fresh_handoff(
        payload.get("workspacePaths", []),
        str(payload.get("cwd", "")),
        session_start_ts,
    )
    if fresh_handoff is not None:
        return {}

    # Avoid false positives if a reply is merely discussing the handoff mechanism itself
    # while no workspace path is available.
    if not (payload.get("workspacePaths") or payload.get("cwd")):
        return {}

    # Extra guard: if user's own prompt is asking about handoff rules/docs rather than closing work,
    # still require actual file only if reply didn't already confirm it — otherwise guide clearly.
    if ALREADY_HANDED_OFF_PATTERN.search(last_reply):
        # Model claimed it wrote CURRENT.md, yet file is missing/stale -> definitely enforce!
        pass

    return {
        "decision": "continue",
        "reason": (
            "[Handoff Guard] Your reply recommended starting a fresh session, but `.handoff/CURRENT.md` "
            "has not been created or updated in this session. Never recommend a new session without writing "
            "the handoff first: if the next direction is unspecified, ask the user via `ask_question` "
            "(2-3 recommended options + a TBD checkpoint option + built-in Other), then run `handoff-init` "
            "with thorough session notes (`--note`) and tailored next-phase guidance (`--next` or `--tbd --candidate`) "
            "and conclude with its `suggestedOpener` one-liner."
        ),
    }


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
    try:
        print(json.dumps(evaluate(payload), ensure_ascii=False))
    except Exception:
        print("{}")


if __name__ == "__main__":
    main()
