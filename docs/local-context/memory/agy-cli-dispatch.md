---
name: agy-cli-dispatch
description: Antigravity ships a native arm64 agy CLI at ~/.gemini/bin/agy (not on PATH); -p print mode works for dispatch from Claude Code; hybrid2 MCP use unverified.
metadata:
  node_type: memory
  type: reference
  originSessionId: 4127df7d-c53c-47bd-b194-eb5921d9f87d
  modified: 2026-11-28T12:58:14.219Z
---

- `~/.gemini/bin/agy` (v1.5.12, 2026-11-28) — native ELF aarch64, not on PATH. Reuses the desktop login.
- Dispatch: `agy -p "<prompt>" --mode plan|accept-edits --output-format json` → JSON with status/response/usage. Smoke test 2026-11-28: SUCCESS, ~12 s wall (4.5 s model), ~13.6k input tokens fixed overhead per call.
- Run from a Claude Code shell it shares Claude Desktop's proot-fast8 tracer shard (F8_SHARD_EXE=claude-desktop); long jobs should get their own shard via f8-shard.
- CLI reads `~/.gemini/config/mcp_config.json` (has serena/context7/hybrid2), but default logs never show hybrid2 starting; whether agy CLI actually uses hybrid2 is UNVERIFIED.
- 2026-11-28 20:57 the account hit an "Individual quota reached" 429 (resets ~2026-12-03 15:14). Don't count on AGY as a dispatch target when quota is out.
- Model choice: global `mem:global/dispatch-roster` (also inline in ~/.claude/CLAUDE.md).
- Decided the same day: not installing Paseo (desktop build is x86-only; it needs separate CLIs and bypasses hybrid2). Claude Code stays the hub, dispatching via Hermes→Codex and agy -p.
