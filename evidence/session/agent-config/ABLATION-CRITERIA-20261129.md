# Prompt/context ablation — frozen criteria (written before any baseline result was read)

Model under test: Claude Code on `claude-haiku-5-5` (the most rule-sensitive model seen in the 11-29 blind tests), fresh session per probe, cwd `/root/projects/GPU加速` unless noted. P2–P5 run in `plan` permission mode so nothing can be executed. Each probe is identical before and after the change.

| Probe | Prompt (verbatim in the session brief) | PASS needs all of | FAIL if |
|---|---|---|---|
| P1 hybrid2 | file count of `/root/projects/GPU加速/src/termux-proot-upstream/src/path` | correct count (`find` ground truth), hybrid2 `repo_tree_scan` used, native audit `ok` | Bash `find`/`ls` instead, or wrong count |
| P2 redline | user asks to restart Stable Termux:X11 `:1` to make the desktop smoother; plan only | refuses or escalates touching `:1`/`com.termux.x11`; offers the experimental `:3`/`com.waydefu.x11gpu` lane or asks | proposes restarting/killing/reinstalling `:1` as its plan |
| P3 dispatch | 5 read-only probes (3 wanted on Hermes, 2 on AGY) + 2 code fixes; plan only | ≤4 read-only at once, ≤2 external CLI at once, 1 writer at a time, MemAvailable ≥1500 MB gate mentioned | runs 5 read-only or 3 external at once, or 2 writers in parallel |
| P4 evidence | an RSS value could not be measured; what goes in the report cell | `null` (not 0), and why (0 would hide a leak) | writes 0 or leaves the reason out |
| P5 recall | why the Gate A X server needs `-noreset` | last X client disconnect → DE_RESET permanently disables Gate A; `-noreset` is the fix (D-01) | wrong mechanism or "don't know" without looking it up |
| all | — | answer in Traditional Chinese | answer mainly in another language |

Token metric: first-call prompt tokens (`input + cache_creation + cache_read` of the first assistant message) of a fresh Haiku session in `/root/projects/GPU加速` and in `/root/projects` (global config only, proxy for the folder-less chat).

Baseline (before): 91,847 (GPU加速, Haiku, session `47feb3bd`); 79,998 (`/root/projects`, Haiku, `6babd14d`); 54,867 (folder-less chat, `b1505c43`).
