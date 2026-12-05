---
name: phase-handoff
description: >-
  Use at phase boundaries or context warnings to choose between in-place /compact (high-overlap same-module work) and .handoff/CURRENT.md handoff (new modules, phase shifts, or noisy debug history).
---

# Context Routing & Phase Handoff

At milestone boundaries or context-weight warnings, route between **staying in place (`/compact`)** and **handing off to a fresh session (`.handoff/CURRENT.md`)** based on context overlap and pollution risk.

## Routing Policy: `/compact` vs. Handoff vs. Stay Silent

- **Stay silent**: Quick Q&A, light same-phase iterations (preserve warm prompt cache), or mid-debug changes that have not converged yet.
- **Prefer in-place `/compact` (stay in this session)**: Context is getting heavy, AND the next task has **high overlap with the current module/files** AND prior conversation history is **clean** (not polluted by dead-end debugging). Recommend `/compact` with 2–3 focus bullets to retain—avoid forcing a cold-start session switch that would re-read the same files.
- **Use `phase-handoff` (fresh session via `.handoff/CURRENT.md`)** when any of these apply:
  1. **New or distinct module / major phase shift** (e.g., research -> implementation, backend -> frontend, switching to an unrelated module) where earlier context would pollute the new task;
  2. **Same module, but heavily polluted history** (extensive dead-end debugging, abandoned hypotheses, or major reversals) where a clean handoff of verified facts beats auto-compaction;
  3. **Milestone checkpoint with next step TBD** (`--tbd`);
  4. The user explicitly asks for a handoff document or fresh session.
- **No empty handoff advice**: Never recommend opening a fresh session in your reply unless you have already run `handoff-init` in this session to write `.handoff/CURRENT.md` and pasted `suggestedOpener`. (Enforced by the `Stop` handoff guard hook.)

## Step 1: Confirm Next Direction & Route

- **Ask when unspecified**: If the user has not yet stated what comes next, call `ask_question` (do not end the turn with plain text) offering:
  - 2–3 concrete recommended next steps based on current progress (put the top recommendation first with `(Recommended)`);
  - 1 explicit checkpoint option: `Not decided yet (archive session notes only; pause before coding)`;
  - rely on the UI's built-in `Other` option for custom input.
- **Skip asking when already clear**: If the user already specified the next task or an approved plan defines an unambiguous next step, route directly.
- **Route based on the chosen direction**:
  - **High-overlap same-module continuation (clean history)** and the user did not explicitly request a fresh session -> Do **not** switch sessions; suggest running `/compact` in place (listing the key facts/files to keep) and continue here.
  - **New/distinct module, major phase shift, noisy debug history, or user-requested handoff** -> Proceed to Step 2 (`handoff-init`).
  - **Not decided yet** -> Proceed to Step 2 with `--tbd` + `--candidate`.

## Step 2: Write Tailored Handoff in One Call

When handing off to a fresh session, always record **equally thorough session notes** (`--note`, `--decision`, `--key-file`, `--verified`, `--risk`), then tailor the next-phase section to the user's selection:

- **Confirmed next direction** — focus `--to-phase`, `--next`, and relevant `--key-file` entry points on the chosen task:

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

- **Not decided yet (TBD checkpoint)** — pass `--tbd` and record recommended directions via `--candidate`, so `.handoff/CURRENT.md` preserves full session notes while `suggestedOpener` tells the new session to restore context without editing code yet:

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
