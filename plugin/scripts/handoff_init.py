#!/usr/bin/env python3
"""Create or update the canonical workspace handoff file (.handoff/CURRENT.md) in one call.

- Pass typed flags (--goal, --decision, --key-file, --verified, --risk, --next) to write
  a complete, concise handoff directly without a second edit turn.
- Automatically preserves prior locked decisions and archives previous CURRENT.md on update.
- Optionally spawns a fresh Antigravity conversation via local ConversationService.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple


SKIP_DIRS = {
    ".git",
    "node_modules",
    ".handoff",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    ".next",
    ".cache",
    ".playwright-cli",
}


def slugify(text: str) -> str:
    clean = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text.strip().lower())
    clean = re.sub(r"-{2,}", "-", clean).strip("-")
    return clean[:48] or "phase"


def git_info(workspace: Path) -> Tuple[str, List[str]]:
    try:
        branch_p = subprocess.run(
            ["git", "-C", str(workspace), "rev-parse", "--abbrev-ref", "HEAD"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        if branch_p.returncode != 0:
            return "", []
        branch = branch_p.stdout.strip()
        status_p = subprocess.run(
            ["git", "-C", str(workspace), "status", "--short"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        changes = [line.rstrip() for line in status_p.stdout.splitlines() if line.strip()][:15]
        return branch, changes
    except Exception:
        return "", []


def scan_recent_files(workspace: Path, limit: int) -> List[Tuple[float, str]]:
    found: List[Tuple[float, str]] = []
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in files:
            if fname.startswith("."):
                continue
            full = Path(root) / fname
            try:
                mtime = full.stat().st_mtime
                rel = str(full.relative_to(workspace))
                found.append((mtime, rel))
            except OSError:
                continue
    found.sort(key=lambda x: x[0], reverse=True)
    return found[:limit]


def extract_section_bullets(text: str, heading_prefix: str) -> List[str]:
    m = re.search(rf"^##\s*{re.escape(heading_prefix)}[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    if not m:
        return []
    bullets = []
    for line in m.group(1).splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ")) and not s.startswith("- <"):
            bullets.append(s[2:].strip())
    return bullets


def extract_old_topic(text: str) -> str:
    m = re.match(r"^#\s*Handoff:\s*([^\n(]+)", text.strip())
    return m.group(1).strip() if m else "previous"


def dedupe_keep_order(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for item in items:
        norm = item.strip()
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def spawn_antigravity_session(title: str, prompt_text: str, model: Optional[str]) -> dict:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    project_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    if not addr or not csrf:
        return {"ok": False, "error": "ANTIGRAVITY_LS_ADDRESS or ANTIGRAVITY_CSRF_TOKEN not available in env."}

    body: dict = {"title": title, "tags": ["handoff"]}
    if project_id:
        body["projectId"] = project_id
    if model:
        body["model"] = model
    if prompt_text:
        body["prompt"] = [{"text": prompt_text}]

    req = urllib.request.Request(
        f"http://{addr}/product.v1.ConversationService/CreateConversation",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        conv = res.get("conversation", {})
        cid = conv.get("id", "")
        return {"ok": bool(cid), "conversationId": cid, "link": f"[切换到新会话：{title}](conversation://{cid})"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="handoff-init",
        description="Create or update .handoff/CURRENT.md in one call with verified paths and optional session spawn.",
    )
    parser.add_argument("--topic", required=True, help="Short task or phase topic.")
    parser.add_argument("--from-phase", default="", help="Completed phase name.")
    parser.add_argument("--to-phase", default="", help="Upcoming phase name.")
    parser.add_argument("--lang", choices=["auto", "en", "zh"], default="auto", help="Output template language (default: auto).")
    parser.add_argument("--workspace", default=".", help="Workspace directory (default: current directory).")
    parser.add_argument("--goal", help="1-2 sentence goal and current scope boundary.")
    parser.add_argument("--decision", action="append", default=[], help="Locked decision (repeatable).")
    parser.add_argument("--replace-decisions", action="store_true", help="Do not merge prior locked decisions.")
    parser.add_argument("--key-file", action="append", default=[], help="Exact key file path + role (repeatable).")
    parser.add_argument("--verified", action="append", default=[], help="Verified check/result (repeatable).")
    parser.add_argument("--risk", action="append", default=[], help="Open issue or risk (repeatable).")
    parser.add_argument("--next", dest="next_steps", action="append", default=[], help="Next stage action (repeatable).")
    parser.add_argument("--recent", type=int, default=8, help="Fallback recent files when --key-file omitted (default: 8).")
    parser.add_argument("--out", help="Custom output path (default: <workspace>/.handoff/CURRENT.md).")
    parser.add_argument("--no-archive", action="store_true", help="Do not archive previous CURRENT.md when updating.")
    parser.add_argument("--spawn-session", action="store_true", help="Also create a fresh Antigravity conversation.")
    parser.add_argument("--spawn-model", help="Optional model alias/ID for --spawn-session.")
    args = parser.parse_args()

    probe_text = " ".join([args.topic, args.from_phase, args.to_phase, args.goal or "", *args.decision, *args.next_steps])
    use_zh = (args.lang == "zh") or (args.lang == "auto" and has_cjk(probe_text))
    from_phase = args.from_phase or ("当前阶段" if use_zh else "Current Phase")
    to_phase = args.to_phase or ("下一阶段" if use_zh else "Next Phase")

    ws = Path(args.workspace).expanduser().resolve()
    if not ws.exists():
        print(json.dumps({"ok": False, "error": f"Workspace not found: {ws}"}, ensure_ascii=False))
        sys.exit(1)

    handoff_dir = ws / ".handoff"
    out_path = Path(args.out).expanduser().resolve() if args.out else handoff_dir / "CURRENT.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    action = "created"
    archived_path = None
    prior_decisions: List[str] = []

    if out_path.exists():
        action = "updated"
        old_text = out_path.read_text(encoding="utf-8", errors="replace")
        if not args.replace_decisions:
            prior_decisions = extract_section_bullets(old_text, "2.")
        if not args.no_archive:
            old_topic = slugify(extract_old_topic(old_text))
            archive_dir = out_path.parent / "archive"
            archive_dir.mkdir(parents=True, exist_ok=True)
            ts_tag = time.strftime("%Y%m%d-%H%M%S")
            arch = archive_dir / f"{ts_tag}-{old_topic}.md"
            shutil.copy2(out_path, arch)
            archived_path = str(arch)

    branch, git_changes = git_info(ws)
    merged_decisions = dedupe_keep_order(prior_decisions + args.decision)

    lines = [
        f"# Handoff: {args.topic} ({from_phase} -> {to_phase})",
        "",
        f"- **Workspace**: `{ws}`",
        f"- **Updated**: {time.strftime('%Y-%m-%d %H:%M')}",
    ]
    if branch:
        lines.append(f"- **Git Branch**: `{branch}`")

    if use_zh:
        lines.extend(["", "## 1. 当前目标"])
        lines.append(f"- {args.goal.strip()}" if args.goal else "- <1-2 句说明最终要达成的目标与当前边界>")

        lines.extend(["", "## 2. 已锁定决策"])
        if merged_decisions:
            for d in merged_decisions:
                lines.append(f"- {d}")
        else:
            lines.append("- <已确认的方案/口径/取舍，附一句依据>")

        lines.extend(["", "## 3. 关键文件与锚点"])
        if args.key_file:
            for kf in dedupe_keep_order(args.key_file):
                lines.append(f"- {kf}")
        elif git_changes:
            for ch in git_changes[:10]:
                lines.append(f"- `{ch}`（Git 变更）")
        else:
            recent = scan_recent_files(ws, max(1, min(args.recent, 20)))
            if recent:
                for mtime, rel in recent:
                    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))
                    lines.append(f"- `{rel}`（最近修改：{ts}）")
            else:
                lines.append("- <补充关键文件路径与行号>")

        lines.extend(["", "## 4. 已完成验证与未决项"])
        if args.verified:
            for v in args.verified:
                lines.append(f"- 已验证：{v}")
        else:
            lines.append("- 已验证：<运行过的命令/检查及真实结果>")
        if args.risk:
            for r in args.risk:
                lines.append(f"- 待解决 / 风险：{r}")
        else:
            lines.append("- 待解决 / 风险：无")

        lines.extend(["", "## 5. 下一阶段首要动作"])
        if args.next_steps:
            for idx, step in enumerate(args.next_steps, 1):
                lines.append(f"{idx}. {step}")
        else:
            lines.append("1. <新会话第一步具体要做什么>")

        first_action = args.next_steps[0] if args.next_steps else to_phase
        opener = f"请先阅读 {out_path}，基于其中已锁定的决策继续下一阶段：{first_action}"
    else:
        lines.extend(["", "## 1. Current Goal"])
        lines.append(f"- {args.goal.strip()}" if args.goal else "- <1-2 sentences describing the target outcome and scope boundary>")

        lines.extend(["", "## 2. Locked Decisions"])
        if merged_decisions:
            for d in merged_decisions:
                lines.append(f"- {d}")
        else:
            lines.append("- <Confirmed architecture/approach/trade-off with brief rationale>")

        lines.extend(["", "## 3. Key Files & Anchors"])
        if args.key_file:
            for kf in dedupe_keep_order(args.key_file):
                lines.append(f"- {kf}")
        elif git_changes:
            for ch in git_changes[:10]:
                lines.append(f"- `{ch}` (Git change)")
        else:
            recent = scan_recent_files(ws, max(1, min(args.recent, 20)))
            if recent:
                for mtime, rel in recent:
                    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))
                    lines.append(f"- `{rel}` (modified: {ts})")
            else:
                lines.append("- <Add key file paths and line ranges>")

        lines.extend(["", "## 4. Verification & Open Risks"])
        if args.verified:
            for v in args.verified:
                lines.append(f"- Verified: {v}")
        else:
            lines.append("- Verified: <Commands/checks run and observed results>")
        if args.risk:
            for r in args.risk:
                lines.append(f"- Open / Risk: {r}")
        else:
            lines.append("- Open / Risk: None")

        lines.extend(["", "## 5. First Actions for Next Phase"])
        if args.next_steps:
            for idx, step in enumerate(args.next_steps, 1):
                lines.append(f"{idx}. {step}")
        else:
            lines.append("1. <Concrete first step for the fresh session>")

        first_action = args.next_steps[0] if args.next_steps else to_phase
        opener = f"Please read {out_path} first and continue the next phase based on its locked decisions: {first_action}"

    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")

    result = {
        "ok": True,
        "action": action,
        "lang": "zh" if use_zh else "en",
        "handoffPath": str(out_path),
        "lines": len(lines),
        "archivedPrevious": archived_path,
        "decisionsCount": len(merged_decisions),
        "preservedDecisions": len(prior_decisions),
        "suggestedOpener": opener,
    }

    if args.spawn_session:
        result["spawnedSession"] = spawn_antigravity_session(
            title=f"{args.topic}: {to_phase}",
            prompt_text="",
            model=args.spawn_model,
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
