---
name: phase-handoff
description: >-
  Use when finishing a phase of multi-step work, closing a milestone after a context-weight warning, or preparing a clean handoff document for a fresh session. Skip for quick Q&A or unfinished local edits.
---

# Phase Handoff

Decide proactively at phase boundaries whether to create or update the workspace's canonical `.handoff/CURRENT.md`, so the next stage begins cleanly in a fresh session without losing locked decisions.

## When to Trigger vs. Stay Silent

- **Run proactively** when: (1) a distinct phase is complete and the next phase has a different focus; (2) `[Context Watch]` warns of heavy context and the current atomic step is verified; (3) the user asks to hand off or start fresh.
- **No empty handoff advice**: Never recommend opening a fresh session in your reply unless you have already run `handoff-init` in this session to write `.handoff/CURRENT.md` and pasted `suggestedOpener`. (Enforced by the `Stop` handoff guard hook.)
- **Stay silent** for quick single-turn answers, light same-phase iterations, or mid-debug changes that have not converged yet.
- **Warm-cache exception**: Only prefer a native session branch if the user wants a quick side task over huge raw context already loaded in memory; for standard phase transitions, hand off to a fresh session.

## One-Shot Command

Pass structured flags to `handoff-init` to create or update `.handoff/CURRENT.md`, preserve prior locked decisions, and archive the previous version in one call:

```bash
handoff-init \
  --topic "<short topic>" \
  --from-phase "<completed phase>" \
  --to-phase "<next phase>" \
  --goal "<1-2 sentence goal and scope boundary>" \
  --decision "<locked decision 1>" \
  --key-file "<exact path (role and key line numbers)>" \
  --verified "<actual verification result>" \
  --next "<first action for the new session>"
```

End your reply with the `suggestedOpener` one-liner so the user can paste it straight into a new session. Pass `--spawn-session` only when the user explicitly asks to open the new conversation automatically.
