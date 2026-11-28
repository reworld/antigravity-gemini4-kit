---
name: phase-handoff
description: >-
  Use when finishing a phase of multi-step work, closing a milestone after a context-weight warning, or preparing a clean handoff document for a fresh session. Skip for quick Q&A or unfinished local edits.
---

# Phase Handoff

Decide proactively at phase boundaries whether to create or update the workspace's canonical `.handoff/CURRENT.md`, so the next stage begins cleanly in a fresh session without losing locked decisions or session context.

## When to Trigger vs. Stay Silent

- **Run proactively** when: (1) a distinct phase is complete and the next phase has a different focus; (2) `[Context Watch]` warns of heavy context and the current atomic step is verified; (3) the user asks to hand off or start fresh.
- **No empty handoff advice**: Never recommend opening a fresh session in your reply unless you have already run `handoff-init` in this session to write `.handoff/CURRENT.md` and pasted `suggestedOpener`. (Enforced by the `Stop` handoff guard hook.)
- **Stay silent** for quick single-turn answers, light same-phase iterations, or mid-debug changes that have not converged yet.
- **Warm-cache exception**: Only prefer a native session branch if the user wants a quick side task over huge raw context already loaded in memory; for standard phase transitions, hand off to a fresh session.

## Step 1: Confirm Next Direction First

- **Ask when unspecified**: Before running `handoff-init`, if the user has not already stated what they want to do next, call `ask_question` (do not end the turn with plain text) offering:
  - 2–3 concrete recommended next steps based on current progress (put the top recommendation first with `(Recommended)`);
  - 1 explicit checkpoint option: `Not decided yet (archive session notes only; pause before coding)`;
  - rely on the UI's built-in `Other` option so the user can type a custom next task.
- **Skip asking when already clear**: If the user already specified the next task or an approved plan defines an unambiguous next step, go straight to Step 2.

## Step 2: Write Tailored Handoff in One Call

Regardless of the user's choice, always record **equally thorough session notes** (`--note`, `--decision`, `--key-file`, `--verified`, `--risk`), then tailor the next-phase section to their selection:

- **Recommended option or custom input** — focus `--to-phase`, `--next`, and relevant `--key-file` entry points on the chosen task:

```bash
handoff-init \
  --topic "<short topic>" \
  --from-phase "<completed phase>" \
  --to-phase "<chosen next phase>" \
  --goal "<1-2 sentence goal and scope boundary>" \
  --note "<what was accomplished and key findings in this session>" \
  --decision "<locked decision 1>" \
  --key-file "<exact path (role, key lines, or entry point for next step)>" \
  --verified "<actual verification result>" \
  --next "<tailored first action for the fresh session>"
```

- **Not decided yet (TBD checkpoint)** — pass `--tbd` and record your recommended directions via `--candidate`, so `.handoff/CURRENT.md` preserves full session notes while `suggestedOpener` tells the new session to restore context without editing code yet:

```bash
handoff-init \
  --topic "<short topic>" \
  --from-phase "<completed phase>" \
  --goal "<1-2 sentence goal and scope boundary>" \
  --note "<what was accomplished and key findings in this session>" \
  --decision "<locked decision 1>" \
  --key-file "<exact path (role and key line numbers)>" \
  --verified "<actual verification result>" \
  --tbd \
  --candidate "<recommended direction 1>" \
  --candidate "<recommended direction 2>"
```

End your reply with the `suggestedOpener` one-liner so the user can paste it straight into a new session. Pass `--spawn-session` only when the user explicitly asks to open the new conversation automatically.
