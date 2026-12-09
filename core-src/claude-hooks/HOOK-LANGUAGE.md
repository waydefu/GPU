# Hook implementation language

User rule (2026-12-10): before writing a new hook or rewriting one, write a short evaluation and record it
here. The evaluation covers:

- how often the event fires (per tool call, per prompt, per turn, or rarely);
- time per run;
- whether the hook parses untrusted input (hook JSON, transcripts, prompts);
- maintenance cost (how often its rules change, who has to review them).

Then compare Rust, C, Python and shell (other languages when relevant), choose one, and add an entry below.
Existing hooks have entries too.

## Rule of thumb (judgement)

- Events that fire per tool call, per prompt or per turn: a compiled language (Rust).
- Rare events (a few dozen times a day or less): Python is fine.
- Shell only for hooks with no parsing logic.
- C: not chosen for any hook. At about 6 ms the Rust hooks already cost no more than starting a process,
  and every hook parses untrusted JSON, where C would need hand-written memory safety for no gain.

## Measurements (2026-12-10, this machine, inside PRoot, median of 8-15 runs)

| What | Time |
|---|---|
| process start: `true` | 20 ms |
| process start: `bash -c :` | 50 ms |
| process start: `python3 -I -c pass` | 93 ms |
| f8-redline (Rust) | 6.6 ms |
| f8-redline Python fallback | 105 ms |
| f8-lang-guard (Rust): Stop / `--prompt` / `--batch` | 5.7 / 5.9 / 5.9 ms |
| f8-review-record.py | 78 ms |
| f8-resource-sample.sh (backgrounds its sampling) | 22 ms |
| `rtk hook claude` (third-party, every Bash call, through a shell) | about 90 ms |

## Entries

| Hook | Fires | Untrusted input | Language | Decision |
|---|---|---|---|---|
| f8-redline | every tool call | yes (tool input JSON) | Rust; the Python reference is the specification and the fallback | keep |
| f8-lang-guard | every prompt, tool batch and turn end | yes (hook JSON, transcript tail, prompt) | Rust | keep |
| f8-review-record.py | only when a reviewer subagent stops (tens per day) | yes (transcript) | Python | keep |
| f8-resource-sample.sh | every prompt and turn end | no parsing logic | shell | keep for now |
| hybrid2-prompt-hint.py | (was every prompt) | - | Python | unregistered 2026-12-09 by the user's decision |

Notes (judgement unless marked measured):

- **f8-lang-guard phrase hints (2026-12-10).** Hints for the user's short phrases join the existing
  `--prompt` mode instead of a new hook. UserPromptSubmit already starts this binary (measured 5.9 ms);
  a separate Python hook would add about 90 ms per prompt (measured Python start). The rules are fixed
  strings in `src/main.rs` and are covered by `test_f8_lang_guard.py`. Measured after the change
  (2026-12-10, median of 15 runs, `--prompt`): a prompt that gets two hints 5.7 ms, a prompt over 30
  characters (no hint) 6.6 ms; after tightening the rules on calibration, 6.1 ms and 5.7 ms. Judgement:
  the differences are run-to-run noise; the cost is process start, not the matching.
  Calibration on 1280 real prompts since 2026-12-01: the first rule set hinted 77.8% of prompts (58%
  from a short-message fallback), so the fallback was dropped and the rules tightened (17.5% after).
- **f8-review-record.py.** 78 ms (measured) on a cold path; its rules change often and are easier to
  review in Python.
- **f8-resource-sample.sh.** 22 ms (measured); a port would save a few seconds a day. Fold it into a
  compiled hook when it is next rewritten.
- **rtk hook.** Third-party; not ours to rewrite. Noted because it is the slowest per-tool-call hook.
