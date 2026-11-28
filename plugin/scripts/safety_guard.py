#!/usr/bin/env python3
"""Antigravity PreToolUse safety guard for run_command.

- Hard-blocks catastrophic root/home/disk wipe commands (`deny`).
- Forces explicit user confirmation (`force_ask`) on destructive or external
  high-risk commands even when autoExecutionPolicy is EAGER.
- Passes all normal commands through immediately (`allow`).
"""

from __future__ import annotations

import json
import re
import sys


HARD_DENY_PATTERNS = [
    (
        re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(/|/\*|~|~/\*|\$HOME|\$\{HOME\})(\s|$|;|&&|\|)"),
        "Blocked catastrophic recursive delete targeting root or home directory.",
    ),
    (
        re.compile(r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+(/|/\*|~|~/\*|\$HOME|\$\{HOME\})(\s|$|;|&&|\|)"),
        "Blocked catastrophic recursive delete targeting root or home directory.",
    ),
    (
        re.compile(r"\b(mkfs\.[a-z0-9]+|dd\s+[^\n]*\bof=/dev/disk)\b"),
        "Blocked raw disk formatting or overwrite command.",
    ),
]

FORCE_ASK_PATTERNS = [
    (
        re.compile(r"\bgit\s+push\b[^\n]*(\s--force\b|\s-f\b|\s--force-with-lease\b)"),
        "Force-pushing rewrites remote Git history; explicit confirmation required.",
    ),
    (
        re.compile(r"\bgit\s+reset\s+--hard\b"),
        "`git reset --hard` discards uncommitted local work; explicit confirmation required.",
    ),
    (
        re.compile(r"\bgit\s+clean\s+-[a-zA-Z]*f[a-zA-Z]*d"),
        "`git clean -fd` permanently deletes untracked files; explicit confirmation required.",
    ),
    (
        re.compile(r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(sh|bash|zsh)\b"),
        "Piping remote script directly into a shell; explicit confirmation required.",
    ),
    (
        re.compile(r"\bchmod\s+-R\s+777\b"),
        "Recursive `chmod 777` weakens filesystem permissions; explicit confirmation required.",
    ),
    (
        re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+[^\n]*(~/?\.gemini|~/?\.agents|/(Users|home)/[^/\s]+/\.(gemini|agents))"),
        "Recursive delete inside ~/.gemini or ~/.agents; explicit confirmation required.",
    ),
]


def evaluate(cmd: str) -> dict:
    if not cmd:
        return {"decision": "allow"}
    for pattern, reason in HARD_DENY_PATTERNS:
        if pattern.search(cmd):
            return {"decision": "deny", "reason": reason}
    for pattern, reason in FORCE_ASK_PATTERNS:
        if pattern.search(cmd):
            return {"decision": "force_ask", "reason": reason}
    return {"decision": "allow"}


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print(json.dumps({"decision": "allow"}))
        return

    tool_call = payload.get("toolCall", {}) if isinstance(payload, dict) else {}
    args = tool_call.get("args", {}) if isinstance(tool_call, dict) else {}
    cmd = args.get("CommandLine", "") if isinstance(args, dict) else ""
    print(json.dumps(evaluate(cmd), ensure_ascii=False))


if __name__ == "__main__":
    main()
