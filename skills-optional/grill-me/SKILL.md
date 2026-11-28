---
name: grill-me
description: >-
  Use when the user asks to grill, stress-test, or challenge an idea, design, or plan. Works down the decision tree frontier in focused rounds with recommended options. Not for executing already-approved plans.
---

# Stress-Test & Decision Grilling (`grill-me`)

Map the user's idea or proposal into a **decision tree**, grilling along the unresolved frontier until both sides reach shared understanding with zero hidden assumptions—without dumping every question at once or jumping prematurely into execution.

## Core Method

1. **Facts belong to the agent; decisions belong to the user**: Resolve any fact discoverable from local files, code, docs, or primary web sources yourself (delegate heavy lookups to the `research` subagent). Only bring genuine trade-offs and choices to the user.
2. **Walk the frontier one layer at a time**: Each round surfaces only the decisions whose prerequisites are already settled; keep downstream dependent questions for subsequent rounds.
3. **Always give a recommendation**: Ask 1–3 high-impact questions per round ranked by priority, using structured options (`ask_question` or numbered choices) with a clear recommended option, short rationale, and key trade-off so a quick "yes/agreed" adopts it.
4. **Recompute the frontier dynamically**: Update the decision tree after every answer, unlock newly unblocked branches, and continue until no critical assumption remains unspoken.
5. **Clean exit boundary**: Once critical blockers are resolved, summarize locked decisions, remaining assumptions, risks, and next steps. Do not start implementation until the user confirms.

## Attribution

Adapted from [mattpocock/skills (`grilling` / `grill-me`)](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) (MIT License, see [LICENSE.txt](LICENSE.txt)) for Antigravity's native `ask_question` and subagent tools.
