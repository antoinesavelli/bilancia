# Claude Code — user-level rules (every project on this workstation)

Loaded through `~/.claude/CLAUDE.md` → `machines/workstation/claude-user-CLAUDE.md` → this file, in
every Claude Code session, so every line here costs tokens in every session: keep it short. Repo
rules stay in each repo's `AGENTS.md`. A subagent runs on your own model (Sonnet 5.5)
unless its call names another model.

## Additional models

Applies on every model. Looking for something in docs or code without knowing the file? Do not start
with Grep or Glob: your **first tool call** reads "Finding something" in
`<system-library>/AGENT_DOCTRINE.md`. Before a mechanical edit, read "Before you ACT" there.
Ollama/GPU queue: `<system-library>/machines/workstation/pastore/README.md`.
