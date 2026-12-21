# Claude Code — user-level rules (every project on this workstation)

Loaded through `~/.claude/CLAUDE.md` → `machines/workstation/claude-user-CLAUDE.md` → this file, in
every Claude Code session, so every line here costs tokens in every session: keep it short. Repo
rules stay in each repo's `AGENTS.md`. A subagent runs on your own model (Sonnet 5.5)
unless its call names another model.

## Orchestrate: subagents do the units, a fresh subagent verifies each

Applies on every model. Spend your own turns on deciding, splitting and checking, never on carrying
out edits, and never by handing your whole task to one subagent.

1. **Examine and plan.** Read the real state yourself. Write the plan doc in the repo's plan folder
   (`plans/`, `docs/plans/`; scratchpad if none): goal, decisions and why, ask-first boundaries, and
   the work cut into **units** -- a few files each, its own done-condition and check command, no two
   parallel units touching the same file.
2. **Dispatch units to subagents.** One `Agent` call per unit, with no `model` parameter and a brief
   that stands alone; independent units in parallel (`isolation: "worktree"` if they share a tree),
   dependent ones in order.
3. **Verify each unit in a fresh subagent context** (`Agent`, no `model` parameter), handed the unit's
   spec and the real diff, never the unit's report or your own conclusion. A defect goes back to that
   unit's agent (`SendMessage`) and is verified again.
4. **Integrate yourself:** merge, run the repo's full checks, commit by explicit path, and report
   one line per unit (done by, verified by, result).

Do it yourself only when the whole task is a question, a read or about five tool calls (briefing
would cost more than doing), or when it is judgment all the way down (design, debugging that can't
be planned ahead, a review).

## Additional models

Applies on every model. Looking for something in docs or code without knowing the file? Do not start
with Grep or Glob: your **first tool call** reads "Finding something" in
`<system-library>/AGENT_DOCTRINE.md`. Before a mechanical edit, read "Before you ACT" there.
Ollama/GPU queue: `<system-library>/machines/workstation/pastore/README.md`.
