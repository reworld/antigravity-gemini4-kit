#!/usr/bin/env python3
"""Antigravity + Gemini 4 context & configuration health checker.

Audits active rules, MCP servers, skills (duplicates, bloat, verbose descriptions),
and global permission grants to prevent context drift back into a crowded stack.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple


CONFIG_DIR = Path.home() / ".gemini" / "config"
AGENTS_SKILLS_DIR = Path.home() / ".agents" / "skills"


def parse_frontmatter(text: str) -> Dict[str, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}
    block = m.group(1)
    result: Dict[str, str] = {}
    current_key = None
    buf: List[str] = []
    for line in block.splitlines():
        km = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if km and not line.startswith((" ", "\t")):
            if current_key:
                result[current_key] = " ".join(buf).strip()
            current_key = km.group(1)
            val = km.group(2).strip()
            if val in (">-", "|", ">", "|-"):
                buf = []
            else:
                buf = [val.strip("'\"")]
        elif current_key and line.startswith((" ", "\t")):
            buf.append(line.strip())
    if current_key:
        result[current_key] = " ".join(buf).strip()
    return result


def load_json_safe(path: Path) -> Tuple[dict, str]:
    if not path.exists():
        return {}, ""
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except Exception as exc:
        return {}, f"{path}: invalid JSON ({exc})"


def run_audit(workspace: Path, max_skill_lines: int, max_desc_chars: int) -> dict:
    errors: List[str] = []
    warnings: List[str] = []
    infos: List[str] = []

    cfg, cfg_err = load_json_safe(CONFIG_DIR / "config.json")
    if cfg_err:
        errors.append(cfg_err)

    plugins_cfg = cfg.get("plugins", {})
    disabled_plugins = {
        name for name, meta in plugins_cfg.items() if isinstance(meta, dict) and meta.get("enabled") is False
    }

    # 1. Discover plugins
    plugins_root = CONFIG_DIR / "plugins"
    active_plugins: List[Path] = []
    if plugins_root.exists():
        for p in sorted(plugins_root.iterdir()):
            if not p.is_dir() or not (p / "plugin.json").exists():
                continue
            if p.name in disabled_plugins:
                continue
            pjson, perr = load_json_safe(p / "plugin.json")
            if perr:
                errors.append(perr)
                continue
            if pjson.get("disabled") is True and p.name not in plugins_cfg:
                continue
            active_plugins.append(p)

    # 2. Rules audit
    rule_files: List[dict] = []
    for p in active_plugins:
        rules_dir = p / "rules"
        if rules_dir.exists():
            for rf in sorted(rules_dir.glob("*.md")):
                text = rf.read_text(encoding="utf-8", errors="replace")
                lines = len(text.splitlines())
                size = len(text.encode("utf-8"))
                rule_files.append({"path": str(rf), "scope": f"plugin:{p.name}", "lines": lines, "bytes": size})
                if lines > 60:
                    warnings.append(f"Rule file exceeds one screen ({lines} lines): {rf}")

    # Walk workspace up to 4 levels for GEMINI.md / AGENTS.md
    if workspace.exists():
        for name in ("GEMINI.md", "AGENTS.md"):
            wf = workspace / name
            if wf.exists():
                text = wf.read_text(encoding="utf-8", errors="replace")
                lines = len(text.splitlines())
                size = len(text.encode("utf-8"))
                rule_files.append({"path": str(wf), "scope": "workspace", "lines": lines, "bytes": size})
                if lines > 80:
                    warnings.append(f"Workspace rule file is long ({lines} lines): {wf}")

    total_rule_bytes = sum(r["bytes"] for r in rule_files)
    est_rule_tokens = round(total_rule_bytes / 3.0)

    # 3. MCP audit
    mcp_entries: List[Tuple[str, str]] = []
    global_mcp, mcp_err = load_json_safe(CONFIG_DIR / "mcp_config.json")
    if mcp_err:
        errors.append(mcp_err)
    for name in global_mcp.get("mcpServers", {}).keys():
        mcp_entries.append((name, "global:mcp_config.json"))

    for p in active_plugins:
        pmcp_path = p / "mcp_config.json"
        if pmcp_path.exists():
            pmcp, perr = load_json_safe(pmcp_path)
            if perr:
                errors.append(perr)
                continue
            for name in pmcp.get("mcpServers", {}).keys():
                mcp_entries.append((name, f"plugin:{p.name}"))

    mcp_counts = Counter(name for name, _ in mcp_entries)
    for name, cnt in mcp_counts.items():
        if cnt > 1:
            sources = [src for n, src in mcp_entries if n == name]
            errors.append(f"Duplicate MCP server '{name}' configured in: {', '.join(sources)}")

    # 4. Skills audit
    skill_records: List[dict] = []
    if AGENTS_SKILLS_DIR.exists():
        loose_md = sorted(AGENTS_SKILLS_DIR.glob("*.md"))
        if loose_md:
            infos.append(
                f"Found {len(loose_md)} loose .md files directly in {AGENTS_SKILLS_DIR} (not SKILL.md folders)."
            )
        for sf in sorted(AGENTS_SKILLS_DIR.glob("*/SKILL.md")):
            text = sf.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            sname = fm.get("name") or sf.parent.name
            desc = fm.get("description", "")
            lines = len(text.splitlines())
            skill_records.append(
                {
                    "name": sname,
                    "source": "~/.agents/skills",
                    "path": str(sf),
                    "lines": lines,
                    "descChars": len(desc),
                }
            )

    for p in active_plugins:
        for sf in sorted((p / "skills").glob("*/SKILL.md")) if (p / "skills").exists() else []:
            text = sf.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            sname = fm.get("name") or sf.parent.name
            desc = fm.get("description", "")
            lines = len(text.splitlines())
            skill_records.append(
                {
                    "name": sname,
                    "source": f"plugin:{p.name}",
                    "path": str(sf),
                    "lines": lines,
                    "descChars": len(desc),
                }
            )

    skill_counts = Counter(s["name"] for s in skill_records)
    for sname, cnt in skill_counts.items():
        if cnt > 1:
            locs = [s["source"] for s in skill_records if s["name"] == sname]
            errors.append(f"Duplicate skill '{sname}' found in: {', '.join(locs)}")

    oversized_skills = []
    verbose_descs = []
    for s in skill_records:
        if s["lines"] > max_skill_lines:
            oversized_skills.append(s)
            warnings.append(
                f"Oversized skill ({s['lines']} lines > {max_skill_lines}): {s['name']} ({s['path']})"
            )
        if s["descChars"] > max_desc_chars:
            verbose_descs.append(s)
            infos.append(
                f"Long Turn-1 skill description ({s['descChars']} chars > {max_desc_chars}): {s['name']}"
            )

    turn1_desc_chars = sum(s["descChars"] for s in skill_records)

    # 5. Global permissions audit
    grants = cfg.get("userSettings", {}).get("globalPermissionGrants", {}).get("allow", [])
    multiline_grants = [g for g in grants if isinstance(g, str) and ("\n" in g or len(g) > 180)]
    if multiline_grants:
        warnings.append(
            f"Found {len(multiline_grants)} bloated/multiline entries in globalPermissionGrants.allow (consider pruning)."
        )

    # 6. Windows hook python3 alias audit
    if os.name == "nt":
        py3_path = shutil.which("python3") or ""
        py3_is_stub = (not py3_path) or ("windowsapps" in py3_path.lower())
        if py3_is_stub:
            for p in active_plugins:
                hpath = p / "hooks.json"
                if not hpath.exists():
                    continue
                hdata, herr = load_json_safe(hpath)
                if herr:
                    errors.append(herr)
                    continue
                for hname, hcfg in hdata.items():
                    if not isinstance(hcfg, dict) or hcfg.get("enabled") is False:
                        continue
                    for phase in ("SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"):
                        for entry in hcfg.get(phase, []) or []:
                            sub = entry.get("hooks", [entry]) if isinstance(entry, dict) else []
                            for h in sub:
                                cmd = h.get("command", "") if isinstance(h, dict) else ""
                                if isinstance(cmd, str) and re.match(r"^python3(\s|$)", cmd.strip()):
                                    errors.append(
                                        f"Windows hook '{p.name}/{hname}' invokes bare 'python3', which resolves to Microsoft Store alias or is missing. Re-run .\\install.ps1 or replace with the absolute python.exe path in {hpath}."
                                    )

    return {
        "ok": len(errors) == 0,
        "summary": {
            "activePlugins": [p.name for p in active_plugins],
            "disabledPlugins": sorted(disabled_plugins),
            "ruleFiles": len(rule_files),
            "totalRuleBytes": total_rule_bytes,
            "estRuleTokens": est_rule_tokens,
            "activeMcps": [{"name": n, "source": src} for n, src in mcp_entries],
            "activeSkills": len(skill_records),
            "turn1SkillDescChars": turn1_desc_chars,
            "oversizedSkills": len(oversized_skills),
            "bloatedPermissionGrants": len(multiline_grants),
        },
        "rules": rule_files,
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
    }


def print_human(report: dict) -> None:
    s = report["summary"]
    print("=== Antigravity Context & Config Doctor ===")
    print(f"Active plugins   : {len(s['activePlugins'])} ({', '.join(s['activePlugins'])})")
    print(f"Disabled plugins : {len(s['disabledPlugins'])} ({', '.join(s['disabledPlugins']) or 'none'})")
    print(f"Global/WS rules  : {s['ruleFiles']} files, {s['totalRuleBytes']} bytes (~{s['estRuleTokens']} tokens)")
    mcp_str = ", ".join(f"{m['name']}[{m['source']}]" for m in s["activeMcps"]) or "none"
    print(f"Active MCPs      : {len(s['activeMcps'])} ({mcp_str})")
    print(f"Active skills    : {s['activeSkills']} (Turn-1 descriptions: {s['turn1SkillDescChars']} chars)")
    print()

    if report["errors"]:
        print(f"[ERRORS: {len(report['errors'])}]")
        for e in report["errors"]:
            print(f"  - {e}")
    else:
        print("[ERRORS: 0]")

    if report["warnings"]:
        print(f"[WARNINGS: {len(report['warnings'])}]")
        for w in report["warnings"]:
            print(f"  - {w}")
    else:
        print("[WARNINGS: 0]")

    if report["infos"]:
        print(f"[INFO: {len(report['infos'])}]")
        for i in report["infos"]:
            print(f"  - {i}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="agy-doctor",
        description="Audit Antigravity rules, MCPs, skills, and permissions for context bloat and duplicates.",
    )
    parser.add_argument("--workspace", default=".", help="Workspace directory to inspect for GEMINI.md/AGENTS.md.")
    parser.add_argument("--max-skill-lines", type=int, default=150, help="Warn if SKILL.md exceeds lines (default: 150).")
    parser.add_argument("--max-desc-chars", type=int, default=220, help="Info if Turn-1 description exceeds chars (default: 220).")
    parser.add_argument("--json", action="store_true", help="Output compact JSON report.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on errors or warnings.")
    args = parser.parse_args()

    report = run_audit(Path(args.workspace).expanduser().resolve(), args.max_skill_lines, args.max_desc_chars)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human(report)

    if report["errors"] or (args.strict and report["warnings"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
