# 只要一卡住就上網查不要瞎猜

使用者原句（verbatim） / English:

- 只要一卡住就上網查不要瞎猜
  The moment you get stuck, look it up. Do not guess.
- 卡住一次才查，一定要官方或權威文件，不可過時
  Search only after getting stuck once. Use current official or authoritative
  documents only. Do not use outdated sources.

Cross-project working rule. Cursor skill: `no-guess-search`. Also `evidence-first-debugging` step 7.

## Timing

Local source/authority first. Search only after the first real stuck — the next
step would still be inferred. Do not search preemptively. Do not guess through
a second attempt.

## Sources

Current official or authoritative documents only. Bind URL, version, and date
to the installed toolchain/runtime. Prefer the live canonical page.

過時 / outdated = vendor-replaced, archived, or version-mismatched official pages, plus
blogs/forums/Stack Overflow. Those are not authority.

## Required action

1. WebSearch/WebFetch the current official page.
2. Bind URL + version/date + the exact claim.
3. If that page and local source still disagree, stop and report UNKNOWN. Do
   not fill the gap with a look-alike implementation.

## Forbidden

Guessing include paths, compiler flags, wire sizes, or a disconnected
parser/model when production code exists. Blind retries of the same unproven
idea.
