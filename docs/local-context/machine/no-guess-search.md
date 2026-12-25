# 只要一卡住就上網查不要瞎猜

使用者原句（verbatim） / English:

- 只要一卡住就上網查不要瞎猜
  The moment you get stuck, look it up. Do not guess.
- 卡住一次才查，一定要官方或權威文件，不可過時
  Search only after getting stuck once. Use current official or authoritative
  documents only. Do not use outdated sources.

- 規劃前不要只靠記憶認知要照新標準，卡住重試一次無果立即上網查詢官方或權威資料最優解（2026-12-07）
  Before planning, do not rely on model memory alone; follow the current
  standard. When stuck, retry once; if that fails, immediately look up
  official or authoritative sources for the best solution.
- gpt回覆僅供參考（2026-12-07）
  Another model's reply is a lead, not evidence. Verify each claim before use.

Cross-project working rule. Cursor skill: `no-guess-search`. Also `evidence-first-debugging` step 7.
The one-line form is synced to every client through `shared-rules/completion-gate.md`.

## Timing

Two triggers.

1. **Before planning.** If the plan depends on an external fact — a standard,
   regulation, platform or tool behaviour, a version, model availability —
   check today's official page first. Model memory has a cutoff and misses
   whatever came after it (2026-12-07 example: a standard published three
   months earlier was absent from memory). This does not mean searching for
   what local source or command output can answer: local authority still
   comes first for repo and machine facts.
2. **When stuck.** One retry with a different approach. If that also fails,
   search at once. Do not guess through a second attempt and do not repeat
   the same unproven idea.

## Sources

Current official or authoritative documents only. Bind URL, version, and date
to the installed toolchain/runtime. Prefer the live canonical page.

過時 / outdated = vendor-replaced, archived, or version-mismatched official pages, plus
blogs/forums/Stack Overflow. Those are not authority.

## Required action

1. WebSearch/WebFetch the current official page.
2. Bind URL + version/date + the exact claim. Mark what could not be opened
   as unverified; a search summary or a secondary source is not confirmation.
3. If that page and local source still disagree, stop and report UNKNOWN. Do
   not fill the gap with a look-alike implementation.

## Forbidden

Guessing include paths, compiler flags, wire sizes, or a disconnected
parser/model when production code exists. Blind retries of the same unproven
idea.
