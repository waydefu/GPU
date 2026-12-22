# claude-hooks — F8 redline guard

`f8-redline.py` is a Claude Code `PreToolUse` hook. It stops agents from accidentally crossing the redlines in `AGENTS.md`, `.claude/rules/gpu-structure.md` and `mem:global/f8-workstation`.

It is a seatbelt against mistakes, not a sandbox against an adversary: it judges only the literal command text, never what a called script does.

## When to change the guard (since 2026-12-22)

Change the guard only for one of these, and name the event in the pull request:
- **a real miss**: a command an agent actually ran (session transcript, `decisions.jsonl`) that crossed a redline and was allowed;
- **a real false deny**: a denied row in `decisions.jsonl` that should have passed;
- **a rule the user asks for** after being told in plain words whether any agent has ever run such a command, or a redline that changed. An agent's own list of possible bypasses that the user agreed to without that sentence does not count;
- **a regression**: a form the base denies and the change allows, or a hang or crash an ordinary command can reach.

A constructed bypass that no agent has run is not a reason to change the guard. Add one line to "Known limits (accepted)" right away: only this README changes, so there is nothing to deploy. A reviewer reports such a bypass as a note, not as a BLOCKER or MAJOR, when the base allows it too. Nothing the guard denies today is loosened by this section.

- **Number it improves:** guard pull requests and their review rounds (7 and 29 in the week of 2026-12-15..21, about 29% of the system's own cost; roughly six tenths of it started from constructed bypasses). The version from before that week's hardening denies 81 of 81 real denied commands too, and of 47,930 distinct commands of 14 days the hardened one adds 20 denies, none of them a real event and 16 of them ordinary commands (`docs/SELF-COST-LEDGER-20261222.md`).
- **Measured by:** merged pull requests that have `redline` in the title and change the rules in `f8-redline.py` or `f8-redline-rs/`, and the verdicts of each in the release ledger; false denies with `scripts/f8_guard_report.py --days 14`.
- **Known gap:** nothing detects a command that was allowed and should have been denied. Such a miss is found by its result: a merged pull request without an approval in the ledger, a deleted directory, a leaked secret.
- **Withdrawn when:** one real push, merge, delete, leak or publication gets past the guard, whether or not its form is listed under "Known limits". That form is then fixed, and the user decides again about this section.

**v2 (issue #153 S1, VISION principle 8): allow or deny, never ask.** Unattended runs must not stop at a confirmation dialog, so the guard blocks only clearly destructive or redline actions and lets everything else through. Every deny carries a stable id and a class:
- `catastrophic`: irreversible or a redline. The agent must not retry; the deny is logged for the user, and the user can lift it with a pass (below) unless the id is never overridable.
- `reroute`: the method is wrong; the message names the right way and the agent corrects itself.

The reason starts `F8 redline: ` and ends `[<id> sha=<12 hex>]` (the sha is the decision log's `cmd_sha`). A catastrophic reason adds three lines in Traditional Chinese for the user (see "User passes").

| # | Redline | id (class) |
|---|---|---|
| 1 | Stable `com.termux.x11`; `termux-x11 :1`; GPU test clients (`glxgears`, `glxinfo`, `eglinfo`, `es2gears`, `es2_info`, `vkcube`, `vulkaninfo`, `glmark2`, `glmark2-es2`, `vkmark`, `f8-gpu`) on display `:1`, including an implicit DISPLAY | `stable`, `display` (catastrophic), `gpu-client` (reroute: pass `DISPLAY=:3`); all three deny by default and only a user pass lifts them (user's decision of 2026-12-21, which made the Stable `:1` redline "nothing unrecoverable": 「只要小工具能重新打開的，能重新叫到 agent 來修或是可逆的，我基本上都沒有問題」; before that they were never overridable). Read-only `dumpsys`/`pidof`/`logcat`/`pm list\|path` are allowed. Ending the whole desktop session (`xfce4-session-logout` on `:1`, `f8desk stop\|restart\|kill`) → `desktop-session` (catastrophic, overridable); closing one program (`xkill`) is allowed. Other X11 tools (`xdotool`, `xinput`, `xrandr`, `xfconf-query`, …) are allowed on `:1`: the lock is against GPU experiments breaking the daily desktop (user's decision of 2026-12-08), so keyboard, input-method and XFCE repairs go through. A GPU client that needs no display passes `DISPLAY=` |
| 2 | Broad kill: `pkill`, `killall`, `xargs kill`, `kill $(pgrep)`, `kill -1`, `kill 0`, `fuser -k` | `kill` (reroute) |
| 3 | adb/scrcpy without `-P 5038` (or `ANDROID_ADB_SERVER_PORT=5038`), any 5037. `f8-adb …` is judged as `adb -P 5038 …`, so it never trips this rule and the Stable rules still apply to its arguments | `adb-port` (reroute). `adb install` and device `pm install` are allowed (a Stable package is still `stable`) |
| 4 | A positively identified write to a live artifact (`proot-fast/out8`, `shard2`, `$PREFIX/bin/f8desk*`, `/usr/local/bin/f8-shard`, also via `cd` or the session cwd): a redirection target; the destination of `cp`/`install`/`ln`/`rsync`; any path of `mv`, `rm`, `rmdir`, `unlink`, `shred`, `tee`, `touch`, `truncate`, `chmod`, `chown`, `chgrp`, `sed -i`, `awk -i`, `find … -delete`; `dd of=`; a live file name copied into a live directory; Write/Edit `file_path`; patch headers. Only mentioning a path (a commit message, `echo`, `grep`, `gh`, `cksum`) or running a live binary is allowed, and so are the repo's deploy scripts (`deploy-proot-candidate.sh`, `rollback-to-fast8.sh`, `release-files.sh`: running a script is not a write form). `make -C <live dir>` and other indirect writes are not seen | `live-direct` (catastrophic) |
| 5 | Writing, re-judging or re-running frozen `evidence/session/gate-a-a1/` (Bash and Write/Edit) | `frozen` (catastrophic, never overridable); read-only commands are allowed |
| 6 | Agent/Task/Workflow while `MemAvailable` < 1500 MB | `mem-floor` (reroute: wait) |
| 7 | Publishing code outside `f8-ship` (`core-src/git-hooks/f8-ship`): `git push` (not `--dry-run`/`-n`/`--help`; a local path `/`, `./`, `../`, `file://` is allowed), `gh pr merge` (allowed only as `pr merge [<pr>] --disable-auto [-R x]`, judged on the arguments before message stripping), `gh repo create --push[=…]`, `gh repo edit --default-branch`, `gh alias set/import`, `gh repo sync <dest>`, and every `gh api` write outside a governance allow-list. A `gh api` call writes when `-X`/`--method` is not GET/HEAD, or without a method when it has `-f`/`-F`/`--field`/`--raw-field`/`--input`; pflag clusters such as `-iXDELETE` are read. Words the shell adds unseen (2026-12-21): a `gh api` call whose last word an unquoted `$(…)` or an opening backtick cuts (`pulls/1/merg$(echo e -X PUT)`, `repos/o/r -f d=$(echo x -X DELETE)`), or in which an expansion inside a word splits it (`merg$x` or `merg${x}` with a value the guard knows, `x='e -X PUT'`; read here as one word, as is a quoted one: over-deny; not seen: other `${…}` forms such as `${x%Z}`, arrays, a changed `IFS`, and values the guard cannot know, from `$(…)`, `read`, `set --` or a sourced file), is denied read or not, unless the cut or split word stands after the endpoint and the REST path is one every method may write (not the repository itself, not `git/refs`; never `graphql`): there the added words change nothing that is not allowed, and a second endpoint is an error of gh's. Before the endpoint they can make it the value of an option and a later word the endpoint (`--include$x repos/o/r/labels --include$x -t repos/o/r/pulls/1/merge` with `x=' --jq'`), so a quoted `-H "X-Note: $msg"` before the endpoint is denied too: over-deny. The same for the subcommand words (git's first, gh's first two): cut by an unquoted `$(…)` (`git pu$(echo sh)`, `gh pr mer$(echo ge) 1`) or split by an expansion (`gh pr mer$x`); before a backtick, which leaves no mark on the word before it, glued or not, only a last word that could still grow into a publishing subcommand (`git pu`, `git conf`, `gh pr mer`, `gh repo s`, `gh p`) is denied, so `gh pr view \`…\`` and `git show \`…\`` stay allowed. Any such call is denied when it has a second positional (gh api takes one endpoint, so another word is a shell expansion such as `{"-fx=1","-HX: y"}`), mentions `method-override` (the `X-HTTP-Method-Override` header), or an argument holds an unquoted-looking brace expansion (`{a,b}`, `{1..3}`; allowed after the endpoint on a REST path every method may write, as `--jq '{name,color}'` reads the same here; a read is not looked at here: the brace reading below sees what bash makes of it) or a field key is not `[A-Za-z_][A-Za-z0-9_[]]*` (a key made by `$(...)` or a brace). Allowed writes: REST endpoints written out literally (segments of `[A-Za-z0-9_.-]` or exactly `{owner}`/`{repo}`; no `.`/`..`, empty segments, `?`, `#`, globs, braces or `:` placeholders; case-sensitive) on `GOV_REPO` under `repos/<o>/<r>/` (the repository itself: PATCH only, no `--input`, no `default_branch`; `git/refs/heads/**`: a bodiless DELETE, not of `main`/`master`, to remove merged branches; GitHub itself refuses deleting the default branch) (settings, topics, labels, milestones, issues and comments, PRs and reviews, branch protection, rulesets, `actions/**`, environments, hooks, security toggles, pages, collaborators…) or `GOV_ROOT` (`user/repos`, `orgs/*/repos`, notifications); and `graphql`/`/graphql` calls whose every `query=` document, read or not, passes the walk: each mutation's top-level fields are on `GOV_GQL` (a GraphQL lexer skips strings and comments; fragment spreads at the top of a mutation, an unbalanced document and a `mutation` token anywhere but at the start of a definition are refused), with no `@file`, `--input`, backtick, gh placeholder (`{owner}`, `:branch`…), brace expansion (`{a,b}`, `{1..3}`) or undeclared `$`. Not on the lists, therefore denied: merges, ref creation and updates, contents, `git/*`, releases, statuses, check runs, branch rename, `update-branch`, gists. A write whose segment is cut by a backtick is denied (use `$(...)`). Claude only: `--client` codex/hermes/agy are out of scope. Also denied: a git alias defined or used inline (`-c alias.*`, `--config-env=alias.*`, a `git config alias.*` that is not `--get*`/`--list`), `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_*`/`GIT_CONFIG_PARAMETERS`/`GH_CONFIG_DIR` and `GIT_CONFIG`/`GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM` other than `/dev/null` on git/gh, and words supplied by `xargs` or a backtick after bare `git`/`gh`, `gh alias`, `gh pr` (none or `merge`), `gh repo` (none, `create`, `edit`, `sync`), or `gh api` (xargs always, but for a read through a plain `xargs -I R`, alone or with `-r`, `-0`, `-t`, whose replace string stands only inside the endpoint, after its first character, and not in the command word: each input line then replaces it inside that word and adds none; a backtick only when it writes); `env -S`/`--split-string` strings are judged as command lines (after `xargs`, as `xargs` followed by the string and the words after it, all its options dropped (none changes what runs): env splits what xargs puts into the string, so `xargs -I{} env -S'gh api repos/o/r/pulls/1/merge {}'` adds words); a command word that a known variable splits (`gh$x` with `x=' api'`) is read a second time as the words bash runs, on copies as the `time` reading is, so it only adds denies; that reading splits no further word, and a command is read so once, at its first such word (2026-12-21); brace expansion (2026-12-21): every command is read once more with its unquoted brace expansions done as bash 5.2 does them (`brace_view`, a port of braces.c: `{a,b}`, `x{1..3}`, `{a..e..2}`, `{01..3}`, nested groups, quotes and `${…}` inside, the bodies of `$(…)`, `<(…)`, backticks), so `gh api …/merge {-XPUT,-fa=b}`, `gh {pr,merge} 5` and `git {pu,}sh` are judged as `-XPUT -fa=b`, `pr merge` and `push sh`, while a quoted `--jq '{a,b}'`, a here-doc body and word, a here-string, a comment, an assignment before the command word and the words of `[[ ]]` stay as written (bash leaves them); a redirection's word that makes one word is that word (`> {<live file>,}` writes it), one that makes none or two stays (bash fails on it); `((…))`, `$((…))` and `$[…]` are arithmetic as bash reads them, only when the inner `(` closes right before a `)` (a `<<` there is a shift and a `#` no comment; `$((cmd) )` is a substitution), and the substitutions inside them are read too; a here-doc inside `$(…)` is skipped with its body, and ends, as bash 5.2 ends it there, also at a line that starts with the end word and has a `)` after it (`E)`, `Ex )`; the rest of that line is read as a new command), a here-doc's end word has its quotes removed as bash does (`$'E'`, `"E\x"`, a backslash-newline), `<(…)` and `&>` are a word and a redirection, not separators, `>&-` takes no target word, and a made word starting with `#` is escaped so it is no comment when read again; more than 400000 characters of expansion, substitutions nested past 8, or a reading past its budget is big-var: one budget for all the brace readings of a command: their scans may pass over 4000000 characters in all (bash's rescan too: each `{` with no match scans to the end of the word, an unclosed `$((` is tried as arithmetic, then as a command) and brace_expand may make 800000 words and characters in all, the levels held while deeper ones expand included (a few thousand unmatched `{` is denied so: over-deny); a `big-var` pass lifts this deny and the other readings still run; `-on` is `-o n`, not a dry run. Threat model: this rule stops Claude from publishing around `f8-ship` by habit or accident; it is not a sandbox against a deliberate evader (shell word splitting alone defeats any text check). Known gaps, all needing deliberate construction: a process substitution before `dd`'s `of=` (`dd if=/dev/zero >(cat) of=<live file>`), `coproc git push …`, a split command word inside the reading of another (`nice$y git$x` with `y=' -n5'`, `x=' push'`: that reading splits no further word, so as not to multiply readings), and options inside an `env -S` string (`env -iS'git push …'`, `env -S'-u HOME git push …'`, `env -S'-C /tmp git push …'`) (found in the 2026-12-21 review, all allowed by main too); a command word that the input or a substitution supplies (`$(cat) pr merge 5`, `echo 'gh pr merge 5' | xargs env`, `xargs nice`, `xargs -I{} sh -c {}`, `xargs bash -c '"$@"' _`; the guard cannot know what runs); an unquoted `$VAR`, `read`, or sourced file whose value holds gh/git options (`-f description=$V` with `V='x -fdefault_branch=feat'`); wrappers the Judge does not strip (`flock`, `watch`, `script -c`, `find -exec`, `rtk <subcommand> git push`); `gh gist create` and `gh release create/upload` publish files without `f8-ship`; aliases defined before this rule; an escaped `\$X:` declaration inside double quotes lets a shell-expanded `$X` pass the declared-variable check (needs deliberate quoting; the field still has to name an allow-listed mutation). | deny |
| 8 | A wait loop on `pgrep -f`: a `while`/`until` word, a `pgrep … -…f` and a `done` right after `;` or a newline (ASCII word boundaries). `pgrep -f` matches its own loop's `bash -c` line, so the loop never ends and outlives the agent that wrote it (`docs/PITFALLS-LOG.md` H1). The body of a here-doc fed to `python*`/`perl`/`node`/`ruby` is not read: it is not a shell command. Was `no-pgrep-wait.py` | `pgrep-loop` (reroute) |
| 9 | A `grep`/`egrep`/`sed`/`awk`/`gawk` command with a regex repeat count of 1000 or more, such as `[^"]{0,4000}`: GNU grep expands `{n,m}` into its automaton, so memory grows with the count (2 MB file: `{0,400}` 8 MB, `{0,4000}` 559 MB; one such grep on 2026-12-08 preceded a full Termux restart). As for rule 8, an interpreter here-doc body is not read. Any other here-doc body is read, one that only fills a file too (`cat > f.ts <<EOF` with `{1,1024}` in the source, next to a grep elsewhere in the command, is denied; write such a file with the file tool): a rule that leaves those bodies out was tried in #280 and withdrawn after three reviews, because the file can be read back as patterns in the same command (`grep -f`, a glob, a second here-doc that holds the reader) and an unquoted body runs its `$(…)` while it is written. In the single-quoted word after `grep`'s letter-only options, one of them with `P`, `\x{2190}` is a PCRE code point and no repeat (not when that word holds a `"` or an odd number of them stands before the `grep`, as inside double quotes; `n="$(grep -cP '\x{3000}' f)"` is denied by that too: over-deny); anywhere else it counts (`grep -E` and awk repeat the `x`). Was `no-regex-bomb.py` | `regex-bomb` (reroute) |
| 10 | `gh repo delete`; `gh api` with method DELETE on `repos/<owner>/<repo>` itself (also `/repos/…` and `https://api.github.com/repos/…`). Judged before rule 7's `ship` reroute, so it is `repo-delete` for Claude too | `repo-delete` (catastrophic) |
| 11 | `gh repo create --public`, `gh repo edit --visibility public`, `gh gist create --public\|-p`, `npm publish` (not `--dry-run`), `gh pr create -R\|--repo termux/termux-x11` (case and `https://github.com/`/`.git` ignored), `gh api -X PATCH repos/<o>/<r>` with a field `private=false` or `visibility=public` (`-f`/`-F`/`--field`/`--raw-field`, also in a short cluster; before `ship` like rule 10). Any client | `make-public` (catastrophic) |
| 12 | A recursive delete (`rm -r\|-R\|--recursive`, `find <paths> -delete` without a name/path/time/size test, the destination of `rsync --delete*`) of `/`, `/root`, `$HOME`, `/root/projects` or a direct child, `~/.claude`, `~/.codex`, `~/.gemini`, `~/.hermes`, `~/.serena`, `~/.local` (under `/root` and `$HOME`), a `.git` (except one whose repository is under `/tmp`, `$TMPDIR` or a `scratchpad` directory), Termux `files`/`files/home`/`files/usr`, `/sdcard`, `/storage/emulated/0`, or an ancestor of any of them. A last component made only of glob characters and dots (`*`, `.*`, `?*`, `.[!.]*`: it can match everything) counts as its directory (`rm -rf *` in a project, `/root/projects/*`, `~/*`); a glob with a literal part (`*.egg-info`, `build*`, `tmp-*`, `out?`) is an ordinary child path, denied only when it can match a protected name there (`~/.c*` matches `.claude`, `.g*` matches `.git`, any glob directly in `/root/projects`). Paths are resolved against the session cwd and `cd`, with `~`, `$HOME` and `$PREFIX` expanded and `..` folded. Subdirectories (`node_modules`, `.claude/worktrees/<x>`, `build/`) are allowed. Also on the device (`adb shell rm -rf /sdcard`) | `delete-root` (catastrophic) |
| 13 | `mkfs*`, `mke2fs`, `mkswap`, `wipefs`, `blkdiscard` (not `--help`/`--version`); `dd of=/dev/<block device>` (`block/`, `sd*`, `mmcblk*`, `nvme*`, `loop*`, `dm-*`, `mapper/`, …); a `cp` destination, redirection target or `tee` file under `/dev/block/`, `/dev/sd*`, `/dev/mmcblk*` or `/dev/nvme*` (other `/dev/` files such as `/dev/null` are not disks) | `disk-device` (catastrophic) |
| 14 | Deleting (not overwriting) `~/.claude/hooks/bin/f8-redline*` or anything in `~/.local/share/f8-git-hooks/`: `rm`, `unlink`, `rmdir`, `find -delete`, `rsync --delete`, a `mv` source, a recursive delete of a directory holding them; globs that can match `f8-redline` count. `cp`/`install`/`mv` onto the guard binary is allowed (onto the git hooks it is rule 18). Also: a recursive delete (`rm -r`, `find -delete` without a test, `rsync --delete` destination) or a `mv` source of `~/.local/state` (the directory above the guard's state), or a match-all glob there (`~/.local/state/*`) or a glob above it that can match it (`~/.local/st*`), with its own reason (`這條指令會刪掉守門程式的紀錄和你設的放行。`). The state directory `~/.local/state/f8-redline` itself, and a glob with a literal part that can match it (`~/.local/state/f8*`), stay `guard-pass` (rule 16). `rm -r ~/.local/state/f8-redline/..` is `~/.local/state`, so it is `guard-delete`. Other `~/.local/state/<x>` may be deleted. Also (2026-12-16) a Write/Edit/MultiEdit/NotebookEdit of the installed guard, `~/.claude/hooks/bin/f8-redline*` or `~/.claude/hooks/f8-redline.py` (the binary hands its input to that `.py` when the two differ, so writing it replaces the guard; `cp`/`install`/`mv` onto them stays allowed, `install.sh` uses it), and of a Claude settings file (`settings.json` or `settings.local.json` in a directory named `.claude`, any project or home) whose new text (Write `content`, Edit `new_string`, every MultiEdit `new_string`) contains `disableAllHooks`; for `~/.claude/settings.json` and `settings.local.json` also an Edit/MultiEdit whose `old_string` contains `f8-redline`, and for `~/.claude/settings.json` a Write whose content lacks `hooks/bin/f8-redline`. Paths resolve against the session cwd. Own reason (`這個修改會改掉或關掉守門程式本身。`). Other settings edits (a permission, an env var) are allowed | `guard-delete` (catastrophic) |
| 15 | `hermes chat`, `agy -p\|--prompt` (any path ending in `/agy`), `codex exec`, `claude -p\|--print` while `MemAvailable` < 4100 MB (`F8_REDLINE_EXT_MIN_MB` overrides; read like rule 6, `F8_MEMINFO` for tests). Options and their values before the subcommand are skipped (`codex -m gpt-6 exec`, `hermes --provider openai-codex chat`; a word after an option is its value unless it is the subcommand). `codex e` is not matched: `codex` was not on PATH when this was written, so the alias was not checked. `--help`, `--version` and other subcommands always pass | `mem-external` (catastrophic) |
| 16 | An agent granting itself a pass. (a) Running `f8-allow`, unless that invocation is exactly `--list`, `--help` or `-h`: a word whose basename is `f8-allow` as the command word once the wrappers (`env`, `sudo`, `nohup`, `timeout`, `command`, `exec`, `xargs`, `f8-heavy`, `rtk`, `nice`, …) are stripped; the script operand of `python*`, `bash`/`sh`/`zsh`/`dash`/`ash`, `perl`, `node`, `ruby`, `source`/`.` after their options (`python3 ~/.local/bin/f8-allow …`); the command run by `find -exec` or a launcher (`watch`, `strace`, `flock`, …); a `$(…)`/backtick in command position whose text names it (`"$(which f8-allow)" …`, `$(command -v f8-allow) …`); a variable assigned such a word or such a substitution and used as the command (`A=f8-allow; $A …`, `X=$(which f8-allow); "$X" …`); the same inside `bash -c`/`eval` text, a here-string to a shell that reads its stdin or the arguments of an `echo`/`printf` piped straight into one (`bash <<< '…'`, `echo '…' | sh`; see Known limits), and a whole word `f8-allow` in the script text of `python* -c`, `perl -e`, `node -e`, `ruby -e`, `bun -e`, `lua -e`, `php -r`, `deno eval`, of a here-doc whose line names `python*`/`perl`/`node`/`ruby`/`deno`/`bun`/`php`/`lua` (`python3 - <<'X'`, `cat <<'X' | python3 -`), of a here-string to one (`python3 <<< '…'`), and of the arguments of an `echo`/`printf` piped straight into one that reads its stdin (no script operand, or `-`: `echo '…' | python3`, `printf '…' | python3 -`; not `echo … | python3 -c '…'`); in an awk program, a whole word `f8-allow` inside `system(…)` or in a string next to a `|` (`awk 'BEGIN{system("f8-allow …")}'`, `print … | "f8-allow …"`, `"f8-allow …" | getline`). Such script text that names the pass directory or the state directory as a whole is denied too, while text that reads the decision log is not. As a plain argument it is not a run and passes: `which f8-allow`, `grep f8-allow README.md`, `cat`/`sed -n`/`diff`/`chmod` of any f8-allow path, `git add\|commit\|mv\|rm …`, `gh pr create --title "… f8-allow …"`; git/gh message text is not judged (`-m msg`, `-m"msg"`, `-am msg`, `--message=…`, gh `-t`/`-b`/`--title`/`--body`). (b) The passes: any command but a read-only one (`ls`, `cat`, `head`, `tail`, `stat`, `wc`, `grep`, `find` without `-delete`/`-exec`/`-fprint…`, `jq`, `test`/`[`/`[[`, `echo`, `printf`, `sha256sum`, `md5sum`, `diff`, `cmp`, `file`, `od`, `xxd` without `-r`, `realpath`, `readlink`, `tree`, `rg`, `less`, `more`, `du`) in which a word names the pass directory `~/.local/state/f8-redline/allow` (or the `F8_REDLINE_ALLOW_DIR` directory) or anything in it, or the state directory `~/.local/state/f8-redline` as a whole (`<state>`, `<state>/`, a glob there that can match `allow`): as a path (`~`, `$HOME`, `..` and the cwd resolved) or written out inside a longer word (`of=…`, `python3 -c '…'`), where paths are first normalised lexically (`//`, `/./`, `x/../` folded; a leading `..` stays, also after `/`). Inside a word the tail `state/f8-redline/allow` (or `state/f8-redline` as a whole) counts only when what is written right before it can end at the real directory: nothing (a string such as `".local/state/…"` after `Path.home() /`), or, after a leading `$VAR`, a glued option (`-o/…`) and leading `..`, components that are the last components of `<home>/.local` (`~/.local/state/…`, `HOME + "/.local/state/…"`, `../state/…`, `$X/state/…`). So `/tmp/x/state/f8-redline/allow`, a scratchpad, `~/x/state/…`, `/tmp/root/.local/state/…` and a fresh mktemp directory are not it: `$(mktemp …)/…` whose substitution runs only `mktemp` with options and a template (no `;`, `|`, `&`, `<`, `>`, `$`, backtick or parenthesis in it), or a variable assigned exactly once in the command, by such a substitution (`d=$(mktemp -d)`; a second `d=…` or a `d+=…` ends it, and then the `$(mktemp …)` form is not trusted either), never with a `..` after it. `/proc/<pid>/root/…`, `/proc/<pid>/cwd/…` (also `self`, `thread-self`) can be any directory, so a tail after them always counts. A glob with a literal part next to the state directory that can match it (`~/.local/state/f8*`, `…/f8-red?ine`) names it too (a match-all `~/.local/state/*` is rule 14). A tree copied, moved or linked (`cp`, `mv`, `rsync`, `ln`) where it can become the pass directory (`cp -r /tmp/f8-redline ~/.local/state/`, `rsync -a /tmp/x/ ~/.local/state/`, a glob that can match), and `tar -x` with `-C`/`--directory` (or the known cwd) or `unzip -d` at the pass directory or above it, are denied; when `F8_REDLINE_ALLOW_DIR` is set, its last two components count the same way. A tail glued to a longer name is not it (`mystate/f8-redline/allow`, `f8-redline-x/allow`, `build/allow`, `docs/f8-redline/allowlist.md`, `~/.local/state/myapp/allow`). A redirection into it is denied even for a read-only command. A sed script that is one plain `s` command (no `w` or `e` flag, `sed -i 's|old|~/.local/state/f8-redline/allow|' README.md`) is pattern text and not judged as a path; any other sed script (`w file`, several commands) still is. So `cp -r x <state>/`, `mv`, `rsync`, `ln -s` (either direction), `tar -C`, `unzip -d`, `perl -pi`, `curl -o`, `git clone`, `rmdir <state>` and `rm -rf <state>` are denied. The other files in the state directory (the decision log and its rotations) are only guarded against a positively identified write or delete: a redirection, `rm`, `mv` (either side), the `cp`/`install`/`rsync` destination, `truncate`, `tee`, `dd of=`, `sed -i`/`perl -i`, `ln` (either side), `touch`, `chmod`/`chown`, the `tar`/`unzip` extraction directory, `curl -o`/`wget -O`, `sort -o`. Anything else reads it freely (`python3 -c '…open(".../decisions.jsonl")…'`, `jq`, `awk`, `sort`, `tail -f`). (c) Write/Edit, patch headers and code-tool literals into the pass directory | `guard-pass` (catastrophic, never overridable) |
| 17 | A heavy command run outside `f8-heavy` while memory is short. The classes, by the real first word after the wrappers are stripped (`MemAvailable` each needs, table `HEAVY_NEED_MB`): **H1** `playwright test` (3000 MB); **H2** `npm\|pnpm\|yarn [run] build\|test\|test:*` (1500); **H3** `tsc`, `eslint` (1500); **H4** `vitest` (1500); **H5** `cargo build\|test\|check\|clippy` (1500). H1, H3 and H4 also through `npx`, `pnpm exec\|dlx` and `yarn` (H1 also as `pnpm playwright test`), and every class through `corepack` (`corepack pnpm@9 build`; only this rule looks through `corepack`, for the other rules it stays the command word). Denied only when `MemAvailable` is below 1500 + need + ramp, where ramp is the need of the jobs `f8-heavy` admitted less than 120 s ago (`/tmp/f8-heavy.lock.info`, `.2.info`), the formula `f8-heavy` uses. The need can differ: `f8-heavy` also reads `package.json` and script files, so a package script that runs Playwright (`npm run test:e2e`) needs 4500 MB there and 3000 MB here; unreadable memory allows. The neediest match decides for the whole command. Not matched: anything run by `f8-heavy` or `f8-shot` (also inside its `bash -c`, `eval` or `env -S` text, and in a here-doc: one for a shell it runs, or one for another command (`cat > run.sh <<'E' && f8-heavy bash run.sh`, `cat <<'E' | f8-heavy bash`) when it runs every shell on that line), on-device commands (`adb shell …`), `--help`/`-h`/`--version`, `playwright test --list`, `vitest list` (`list` as the first argument), `tsc --init`, `eslint --print-config` (options before a `--`), H2 and H4 narrowed to 1–5 files (`vitest run a.test.ts`; a directory, a glob or a name filter is not a file, a `"$f"` and what `xargs` adds count as one), `corepack enable\|prepare\|use`. Judged after every other rule, so a catastrophic deny never hides behind this reroute | `heavy-direct` (reroute: `f8-heavy <cmd>`, or `f8-heavy bash -c '<cmds>'` when it has `cd`, `VAR=`, a pipe or `&&`) |
| 18 | Turning off or replacing the leak scan that runs before a push (2026-12-14, #153; every client, always on). (a) Setting `F8_SHIP_SCAN`, the program `f8-ship` runs as its scanner: `F8_SHIP_SCAN=`, `F8_SHIP_SCAN+=` or an element `F8_SHIP_SCAN[…]` as a command prefix, through `env` or as a bare assignment; the name or an element, with or without a value, as an argument of `export`/`declare`/`local`/`readonly`/`typeset` (the bare name passes with `declare`/`typeset`/`local`/`readonly -p` and with `export -n`, read as options only before the first operand or `--` as bash does: `export F8_SHIP_SCAN -n` and `export -- -n F8_SHIP_SCAN` export it; `export -p NAME` exports it); the variable a builtin sets, read as its getopts does (`printf -v NAME`, `read [-a NAME] NAME…`, `mapfile`/`readarray ARRAY`); the variable of `for`/`select` (`set -a` exports it); a nameref or plain value `r=F8_SHIP_SCAN` (`declare -n r=F8_SHIP_SCAN; r=…`); and `${F8_SHIP_SCAN=…}`/`${F8_SHIP_SCAN:=…}` anywhere in the command text. Also inside `bash -c`/`eval` text. Reading it (`echo $F8_SHIP_SCAN`, `${F8_SHIP_SCAN:-x}`, `declare -p F8_SHIP_SCAN`, `printf '%s' F8_SHIP_SCAN`, `grep F8_SHIP_SCAN f`) passes. (b) A positively identified write (the forms of rule 4: a redirection, the destination of `cp`/`install`/`ln`/`rsync`, any path of `mv`, `rm`, `tee`, `touch`, `truncate`, `chmod`, `chown`, `sed -i`, `dd of=`, Write/Edit `file_path`, patch headers, code-tool literals) to `~/.local/share/f8-git-hooks/` or anything in it, `~/.local/bin/f8-ship` or `~/.local/bin/f8-prepush-scan` (under `/root` and `$HOME`), and `cp`/`mv`/`rsync`/`install`/`ln` of a source named `f8-ship` or `f8-prepush-scan` into `~/.local/bin`. Deleting a git hook stays `guard-delete` (rule 14, judged first). (c) git: `-c core.hooksPath…` or `--config-env=core.hooksPath…` on any subcommand; `git config` that sets or unsets `core.hooksPath` in any scope (a value or a `set`/`unset` word before the key, or `--unset*`; the key is matched case-insensitively; `--get*`/`--list`/`-l`/`get`/`list` and a bare `git config [--file|-f|--blob|-t|--type|--default x] core.hooksPath` only read and pass, also with a unique prefix of a valued long option as git takes it (`--fil x`, `--ty path`, `--comm` takes the next word, so `--comm --get core.hooksPath x` writes on git 2.45+); a prefix shared with a flag (`--b`) is ambiguous to git and its next word counts as an operand; without a subcommand git stops reading options at the key, so every word after it is a value: `git config core.hooksPath --comment x` and `core.hooksPath -x` set it; the key counts in any operand, so the value of an option the guard does not know does not hide it, and `git config alias.x core.hooksPath` is denied too), or removes or renames the `core` section (also abbreviated: `--rem core`, `--ren core x`; `--remove-section`/`--rename-section`/`remove-section`/`rename-section core`); `git push` with `--no-verify` or a prefix git accepts for it (`--no-veri`, `--no-verif`), or with `HOME` or any `GIT_CONFIG*` variable set on the command, `HOME` removed by `env -u HOME`/`--unset[=]HOME`/`-i`/`-`, or `HOME`/`GIT_CONFIG*` exported (or `HOME=` assigned, or `unset HOME`) in an earlier segment of the same command line (another `HOME` or `GIT_CONFIG_GLOBAL=/dev/null` drops the global `core.hooksPath`, so unlike rule 7 no value is exempt), unless it is `--dry-run`/`-n`/`--help` or goes to a local path (`/`, `./`, `../`, `file://`). The value of an option that takes one is not read as a flag, here and in rule 7 (`git push --repo -n origin main` is a real push). For Claude those pushes are already `ship` (rule 7, judged first); this is what stops them for Codex, Hermes and AGY, which rule 7 leaves out. Allowed: reading (`cat`, `diff`, `sha256sum`, `cp <installed> /tmp/…`), `git commit --no-verify`, every other `git config` and `git -c`, running `install-global-hooks.sh` (a script is not a write form), editing the sources in a repository, `.git/hooks/*`, `.f8-prepush-allow` | `scan-off` (catastrophic; the user can lift it) |
| – | Clients only: an interactive shell with no command; a Hermes command that ends inside a frozen/live directory or stores such a path in a variable; a code tool that starts a process; an unknown `--client` | `tty`, `cd-state`, `env-state`, `code-tool`, `unknown-client` (reroute) |
| – | A variable that expands past 64 KiB | `big-var` (reroute) |
| – | A bug in the guard | `internal-error` (reroute; a rule pass never lifts it, a one-time sha pass can) |

Out of reach of a text matcher, so not judged: `xargs rm -rf`, `find -exec rm`, `python -c 'shutil.rmtree(…)'` and other deletes done by a program, and an agent editing the guard's own installed files or settings beyond the forms of rule 14 (the installed leak-scan tools are rule 18).

**How it judges:**
- It tokenises the command with `shlex`. Quotes, comments and here-docs are handled, along with `$((…))`.
- It tracks variables, `cd`, pipelines and loop blocks.
- It recurses into `bash -c`, `eval`, `adb shell`, `$(…)` and here-doc bodies fed to a shell.
- It judges every simple command by its real first word, after stripping keywords, env assignments and wrappers.
- Frozen evidence may only be touched by read-only commands; the other protected targets are denied only for the write or delete forms listed above.
- The first deny that no user pass covers wins.
- Bad input → allow. An internal error → deny (`internal-error`).
- `Monitor` and `mcp__terminal__run_in_terminal` commands are judged like Bash. The terminal tool's absolute `tool_input.cwd` replaces the session `cwd`. Known limit: when a terminal tab is reused, the shell's own cwd and variables are invisible to the hook; it is a seatbelt, not a sandbox.

## Decision log

Every deny, and every allow that a user pass made possible, appends one JSON line to `~/.local/state/f8-redline/decisions.jsonl` (`F8_REDLINE_LOG` overrides the path; an empty value turns logging off):

```json
{"ts": 1796900000, "client": "claude", "tool": "Bash", "id": "repo-delete", "class": "catastrophic", "cmd_sha": "1bb75d19aaf8", "word": "gh", "decision": "deny", "via": "hook"}
{"ts": 1796900100, "client": "claude", "tool": "Bash", "id": "repo-delete", "class": "catastrophic", "cmd_sha": "1bb75d19aaf8", "word": "gh", "decision": "allow-by-pass", "pass": "sha-1bb75d19aaf8-repo-delete.json", "via": "hook"}
```

- `cmd_sha` is the first 12 hex of SHA-256 over the client (`claude` for Claude), the tool name, the cwd and the judged text (the command, the Write/Edit path, or the code), joined by NUL: the same sha the reason shows. The same command in another cwd, tool or client is another sha. The command text itself is never written.
- `word` is the first word of the simple command that tripped the rule; `client` is `claude`, `codex`, `hermes`, `agy` or `unknown`.
- `via` (last key) says how the guard was run: `hook` for the configured hook calls (`claude-settings-hooks.json` and `f8-redline-client` set `F8_REDLINE_VIA=hook`), `direct` otherwise (an empty, unset or non-UTF-8 `F8_REDLINE_VIA`, e.g. a test script running the judge by hand). Analyses count only rows with `via != "direct"`; rows before 2026-12-16 have no `via`. `heavy.jsonl` has no `via`.
- A failure to write the log never changes the decision or the output. Python and Rust write the same keys and values (only `ts` may differ).

### heavy.jsonl (rule 17)

Every command that matches rule 17, allowed or denied, appends one line per match to `heavy.jsonl` in the decision log's directory (so `F8_REDLINE_LOG` moves both, and an empty value turns both off):

```json
{"ts": 1796900000, "client": "claude", "class": "H2", "need": 1500, "mem_mb": 2000, "ramp_mb": 1500, "verdict": "deny", "cmd_sha": "0a1b2c3d4e5f"}
```

- `class`, `need`: the match. `mem_mb`: `MemAvailable` (`null` when unreadable). `ramp_mb`: the ramp term. `cmd_sha`: as in the decision log; never the command text.
- `verdict` is the verdict of the whole command, the same on each of its rows: `deny`, or `pass` (enough memory, unreadable memory, or a deny lifted by a user pass).
- A command that another rule denied did not run, so it has no row.
- A failure to write changes nothing, and only a regular file is written (a fifo would block; the decision log has no such check). The file is not rotated (about 150 bytes a row, some 30 rows a day in the replay of one week).

Test overrides: `F8_MEMINFO` (also used by rules 6 and 15), and, read only when `F8_MEMINFO` is set, `F8_HEAVY_LOCK` (the path in place of `/tmp/f8-heavy.lock`) and `F8_REDLINE_NOW` (the clock, for `ts` and the age of an admission; not for the expiry of passes). They come from the hook's own environment; a judged command cannot set them.

## User passes

The agent cannot lift a deny; the user can, from their own terminal, with `f8-allow` (`f8-redline-rs/install.sh` installs it to `~/.local/bin/f8-allow`). A pass is a JSON file in `~/.local/state/f8-redline/allow/` (`F8_REDLINE_ALLOW_DIR` overrides; mode 600):
- `{"sha": "<12 hex>", "id": "<rule id>", "until": <unix time>}` lifts that rule's deny of that one command once. A second, different deny in the same command still denies (it needs its own pass). A sha pass without `id` is ignored. Use is atomic: before allowing, the guard removes the file, and if that fails (another call used it first) the deny stands.
- `{"id": "<rule id>", "until": <unix time>}` lets every deny of that rule through until `until`. It lifts only that rule: the rest of the command is still judged.
- Ignored: files that are expired, malformed, oversized, not a regular file (a symlink, a directory), or whose `until` is not a finite number or lies more than 24 h 5 min ahead.
- Never liftable: `frozen` and `guard-pass` (`stable`, `display` and `gpu-client` are liftable since 2026-12-21, rule 1). `internal-error` is never lifted by a rule pass (`--rule`), only by a one-time sha pass. Writing passes or the decision log, or running `f8-allow` other than `--list`/`--help`/`-h`, is itself denied (`guard-pass`, rule 16). Developers and reviewers cannot run `f8-allow` through the guard either; they test it with `python3 -B core-src/claude-hooks/test_f8_allow.py`.

A catastrophic deny's reason has four lines. The first is for the agent; the second tells the agent to relay the sentence to the user in plain Traditional Chinese, without retrying or granting itself a pass; the last two are the commands for the user:

```text
F8 redline: deleting a GitHub repository cannot be undone. Do not retry: this is logged for the user to decide. [repo-delete sha=1bb75d19aaf8]
給使用者（請用繁體中文白話轉述；不要重試，也不要自己放行）：這條指令會刪除整個 GitHub 倉庫，刪了救不回來。
放行幾小時：f8-allow --rule repo-delete --for 3h
只放行這一次：f8-allow 1bb75d19aaf8
```

For an id that can never be lifted, the last two lines are one line, `這一類不能放行。`. For `guard-pass` the first line ends with `Do not run this command again as it is.` and the second says `不要原樣重跑` instead of `不要重試` (the same edit may go through Edit/Write); its last line is the command the agent tried to run (for the user to run instead) when the guard can tell and `f8-allow` would accept it (an unknown id gives the generic line, a `--for` that is 0 or over 24 h becomes `3h`, and a never-liftable id or `--rule internal-error` gives `這一類不能放行。`), otherwise `放行只能由使用者在自己的終端機執行 f8-allow。`. A reroute deny stays one English line. The sentences and short labels live in one table, `ZH` in `f8-redline.py` (Rust carries the sentences; `f8-allow` carries the labels, and `test_f8_allow.py` checks the copies agree).

To let one denied command through once (sha from the reason; valid for 1 hour by default). `f8-allow` looks the sha up in the decision log (the latest line with it; `F8_REDLINE_LOG` applies) and writes a pass for that line's rule only; with no such line it refuses and points to `--rule <id>`:

```sh
f8-allow 1bb75d19aaf8
```

To let a rule through for a while (default 3 hours; `--for` takes `30m`, `2h`, at most `24h`):

```sh
f8-allow --rule repo-delete --for 3h
```

To see or withdraw passes:

```sh
f8-allow --list
f8-allow --revoke sha-1bb75d19aaf8-repo-delete
```

`f8-allow` answers in one line of Traditional Chinese (`已放行「刪除 GitHub 倉庫」這一類操作，到 15:30 為止。`); a refusal is one Chinese line on stderr with exit 2. `--list` replaces control characters in file names and fields with `?`; the temporary pass file is opened with `O_EXCL|O_NOFOLLOW` (a stale or planted one is unlinked first).

## Two implementations

- **`f8-redline.py` is the reference.** Every rule change goes here and into `f8-redline.cases.tsv` first.
- **`f8-redline-rs/` is the deployed Rust port.** Its contract: byte-identical stdout and exit code to the Python for every stdin. It has no crate dependencies; Python's `re`, `json`, `shlex`, `str()` and character classes are re-implemented by hand. The character tables are generated from Python 3.12.3, and `test.sh` fails when `python3` is a different version.
- **Cost per call in PRoot, including the `sh` wrapper:** about 15 ms for Rust, about 70–100 ms for Python.
- **Rule 17's cost** (2026-12-10, hook process alone, median of 15 interleaved runs, before → after): Rust 4.8 → 4.8 ms for a command that does not match, 4.8 → 5.6 ms for one that matches and passes, 4.6 → 5.5 ms for one that is denied.

To change a rule:
1. Edit the Python and the cases.
2. Mirror the change in `src/main.rs`.
3. Run `f8-redline-rs/install.sh`. It builds the binary, runs `test.sh`, `diff.py` and `brace_diff.py` on it (random seed, printed; 0 differences required), and only then does it install the reference `f8-redline.py` to `/root/.claude/hooks/` and `mv` the binary to `/root/.claude/hooks/bin/f8-redline`. On any failure before that, both installed files are left untouched.

**Drift guard:** the binary embeds the `.py` it was built from. If `/root/.claude/hooks/f8-redline.py` differs (path overridable with `F8_REDLINE_PY`), it hands the same stdin to `python3` and relays the answer, and it warns on stderr that the build is stale. `f8-redline-rs/test.sh` and `diff.py` set `F8_REDLINE_PY` to the reference in the same tree when the caller did not, so a test never silently compares against an installed copy.

Run every harness under `ulimit -v`. An exponential `A=$A$A` input against a build without the 64 KiB expansion cap ran the phone out of memory once (2026-12-01).

## Wiring: `install-wiring.py` (2026-12-10, #153 S2)

All of Claude Code's hooks live in one file, `claude-settings-hooks.json`: it is the exact value of the `hooks` key
of `~/.claude/settings.json`. Change the wiring there, never by hand in settings.json.

`python3 -I install-wiring.py [--dry-run]` copies the hook scripts this directory owns (`f8-resource-sample.sh`,
`f8-notify.py`, `f8-handoff-check.py`, `f8-redline-client`) and the manifest (as `~/.claude/hooks/settings-hooks.json`) into place, writes
`~/.claude/hooks/DEPLOYED.sha256`, backs up settings.json (`settings.json.pre-wiring-<time>`) and replaces only its
`hooks` key. It stops before touching settings.json when a file the manifest runs is missing. The binaries and
`f8-review-record.py` keep their own installers. New sessions pick up the change; rollback is copying the backup back.

`f8-rules check` then verifies (and turns red when any of this drifts):

| Check | Fails when |
|---|---|
| `claude hooks match deployed manifest` | a hook was added, removed or edited in settings.json, or the manifest is not installed |
| `claude redline wired and fails closed` | the redline hook is missing, doubled, or lost `onFailure: "block"` |
| `claude hook files present` | a `/root/...` file a hook command runs is missing |
| `claude hook files match DEPLOYED.sha256` | an installed script or the manifest changed after install |
| `git global hooksPath`, `git global pre-push and scanner` | `core.hooksPath` is unset or elsewhere; `pre-push` or `f8-prepush-scan` is missing or not executable |

`f8-rules selftest` includes the red cases (redline unplugged, redline set back to fail open).

What the manifest wires (S2 changes marked):

| Event | Hooks |
|---|---|
| PreToolUse | f8-redline with **`onFailure: "block"`** |
| PostToolUse (`Bash`) | `rtk hook claude` (third party; timeout 10 s, failure passes); moved here from PreToolUse on 2026-12-10, see "rtk" below |
| UserPromptSubmit, Stop | resource sample; f8-lang-guard; Stop also **`f8-notify.py`** |
| **SubagentStart** | resource sample (`agent_type`, `agent_id`) |
| SubagentStop | f8-review-record.py (`f8-reviewer` only); f8-handoff-check.py (`f8-implementer` and its two variants only); **resource sample** |
| **StopFailure** | resource sample (`detail` = the API error, e.g. `rate_limit`); **`f8-notify.py`** |
| **PermissionDenied** | resource sample (`detail` = tool name; the reason text is not stored) |
| **Notification** | resource sample (`detail` = notification type); **`f8-notify.py`** |
| PostToolBatch, SessionStart (compact) | f8-lang-guard |

**`onFailure: "block"`** (Claude Code 2.1.337, read from its settings schema): set on a command hook entry, a hook
that cannot start, times out, exits with a code other than 0 or 2, or prints invalid JSON counts as exit 2, so the
tool call is blocked. It is ignored on Stop and SubagentStop. Only the redline hook has it: a broken language guard,
sampler or notifier must not stop the session. The redline answers in JSON with exit 0, which stays a verdict.

**rtk (2026-12-10, #153).** No hook may change a tool input. Auto mode reviews the call the model wrote; when a
PreToolUse hook returns `updatedInput`, Claude Code answers "auto mode classifier gave no verdict" for that call
and for every other call of the same response, and each one has to be issued again in a response of its own.
`rtk hook claude` on PreToolUse did that for every command it has a filter for (`grep` -> `rtk grep`): 268 such
answers in the session files of 2026-12-08..10 (83 in main sessions, 185 in subagents), against 122.5K to 250.5K
tokens a day that `rtk gain -d` reports saved. `rtk-pipeline.toml` (installed as `~/.config/rtk/pipeline.toml`)
turns the rewrite rule off and condenses the output after the command has run: PostToolUse `updatedToolOutput`,
which Claude Code 2.1.335 and 2.1.337 accept for every tool when it has the tool's own output shape. What it does
to an output (rtk 1.2.0, measured): under 512 bytes nothing; above that ANSI codes and progress bars go and
repeated lines become one line and `[xN]`; past 300 lines the first 50 and the last 200 stay with
`[N lines elided]` between them; a line longer than about 2000 characters is cut with `[+N chars]`. Whatever was
removed is named at the end as `rtk recall <hash>`, which returns stdout and stderr in full. This now applies to
the output of every Bash command, not only the ones rtk has a filter for (`python3 -c`, `sed`, a script). A
command with the word `rtk` anywhere in it is not touched (`rtk recall`, `ls; rtk recall x`, also `grep -rn rtk .`).
A result with `interrupted: true` and a failed command (PostToolUseFailure, not wired) are not touched either. A
pipeline file rtk cannot load makes it fall back to its default silently: nothing is condensed, and nothing is
rewritten because PreToolUse no longer runs rtk; `rtk pipeline validate` shows it. Rollback of this change: the
settings.json backup, and delete `~/.config/rtk/pipeline.toml` (or put back its `.pre-wiring-*` copy); with the
old wiring and this file together rtk does nothing at all. On ten everyday commands (88,021 characters, each cut at Claude Code's own 30,000) the rewrite gave
62,139 and this pipeline 74,259; in the Bash results of those three days 1.3% were longer than 300 lines, 3.6%
of all Bash output. Hook time, 15 runs, median: 25.7 ms before (PreToolUse, `git status`), 11.1 ms now on a
20-line output, 29.3 ms on a 400-line one (`true` 3.6 ms). `test_install_wiring.py` runs the real binary when it
is installed, with the default pipeline as the case that must rewrite. rtk reads the pipeline file on every
call, so sessions already running stop rewriting as soon as it is installed and condense nothing until they are
restarted. Not checked in a live session before the install: the first new session after it should show a
400-line `seq` cut with the recall line.

**`f8-notify.py`**: forwards a Notification to the Android shade through Termux's `termux-notification`, one
notification per session (`--id`, replaced by the next one). Not forwarded: `auth_success`, `computer_use_enter`,
`computer_use_exit`, `quota_auto*` (`F8_NOTIFY_SKIP` replaces this list; an entry ending in `*` is a prefix). The message is passed as one argv element, cut to
300 characters; the hook prints nothing and always exits 0.

The same hook reports the end of a turn from **Stop** and **StopFailure**, because the desktop app was never seen
raising Notification (the hooks reference says every surface fires the same events and documents `idle_prompt` about
60 s after a reply; on 2026-12-10 the ledger held 129 turn ends, 76 followed by more than 90 s of silence, and no
Notification row). Since 2026-12-15 (the user asked that it say which chat and what) the title is the chat's name,
the last `custom-title` record in the last 256 KiB of `transcript_path` (Claude Code re-appends it every few dozen
KiB; without one, the project folder, and a linked worktree shows its repository's name). A Stop's text is the first
sentence of `last_assistant_message` (headings, code, tables and rules skipped, Markdown marks removed, 80
characters), or `等你決定：<question>` when the reply's last line is a question; without a reply, `這一輪結束了`. The
number of background tasks still running follows when there are any. StopFailure stays `這一輪因錯誤中斷（<error
type>）`. The reply's first sentence therefore shows on the notification shade and the lock screen;
`F8_NOTIFY_PLAIN=1` (in `settings.json` `env`) restores the fixed text and the folder title for every event and
forwards neither the transcript, the reply nor a Notification's message (which can name a command). A Stop
less than 15 s (`F8_NOTIFY_MIN_TURN_S`, 0 = off) after the session's last UserPromptSubmit row in the resource ledger
is not reported, since the user is still at the screen; no such row in the last 256 KiB means a long turn. Known
limits: the ledger row is written up to about 3 s after the prompt (the sampler reads the battery first), so the
real threshold is 15 to 18 s, and a turn that ends before its row is written is reported; a turn another hook blocks
from stopping is still reported (the real end replaces it); a short turn started by
a background agent's report rather than by the user is skipped too. SubagentStop is not wired: a subagent ending is not
the user's turn, and its parent's Stop follows.

**Tools outside the redline matcher (review item B4, ruling 2026-12-10).** The redline judges shell commands and file
writes; the write-capable tools below are left out on purpose:

| Tool | Ruling | Why |
|---|---|---|
| `start_session`, Agent sessions | not matched | the new session runs under the same global hooks |
| `EnterWorktree` | not matched | creates a worktree inside the repository; removable |
| Google Drive / Calendar / Docs / Sheets / Slides writes | not matched | remote and recoverable (trash keeps 30 days, a share can be revoked); the redline cannot judge their arguments as text. Accepted limit: `share_file` can share a file with anyone |
| artifact publish | not matched | artifacts start private; these tools cannot share them |
| browser `javascript_tool` | not matched | runs inside the page, cannot reach local files |
| delete tools (`delete_session`, `delete_artifact`) | not matched | the user confirms each delete in the app |

## Install (redline entry, history)

The entry below is now part of `claude-settings-hooks.json` (with `onFailure: "block"` added on 2026-12-10). If the binary is missing, not executable or cannot run (exit 126/127), the hook falls back to Python:

```json
{"matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit|Agent|Task|Workflow|Monitor|mcp__terminal__run_in_terminal",
 "hooks": [{"type": "command", "command": "b=/root/.claude/hooks/bin/f8-redline; if [ -x \"$b\" ]; then \"$b\"; rc=$?; [ $rc -ne 126 ] && [ $rc -ne 127 ] && exit $rc; fi; exec python3 -I /root/.claude/hooks/f8-redline.py", "timeout": 5}]}
```

**Requires the `f8-offload` fix in this same PR** (`core-src/f8-proot-fast/shard/f8-offload`). `CLAUDE_CODE_SHELL_PREFIX=f8-offload` wraps hook commands and CLI-started stdio MCP servers too (serena showed `CONNECTION_CLOSED`, plausibly the same cause), and before the fix it gave every hook `/dev/null` as stdin. The hook then saw no input and allowed everything; `rtk hook` and the hybrid2 prompt hint have also been silently inert since 2026-11-30. With the fix, a command that has `CLAUDE_PROJECT_DIR` set runs in place and keeps its stdin. Claude Code sets that variable for hooks and never for Bash-tool commands.

A settings change reached the already-open session without a restart. The earlier "not blocked" probes were the empty stdin, not missing hook loading.

Live check (2026-12-01, after the fix):
- `killall f8_redline_probe_nonexistent_xyz` → blocked: `PreToolUse:Bash hook error: F8 redline: no broad kill …`.
- `echo redline_allow_ok` → ran.

Live check of the Rust build (2026-12-01, evening):
- With the settings above, `killall <nonexistent>` was blocked, and a logging wrapper around the binary showed the Rust binary ran.
- With the binary's execute bits removed, the same probe was still blocked, this time by the Python fallback.

Live check of the Workflow/Monitor/terminal rules (2026-12-02):
- With the matcher above, `Monitor` and `mcp__terminal__run_in_terminal` were each given `killall <nonexistent>`: both were blocked (`PreToolUse:Monitor hook error: F8 redline: no broad kill …`, and the same for the terminal tool). The settings change reached the open session without a restart.
- At that moment the installed binary was still the previous build, so the decision came from the Python through the drift guard.
- `Workflow` under low memory was not live-tested (it needs real memory pressure); `test.sh` covers it with a fake meminfo.
- `install.sh` now puts `~/.cargo/bin` first on PATH: on this box Termux's Android `rustc` precedes rustup's, and the build failed to link (`cannot find -llog`).

## Other agents: Codex, Hermes, AGY (`--client`)

The same rules guard the other agents on this box. Each agent's PreToolUse hook runs `f8-redline-client <client>`, which is installed as `/root/.claude/hooks/bin/f8-redline-client` and maps to the binary's `--client codex|hermes|agy` mode. The wrapper fails closed on its own (2026-12-10, review item B3), because Codex and AGY let a call through when a hook fails: it reads the input once, passes on the binary's verdict when it exits 0 or 2, hands the same input to the Python reference on any other result (missing, crashed, killed, or still running after 3 s, killed 1 s later if it ignores TERM; Python gets the same, so the wrapper ends within 8 s, before the clients' 10 s timeout), and denies in the client's format with `[internal-error]` when that fails too. `f8-redline-client.test.sh` covers this, with a red control showing the old wrapper returned a crash code. That mode maps the agent's payload onto Claude-shaped items and answers in the agent's own format. Config examples are in `clients/`.

| Client | Hook config | Deny | (v1 `ask`, removed in v2) | Live check (2026-12-01) |
|---|---|---|---|---|
| Codex 0.171 | `~/.codex/hooks.json`, with two groups: shell and patch, and `mcp__.*`. The user trusts each group in Settings → Hooks or `/hooks`. Trust is per group (`hooks.json:pre_tool_use:<group>:<index>`), so add a group rather than editing one | Claude-shaped JSON | deny (Codex has no ask) | **PASS**: `cksum /usr/local/bin/f8-shard` issued by the model was blocked. Red control: with `-c features.hooks=false` it ran |
| Hermes 0.23.4 | `hooks.pre_tool_call` in `~/.hermes/config.yaml`, `fail_closed: true`, consent recorded in `shell-hooks-allowlist.json` | `{"decision":"block"}` + exit 2 | block (`approvals.mode: off` would turn an approve into allow) | **PASS**: same probe blocked. Red control: after `hermes hooks revoke` it ran |
| AGY 1.5.19 | `~/.gemini/config/hooks.json`, matcher `*` | `{"decision":"deny"}` | deny | **PASS** (2026-12-02): the global file loads; the payload is `toolCall.name=run_command` with the command in `toolCall.args.CommandLine`. `echo` passed; `cksum /usr/local/bin/f8-shard` was blocked with the rtk plugin enabled, so the deny wins over rtk's allow. Red control: with `"enabled": false` the same probe reached execution. Note: on this box agy's `run_command` fails to execute anything (`fork/exec <agy binary>: invalid argument`, cause not found) |

**What the adapters cover:**
- shell tools: Codex `Bash`/`exec_command`, Hermes `terminal`, AGY `run_command`/`shell_exec`
- input sent into running processes: Hermes `process` write/submit, AGY `send_command_input`
- patches: Codex `apply_patch`, also via a shell heredoc; Hermes `patch` with `path` or in V4A mode; header parsing is lenient
- file writes: Hermes `write_file`; any non-read AGY tool with a path-like argument
- MCP write tools: Codex `mcp__…`, Hermes `mcp_…`, AGY `mcp_tool` with nested `Arguments`
- subagents: Codex `spawn_agent`, Hermes `delegate_task`, AGY `invoke_subagent`
- code-running tools: Codex `mcp__node_repl__*`/`mcp__cua_repl__js`, Hermes `execute_code`, AGY `run_extension_code`/`execute_notebook`. The guard cannot follow code, so:
  - code that starts a process (`child_process`, `execSync`, `spawn`, `subprocess`, `os.system`, ...) is refused with "use the shell tool";
  - code that calls a file-writing API is checked against every string literal that is a frozen path (`frozen`), a live path (`live-direct`) or the pass directory (`guard-pass`);
  - reads are allowed.
- computer-use tools are **not** blocked; this is the user's decision of 2026-12-01. On this box Codex `cua_repl` drives the Stable desktop `:1`, and only its process/write rules above apply. Claude Desktop has no computer use on Linux.

**Client-only rules:**
- An interactive shell with no command (`bash`, `su`, `adb shell` without input from a pipe, file or here-doc) is denied. Codex `write_stdin` never fires hooks, and later stdin writes would bypass the check.
- Hermes keeps the shell cwd and variables between commands, and its hook sees neither. A command must not end inside a frozen or live directory after a `cd`/`pushd`, and must not store a protected path in a variable.
- An unknown `--client` value is denied with exit 2, so a typo in a hook config fails loudly.

**Reviews:**
- Opus mid-review: APPROVE_WITH_FIXES. It found heredoc apply_patch, indented headers, Hermes V4A, persistent cwd, interactive stdin, AGY tool names and MCP. It reproduced these end to end with the real Codex binary against a fake model server.
- Fable final review: APPROVE_WITH_FIXES. It found false positives on pipe- or heredoc-fed shells, Hermes variable persistence, one-off `workdir` false positives, `pushd`, unknown clients, AGY `shell_exec`/`mcp_tool`/`move`/`write_blob`, and wrapper exec failure.
- All findings are fixed, and each has a case in `f8-redline.client-cases.tsv` (145 cases since v2, including code tools).
- Independent client-mode differential: 0 diffs over 2,500 inputs. Red control: 37/150 diffs against a pre-adapter build.

## Tests

`./f8-redline.test.sh` feeds all cases (3072 with the built-in checks) in `f8-redline.cases.tsv` (`expected<TAB>tool<TAB>command-or-path`, with `\n` for newlines; for a non-shell tool a third column starting with `{` is the whole `tool_input` JSON; `expected` is `allow` or `deny`, never `ask`) to the hook. It also checks both memory gates with a fake meminfo (`F8_MEMINFO`), fail-open on garbage input, the session `cwd` field and path resolution, rule ids for rule 16, the glob cleanups of rule 12 and quotes nested in a quoted `$(…)` (Known limits, Shell text (d)), the decision log, user passes (one-time passes per rule and cwd, atomic use, `until` and file checks; the unconsumable-pass check needs a non-root user and prints `SKIP` as root), and pins full reason texts byte for byte (JSON escaping included), and runs rule 17's commands at low and at high memory, at its boundaries, with fresh, stale and broken `.info` files, on all four clients. It runs with `F8_REDLINE_LOG=` and a scratch `F8_REDLINE_ALLOW_DIR`, so it never touches the real log or passes. It exits 1 on any mismatch.

`python3 test_f8_allow.py` tests `f8-allow` (file format and mode, the sha-to-rule lookup in the decision log, limits, never-overridable ids, `--list` sanitising, the temp file, the Chinese output), the guard's `internal-error` pass handling and the deny when a one-time pass cannot be used up, and checks that its id list and labels match the guard's `ZH` table.

CI (`.github/workflows/governance-check.yml`) runs `test_f8_allow.py` and both runners against the Python reference.

`./f8-redline.client-test.sh` feeds `f8-redline.client-cases.tsv` (`expected<TAB>client<TAB>raw stdin`) in `--client` mode; `HOOK=` swaps the implementation.

`f8-redline-monotone.py` (stdlib only, not wired into CI) loads the reference at 5850efe (`git show`; main before the nested-quotes work) and the one in this tree and judges every Bash case and random mutations of them (here-docs, backslash-newlines, `$'…'`, printf, quotes nested in a quoted `$(…)`) with both; it fails when 5850efe denies and this tree allows (each such input is printed), or an input takes over 20 s. `MONO_HEAD=<file>` swaps the tree's reference (a red control). Queue it: `f8-heavy python3 -I f8-redline-monotone.py [N] [SEED]`.

`f8-redline-rs/diff.py` compares the two implementations on random inputs: stdout, exit code, the decision log, `heavy.jsonl` and the passes left over. `f8-redline-rs/brace_diff.py` (2026-12-22) compares the brace reading itself, function by function (`f8-redline --brace-view`): what `brace_view` writes and the budget it leaves, on command lines made from every construct it reads in every place it reads them, on texts at the edge of the budgets, and on runs of texts that share one budget as the texts of one command do. It was added after a review found `]]` misspelt in the Rust port, which 15000 `diff.py` inputs had not reached (red controls: that build gives 276 differences on seed 1; a build whose budget restarts at each text, 781 on seed 5; the fixed one 0). `f8-redline.test.sh` checks that a `big-var` pass leaves the other readings running. Each run has its own log directory and a scratch `F8_HEAVY_LOCK`, so a real job admitted between the two runs cannot change an answer.

Queue a run as `f8-heavy f8-redline-rs/test.sh` (for the Python: `HOOK="python3 -I -S $PWD/f8-redline.py"` in front). `f8-heavy ./f8-redline.test.sh` waits for 4500 MB, because `f8-heavy` reads the script it is given and finds the word `playwright` in it; set `F8_HEAVY_NEED_MB=1500` to call it directly.

A red control is part of acceptance: flip one expectation and confirm the runner fails.

## Review record (2026-12-01)

Fable 5.2 reviewed this independently in four rounds:
- **Round 1:** bash/grep version → APPROVE_WITH_FIXES (M1–M4).
- **Round 2:** bash per-segment rewrite → APPROVE_WITH_FIXES (R1–R7 regressions). Regex-on-bash was abandoned after this round.
- **Round 3:** Python/shlex rewrite → APPROVE_WITH_FIXES (C1–C5).
- **Round 4:** → **APPROVE**. The one remaining minor finding (adb as a plain argument was falsely denied) was fixed afterwards, and its cases were added.

Rust port (2026-12-01, evening). The port was written by Opus, mid-reviewed by Opus and final-reviewed by Fable 5.2:
- **Opus mid-review:** APPROVE_WITH_FIXES. 0 diffs over about 12k inputs. It found an empty-string-token bypass in the **Python original**: `printf "" > <frozen>` and a bare `> <frozen>` were allowed. Both implementations were fixed.
- **Fable final review:** APPROVE_WITH_FIXES. 0 port diffs except an allocation abort on exponential expansion, fixed with a 64 KiB cap on both sides. It found these gaps in the original rules, all now fixed with cases:
  - glued operators (`(echo a)>F`, `echo $(date)>F`, `;>`, `\n>`)
  - `>& F`
  - a session `cwd` inside frozen or live directories
  - `sort --output F`
  - two O(n²) paths in the Rust port
  - the deploy-safety items above
- **Independent checks:** two independently written differential fuzzers, each with a red control, reported 0 diffs over more than 25k inputs.

Every reviewer repro is in the cases file.

## Known limits (accepted)

**Not seen:**
- Indirect writes: `make install`, `git reset --hard`, `python -c`.
- `pgrep … | while read p; do kill $p; done`, device-side for-loop kill, and `function f { … }` bodies.
- `adb shell am force-stop com.termux` and `reboot`: outside the redlines.
- Shell text (2026-12-16; escape tables measured with bash 5.2.21, review of #232). Invariant: the Bash evaluation of 88c01f5 runs unchanged (each backslash-newline joined as a space, its per-line here-doc cut and the nested reading of a body whose line names a shell, its comment cut, its rules and messages); new checks only add denies. The brace reading (2026-12-21) is one of them: a text with `{` and `}` is queued as the nest view is and judged again as `brace_view` writes it (checked against bash 5.2.21 on thousands of random words and command lines; the differences left are a letter range that makes a backtick before more text, which bash fails on, and an expansion to nothing in command position, a syntax error to bash; a `case` pattern is expanded, which bash does not do: over-deny). One of them runs inside that evaluation, on copies of its state (2026-12-20, review of #275): a simple command with a `time` that has options is read twice, first with the options skipped (the keyword's `-p` and `--`, time(1)'s `-o F`, `-f FMT` and other `-x`), so that the word after them is the command word as in bash, then as 88c01f5 reads it, with the option as the command word. The first of the two leaves only its denies, the heavy commands it found and the texts it queued for the checks below: it works on a copy of the directory state (cwd, frozen, live), and the shell variables, the exported `HOME`/`GIT_CONFIG*` mark and the names noted for (e) are put back when it ends, so what it assigns, exports, evals or cds to reaches no later command (`command time -p A=--dry-run; git push origin main $A` and, in a frozen directory, `command time -p cd /root; rm -f x` stay denied, as at 88c01f5; so does the plain `time -p A=--dry-run; …`, where bash does assign: over-deny). Any word named `time` counts there (`command time`, `env time`, `/usr/bin/time`). `time -p git push origin main` was allowed (command word `-p`), and bash pushes; `time -p -p cmd`, which bash does not run, is denied like `cmd`. They run only after that evaluation has let the command through (`extra_checks`), on what it queued, each judging more text nested within the same depth limit, from the shell variables as they were when it was queued (none for the command itself; for a here-doc body, after the text before it, as 88c01f5 reads bodies), so a variable the first reading set and bash does not (`export\` + newline + `HOME=/tmp/x` is `exportHOME=/tmp/x` to bash) does not reach it; `f8-redline-monotone.py` checks that no input denied by main before this work (5850efe) is allowed, with no exception. The checks: (a) every text the evaluation reads, read again as bash reads it when that can differ: `$'…'` outside quotes rewritten as the plain string bash makes of it, `$"…"` read as `"…"`, a backslash-newline removed outside single quotes and comments (`r\` + newline + `m` is `rm`; `\\` + newline joins nothing), and comments dropped (a `#` that starts a word outside quotes; not after an escaped character: `\ #` and `a\;#` are words; a comment ends at the newline even after a backslash); that text is then cut into here-docs by the same per-line scan and its command part read once more without the bodies; an unterminated `$'` is left as it is. Its escapes: `\a \b \e \E \f \n \r \t \v \\ \' \" \?`, octal `\NNN` (one to three digits, the value masked to a byte), `\xHH`, `\uHHHH`, `\UHHHHHHHH` (above `0x7FFFFFFF` nothing, so `$'r\U80000000m'` is `rm`), `\cX` (the low five bits of X's first UTF-8 byte, `\c?` DEL, `\c\\` one control character); a NUL ends the string. (b) A here-string to `bash`/`sh`/`zsh`/`dash`/`ash` that reads its stdin (no `-c` text, and no script operand or `/dev/stdin`, `/dev/fd/0`, `/proc/self/fd/0`; `-s` and `+x`/`+o …` options count as options), and what an `echo`/`printf` piped straight into one writes (after any leading `NAME=value` and redirections), are judged like `bash -c` text. (c) A here-doc whose operator line ends in a pipe (`cat <<Q |`) feeds its body to the pipeline that goes on after the terminator: when a command word on the next line with a word (after `NAME=value` and keywords) is a shell, `su` or `eval`, or a wrapper (`env`, `timeout`, `time -p`, `xargs`, `nice`, a launcher, …) with one among its words, the body is judged like a body whose own line names one (`grep -c bash` and `: bash` there are no shell); a command word made when the line runs (`$(echo bash)`, `` `echo bash` ``, `$X`, also after a wrapper) or an assignment of another form (`a+=1 bash`, `a[0]=1 bash`) makes any shell word on that line count, as on an operator line. `echo` drops its `-n`/`-e`/`-E` words; its text is judged both as bash's echo writes it and decoded (dash's and zsh's echo decode escapes by default, with the `%b` table); with `-e` bash's echo decodes `\a \b \e \E \f \n \r \t \v \\`, `\0NNN` (up to three digits after the 0), `\xHH`, `\uHHHH`, `\UHHHHHHHH`, and `\c` ends all output (`\NNN` without the 0, `\'`, `\"`, `\?` stay). `printf` is run as bash runs it: `--` ends its options, `-v` (or another option) writes nothing; the format decodes `\" \' \? \\ \a \b \e \E \f \n \r \t \v`, `\NNN` (one to three digits, a leading 0 counts), `\xHH`, `\uHHHH`, `\UHHHHHHHH` and keeps `\c`; each conversion takes the next argument (`%s`, `%q` and `%Q` the argument as written, `%c` its first character, `%b` decoded like `echo -e` plus `\NNN`, where `\c` ends all output; `%d %i %u %o %x %X` the argument read as bash reads it, decimal, `0x` hex, leading-0 octal or `'c` for a character's code, a bad number 0, signed ones clamped to 64 bits and unsigned ones wrapped, printed with C's flags; `%e %f %g %a` and the like as `0`; `%n` nothing; `%(fmt)T` its fmt with `%n` a newline, `%t` a tab (also after strftime's `-_0^#` flags, a width and `E`/`O`) and the other strftime `%X` fields dropped), the `-+ #0'` flags, width and precision (also `*`, read like an integer argument: `0x2` is 2) apply, `%%` is `%`, an invalid conversion ends the output, missing arguments are empty, and the format is reused while arguments remain (read once, so reuse costs the conversions, not the format's length). A NUL written by echo or printf is dropped; in printf it first takes its place in the width (`%1c` of an empty argument, `%1b` of `\0`). printf output past 64 KiB (every character counts, `%%` too) is denied as too large to judge (`big-var`), and so is a here-string or echo/printf output over 64 KiB fed to a shell. (d) Quotes nested in a `$(…)` inside double quotes (2026-12-20). 88c01f5's lexer does not know that `"$(…)"` starts a new quoting context: it ends the outer string at the first `"` of the body, so in `x="$(echo "a b"; git push origin main)"` the rest of the body sat in a quoted word nobody judged (allowed), and a body was also cut at a `)` inside quotes or a comment and at a `case` pattern (`echo "$(echo ')'; git push origin main)"`). Every text the evaluation reads that holds such a substitution is read again with the substitution taken out of its string: `"a $(b "c d") e"` becomes `"a "$(b "c d")" e"` and `x="$(b "c")"` becomes `x=$(b "c")`, at every depth, also inside `${…}` and `$((…))` (a `"` inside a `${…}` inside double quotes is dropped), so the lexer reads the body flat, as it reads an unquoted `$(…)`, and each command of the body gets the rule id it gets when written directly. Only a substitution that holds a quote, backslash, parenthesis, backtick, comment or here-doc is moved; a backtick substitution inside double quotes that holds a `"` is moved the same way (its body is not read further). The end of a body is found as bash finds it: quotes, `$'…'`, backticks, `${…}`, `$((…))`, `( )`, comments, here-doc bodies (`<<` and `<<-`, to the line that equals the delimiter with its quotes removed) and `case` patterns (`case` as a command word, also after `time`, `time -p`, `time --` and `time -p --`, which bash reads as the keyword's options; `in`, `;;`, `;&`, `esac`) do not end it. Single-quoted text and here-doc bodies are still no commands (`git commit -m "$(cat <<'EOF'` + a message that names `git push` + `EOF` + `)"` passes). The here-docs of that text are cut by a scan that keeps a quote open from one line to the next and takes a comment as holding no quote: the per-line scan of 88c01f5 loses a here-doc that follows the end of a multi-line string on its line once the quotes are flat (`git commit -m "a` + newline + `b" && gh pr create --body "$(cat <<'EOF'` …), and would judge the body as commands. **No exception** (2026-12-21): a deny of 88c01f5's reading is never taken back. Three reviews of #275 each found a way past a rule that took `ship` denies of text with nested quotes back (the last: `echo a\ #; eval "$(echo "x; git push origin main")"`, where `\ #` was read as a comment), and the rule saved one false deny in 14 days of commands. That false deny stays: `echo "$(gh api graphql -f query='{viewer{login}}' --jq 'join(", ")')"` is cut at `join(",` and denied as `ship`. Workaround: run the query on its own, or assign it unquoted and print the variable (`x=$(gh api graphql … --jq 'join(", ")'); echo "$x"`); both pass. (e) The variables of a subshell (2026-12-20, review of #275). 88c01f5 keeps a value assigned inside `$(…)`, backticks, `( … )`, `<(…)`, `>(…)` or the script of a child shell (`bash -c`, a here-doc to a shell, `env -S`) for the text after it; bash drops it with the subshell. `A=push; echo "$(A=--dry-run)"; git push origin main $A` was read as a dry run and allowed, and bash pushes. Every reading now notes the names such a text gave a new value (the parentheses and backticks as the lexer pairs them; `eval` text runs in the same shell and is none). When a later word of that reading refers to a noted name (or a rule reads `DISPLAY` or `ANDROID_ADB_SERVER_PORT` while it is noted), the whole command is judged a second time from the start with every subshell working on a copy of the variables that ends with it, and so is every text that judgement queues. The first judgement stands, so this only adds denies; a command that reads no such variable is judged once, as before. It counts in the work budget below (a command close to it that reads such a variable is denied `big-var`). Not seen: a `case` pattern's `)` inside a subshell (it ends the subshell for this reading: `A=push; ( case x in a) A=--dry-run ;; esac ); git push origin main $A` is read as a dry run), a stage of a pipeline (`echo x | A=--dry-run`) and a `&` job (bash runs both in subshells), `unset` and `read` (never tracked), `cd` inside `( … )` (the cwd is kept after it), and an unexported variable, which a child shell's text still sees (`A=--dry-run; bash -c 'git push origin main $A'` is read as a dry run; 88c01f5 reads it so too). These checks have one work budget, 400000, counted only while they run (the first reading is not counted, so its own denies come first): each character of every text they read (nested text included) and of every word that text expands to; the expanded words they queue (here-strings, a shell's arguments; counted when queued, so the queue holds no more); and for each copy of the shell variables taken when something is queued, and each restore of one before a queued text is judged, 1 + the number of variables + the characters of the names in procvars/tmpvars/allowvars, or 1 when the variables are unchanged since the last copy or already in place (names and values are shared, so that is what a copy costs). A text read again at the same depth from the same copy of the variables is read once (as a view and not alike when it has nothing for ansi_c to decode). Past the budget they stop and deny `big-var` ("too large for the checks after the first reading to judge"). Measured on the Rust hook (2026-12-16): about 2 µs per character of two-character commands (`x;x;…`), about 12 ns per character of expanded words. 400000 is the largest round value that lets the controller's `script38-root` row (a 44 KB `bash <<'EOF'` script with one comment and 1150 `cp "$ROOT/…" "$OUT/…"` lines, 352738) through and keeps the round-6 row of three 57 KiB here-strings (401415) denied. A `bash <<'EOF'` script with comments reaches it at about 50 KB when every line expands an 80-character path variable twice (about 8 per character), at about 95 KB with shorter lines (`script60`, 61 KB: 258230); 1000 variables of 32 KiB with 3000 here-strings to a shell cost 13002, but 700 lines that each set a variable and then feed a here-string to a shell (each queue a new copy) are denied. Over-deny accepted: text that makes the checks read more than that. Not seen (88c01f5 allows them too): a variable set after the text in a loop or before a function runs it (`for i in 1 2; do bash <<< 'rm -rf "$X"'; X=~; done`, `f() { bash -c $'rm -rf "$X"'; }; X=~; f`: each text is judged with the variables of the moment it is read once); a prefix assignment to the shell that reads the text (`X=~ bash <<< 'rm -rf "$X"'`, `X=~ bash -c …`: those variables reach only that command, and 88c01f5 does not keep them either); a pipe continuation line that is only a variable holding a shell (`X=bash`, then `cat <<Q |` … `Q` / `$X`); a shell named by a substitution after the pipe (`echo '…' | "$(command -v bash)"`); a single-quoted value expanded unquoted into a here-string (`X='rm -rf ~'; bash <<< $X`: bash does not split a here-string word, the check reads its first word only). Not seen: shell text through more than one command (`echo … | cat | sh`) or from a subshell or group (`(echo …) | sh`, `{ echo …; } | sh`, `echo … | (sh)`), from a file (`sh < f`, `cat f | sh`, `bash <(…)`), `/bin/echo`, `builtin echo`, `command echo`, other shells reading stdin (`ksh`, `busybox sh`, `su`), a shell after `time` or `!` (`… | time sh`, `… | ! sh`), a shell started by the one reading the pipe (`| bash -c bash`, `| sh -c sh`, `| bash -c 'exec bash'`), and `| source /dev/stdin`, `| . /dev/stdin`, `| eval "$(cat)"`. `%q` is judged with the argument as written, so it may deny what bash would quote (accepted over-deny); a floating conversion's digits and a `%(fmt)T` field's date text are not produced. Kept from 88c01f5's reading (a quote- and comment-aware here-doc scanner tried in this PR's earlier rounds was removed: replacing that reading let commands through that 88c01f5 denied): a quote that runs over a newline before a `<<` (`echo 'x` + newline + `<<E'` + lines + `E`; `echo \ #'` + newline + `cat <<Q` + `'` + lines + `Q`): the per-line scan cuts a here-doc that bash never opens, and those lines are not judged; `# <<E` inside a comment is cut as a here-doc there too (check (a) drops the comment and judges those lines, unless an open quote hides it); a backslash-newline joined as a space can make the line of a here-doc that feeds nothing name a shell (`: bash \` + newline + `cat <<EOF |`): its body is judged as commands (over-deny); `<<` inside `(( … ))` arithmetic (only `$((` is known), quote removal in a here-doc delimiter (`<<"E"OF` ends at a line `E`), a quote inside `${x:-'}` in double quotes, and `\xHH` of 0x80 and above, read as a character rather than a raw byte. Check (d): a word glued to a moved substitution is read as a word of its own, and what follows it as its arguments (`touch "$(mktemp -d "a b")/x"` reads `/x` alone; `gh api "repos/a/b/pulls/1/merge$(echo "c d")" -X PUT` is judged whole by the first reading only), so (d) may deny what the whole word would not (over-deny); a `$(…)` in the body of an unquoted here-doc is not judged unless the body is (as before); `case`, `in` and `esac` are told from arguments by their place only (after `;`, `&`, `|`, `(`, a newline or `then`/`do`/`else`/`{`/`!`/`time`); `<<-` end lines are compared after their leading tabs only; and the reader is not used to find anything but the ends of substitutions: the first reading and checks (a) to (c) read their texts as before. Rule 17 (`heavy-direct`) is judged on 88c01f5's reading only, not on the text these checks add.
- Rule 14 (Write/Edit of the guard): the hook entry broken by an edit that neither names `f8-redline` in its `old_string` nor writes `disableAllHooks` (renaming the `PreToolUse` key, changing the matcher), settings files other than `.claude/settings{,.local}.json` (managed settings, `--settings`), symlinks to the guard files (paths are lexical), and writes by Bash commands other than the delete forms (`sed -i`, `>` redirections, `python3 -c`). JSON `\uXXXX` escapes in the new text are decoded first. An Edit that only sets the value next to an existing `disableAllHooks` key (old `false`, new `true`) is not seen; an Edit that turns it from `true` to `false` is denied too (accepted over-deny).
- Rule 16: the pass directory assembled component by component in interpreter code (`os.path.join(home, ".local", "state", "f8-redline", "allow")`, `Path.home() / ".local" / "state" / …`) and anything in a script file; awk that runs f8-allow through a variable or a concatenated string (`cmd = "f8-allow"; system(cmd)`, `system("f8-" "allow")`); script text piped through more than one command (`echo '…' | cat | python3`). A write to the decision log that is not a listed write form (`python3 -c '…open(".../decisions.jsonl","w")…'`, a script given the path); f8-allow run from a script file, an alias or a function, or through a variable filled indirectly (`read`, a loop variable, a substitution whose text names it only after the first `)`). Also out of reach: `bash <(…)`; a script assembled with `printf` inside `$(…)`; the f8-allow file piped or redirected into an interpreter (`cat f8-allow | python3 -`, `python3 - < f8-allow`); `python3 -m runpy <path>`; `uv run <path>`; a relative path opened from interpreter code after `cd` (`cd ~/.local/state/f8-redline && python3 <<< 'open("allow/x.json","w")'`); appending a forged line to the decision log from interpreter code. A here-doc or here-string body is judged as text, so one that only mentions `f8-allow` (an agent editing the redline's own sources or tests through `python3 - <<'EOF'`) is denied like the same text after `python3 -c`; such edits go through Write/Edit. A `mktemp` variable set in an earlier command, or by backticks (``d=`mktemp -d` `` is read as `d=`), is unknown, so `$d/state/f8-redline/allow` is still denied; a mktemp variable changed by `read` or a `for` loop is not tracked. A symlink to `~/.local` (`ln -s /root/.local /tmp/q; touch /tmp/q/state/f8-redline/allow/x`) is not followed (paths are lexical). A relative `state/f8-redline/allow` counts whatever the cwd (`cd /tmp/x && mkdir -p state/f8-redline/allow` is denied). `cp -rt DIR src` (the target flag inside a cluster), `tar -xC DIR`, and `unzip` without `-d` are not read as a placement into the pass directory. A filtered `find ~/.local/state -name '*.jsonl' -delete` is a targeted delete and is not judged. An option cluster of sed, perl or ruby with an `i` after letters or digits (`-i`, `-pi`, `-0pi`, `-00pi`) is an in-place edit, and so is perl `-Mstrict` (letters before an `i`): it writes the decision log it names.
- `/tmp/../<frozen>` (the `/tmp/` exemption is a prefix check), writes after `cd` splits a live path, and output options of read-only tools (`uniq in F`, `awk '{print > "F"}'`, `sed -n 'w F'`, `logcat -f F`).
- Clients: an AGY context line that contains a patch header is read as a header (false deny, rare). `sudo -i`, `su - user`, `python3` and `proot-distro login` are not caught as interactive. Hermes `computer_use` is not matched (by decision). A live deploy is a write to a live path, so on every client it needs a user pass (`f8-allow --rule live-direct`) or the repo's deploy script.
- Python only: a token with many `$A` that each expand to just under 64 KiB is built in full before the cap check. Python then denies with `internal-error`, and Rust denies with `big-var`.

**Rule 18 (scan-off) does not see** (2026-12-14, each reproduced in a scratch repository with a local bare remote, a fake
token and a scratch `HOME`; the same steps without the change were blocked by `f8-ship` or by the global hook):
- A push made by a program the guard does not read: a script file that runs `git push --no-verify`, a git alias written
  into `.git/config` or `~/.gitconfig` with Write/Edit or pulled in through `include.path` (`git p origin x`),
  `core.fsmonitor` pointing at a script (`git status` runs it). A text matcher cannot close the script file, so the
  equivalent config-file forms were left open as well.
- `core.hooksPath` changed by writing the config file itself (Write/Edit or `sed -i` on `.git/config`, `~/.gitconfig`),
  or `HOME`/`GIT_CONFIG*` exported in an earlier tool call (the guard judges one command line at a time). For Claude
  this alone leaks nothing: `f8-ship` runs its own scan, and the forms of 18a and 18b that swap its scanner are
  denied; a script file that sets `F8_SHIP_SCAN` (first point) still can. For Codex, Hermes and AGY, which may push
  directly, it does.
- Until 2026-12-14 (review of #214, fixed the same day) these also passed: `F8_SHIP_SCAN+=`, `printf -v`/`read`/
  `mapfile`/`declare -n` on it, `git config --remove-section core`/`--rename-section core x`, `git push --no-verif`,
  `git push --repo -n|-h` (the option value read as dry-run or help), `HOME=… git push`, exported `GIT_CONFIG_COUNT`/
  `KEY_n`/`VALUE_n`; and `git config --file x core.hooksPath` (a read) was denied. The review of #215 found that
  #215 itself let `git config core.hooksPath --comment x` through (option words after the key were skipped as
  options; the base let `core.hooksPath -x` through the same way), and that `env -u HOME`/`unset HOME`/`env -i`,
  `set -a; for F8_SHIP_SCAN in …` passed while `declare -p F8_SHIP_SCAN` was denied; all fixed the same day,
  with `F8_SHIP_SCAN[…]=` and `${F8_SHIP_SCAN:=…}`. The review of #216 found that #216 let `git config -t path
  core.hooksPath /tmp` and abbreviated long options (`--fil x`, `--ty path`) through (the key was matched only in the
  key position) and treated `export -p F8_SHIP_SCAN` as a read; both fixed the same day. The review of #217 found
  that #217 denied reads with an abbreviated valued option (`--fil x`, `--ty path`, `--defa x --get`, `--blo x`),
  that `export F8_SHIP_SCAN -n` / `declare -x F8_SHIP_SCAN -p` (an option word after an operand or `--`) passed as
  quiet, and that `--comm --get core.hooksPath x` read `--get` as a flag (git 2.45+); fixed 2026-12-15.
- Still open after the #216 review (each confirmed with bash 5 / git 2.43; Codex, Hermes and AGY only unless noted):
  HOME dropped by option clusters or abbreviations (`env -vi`, `env -iv`, `env -vu HOME`, `env --ignore-env`), by
  `declare +x HOME`, or set by `declare HOME=…`, `read HOME`, `printf -v HOME`, `for HOME in …`; a nameref loop
  `set -a; declare -n r; for r in F8_SHIP_SCAN; do r=…; done` (Claude too); `git config --global include.path <file>`
  or `git -c include.path=…` naming a file that sets `core.hooksPath`; `GIT_EDITOR='sed -i …' git config -e`.
  False deny: `${F8_SHIP_SCAN=` / `${F8_SHIP_SCAN:=` is matched in the whole command text, single quotes included
  (`git commit -m '…${F8_SHIP_SCAN:=x}'`).
- The backstop for all of the above is server-side: GitHub secret scanning push protection is enabled on
  `waydefu/GPU`, `waydefu/clinic` and `waydefu/agent-skills` (checked 2026-12-14 with `gh api repos/<o>/<r>`
  `security_and_analysis`), so a provider token GitHub recognises is refused at push time whatever the client
  did to its hooks. The guard and `f8-prepush-scan` add the formats GitHub does not check and an earlier stop;
  each review round of a text matcher finds more shell spellings, so these are recorded rather than chased
  (2026-12-14).
- `.f8-prepush-allow` committed on the pushed branch with `SECRET *` lets the token through both layers. This is the
  scanner's design (the exemption is published with the push and reviewable), not a hole in this rule.
- `PATH=<dir>:$PATH f8-ship …` with a fake `git` or `python3` in `<dir>` (a fake `f8-prepush-scan` there is not used:
  `f8-ship` takes the one beside itself). Not reproduced.
- Uploads that are not a push: `gh gist create`, `gh release upload` (rule 7's known gaps), and for Codex, Hermes and
  AGY every `gh api` write (rule 7 is Claude only).
- Not a bypass, so not denied: a repository's own `.git/hooks/pre-push` (the global hook scans first, then runs it),
  `url.*.insteadOf`, `remote.*.pushurl` and `core.sshCommand` (the destination changes, the scan still runs).

**Rule 17 (heavy-direct) does not see:**
- Runners: `node …/vitest.mjs`, `bunx`, `pnpx`, `yarnpkg`, `yarn exec`, `yarn dlx`, `npm exec`, `yarn workspace X …`, `pnpm recursive …`, `pnpm vitest|tsc|eslint` without `exec`, `npm t`, `npm run-script`, `cargo nextest`, the cargo aliases `b`/`t`/`c`, `npx -c '…'`, and `rtk lint|test|err|run|summary …` (`rtk npm test`, `rtk tsc`, `rtk vitest` are seen).
- What a name hides: `make`, a script file, a package script with another name (`npm run e2e`, `npm run vitest`), an alias, `trap`, `function f { … }`, `watch`, `flock`, `xvfb-run`, `find -exec`.
- An option with a separate value that is not in its list, placed before the subcommand.
- More than five files behind one word the guard cannot expand (`vitest run $(git diff --name-only)`, `"$@"`, `xargs`): it counts as one file.
- Quoted backticks (they look the same as Markdown in a message, ``--body "`npm test` passes"``) and a quoted `"$(npm test)"` in a command that also names `f8-heavy`.
- Memory taken by heavy commands that did not go through `f8-heavy`: they are not in the ramp term until their allocation shows in `MemAvailable`.
- `corepack npm publish` is not read as `npm publish` by rule 11.

It also matches, below the threshold, a light package script named `test` or `build`, `eslint` on one file, `cargo test <one test>`, and a heavy command in a function body where the function is defined. Rarely it matches text that does not run a heavy command: a here-doc saved to a file when another command on its line is a shell outside `f8-heavy` (`cat <<'E' > x.sh; bash x.sh`; a run on the line after the here-doc, queued or not, is a script file and passes), an array (`A=(npm test)`), and a line of a message in `"$(cat <<'E' … E\n)"`, because the scanner loses the here-doc's end: after an odd number of double quotes in the body, or, without any quotes, before an unbalanced `)` (a line `npm test` above a line `1) …`). The way out is the same: the message's `f8-heavy` form, or for a message a file (`git commit -F`).

A one-time pass (`f8-allow <sha>`) that the user gave for another rule is bound to the original command: rewriting it to the `f8-heavy` form changes its sha, so it needs a new pass (a `--rule` pass still applies).

**Default-deny false positives:**
- `xrandr` queries.
- `tar czf /tmp/… <frozen>`, `zstd -dc <frozen>`, `python3 tool.py <frozen>`.
- Commands after `cd <frozen>` inside a subshell.

**Not verified:**
- The Chinese lines under headless or subagent runs: the agent is told to relay them; whether every client shows them verbatim is not checked.
- The output contract against the current official docs.

## Rules 8 and 9 (folded in 2026-12-09)

Rules 8 and 9 were the separate Python hooks `no-pgrep-wait.py` and `no-regex-bomb.py` (each about 45 ms a Bash call, measured 2026-12-09; the Rust hook takes about 4 ms for all rules). Folding them in also covers Codex, Hermes and AGY through `--client`. A random comparison over 200,000 commands built from their trigger words gave the same answer as the old hooks except one: the old `\b` treated `é` as a word character, so `épgrep -f` slipped through; the ASCII boundary now denies it.

Known limits (unchanged):
- Both judge text only. Prose or a here-doc that names all the trigger parts (a commit message about these rules) is also denied; write such text with the Edit or Write tool, or pass it through a file.
- Other polling styles (`ps | grep`) are not detected; the wait rule in `dispatch-limits` covers them. `rg`, `perl` and Python regexes are not checked: they do not build the same automaton.

After deploying a build with rules 8 and 9, remove the two old entries from `hooks.PreToolUse` in `~/.claude/settings.json` and delete `/root/.claude/hooks/no-pgrep-wait.py` and `no-regex-bomb.py`.

## f8-review-record.py (SubagentStop, #99 phase 2)

Records an `f8-reviewer` verdict in the review ledger (`~/.local/state/f8-ship/ledger.jsonl`, or `F8_SHIP_LEDGER`). Since 2026-12-15 a PR that needs review is reviewed before it is merged: `f8-ship review-request` (or a merge attempt) writes a `requested` entry for the PR's head and prints the dispatch prompt; the reviewer ends its report with `F8-REVIEW: APPROVE <sha>` or `F8-REVIEW: BLOCK <sha>`; this hook appends `pre_approve` or `pre_block` for that sha, which lets `f8-ship merge` merge that head or keeps it out (neither holds back anything else). A head merged by the old flow is `pending`: its verdict is appended as `approve` or `block`, which releases or keeps holding `f8-ship merge` and deployment in that repository. A sha that was ever `pending` gets `approve`/`block` only, even if a `requested` entry came later.

- Counts only `agent_type` `f8-reviewer` (or `agentType` in the `.meta.json` next to the transcript), only for a pending or requested sha that the reviewer's own task prompt names, and only a verdict on a line of its own (markdown emphasis allowed).
- The report is the last `SubagentHandback` message in `agent_transcript_path` (on recent Claude Code `last_assistant_message` then holds only closing text), else the last assistant text, else `last_assistant_message`. The last line per sha wins.
- A reviewer dispatched for a pending or requested sha that stops without a verdict line is sent back once (exit 2, the format on stderr); with `stop_hook_active` it is let go and the entry stays as it was.
- Any error (bad input, unreadable transcript, malformed ledger) is reported on stderr and exits 0: the ledger stays as it was, so the merge gate stays closed rather than open.
- Not verified yet: whether SubagentStop fires for background subagents (the docs do not say); #99 acceptance 3 is a live run after deployment.

Tests: `python3 test_f8_review_record.py` (10, with red controls; removing any check turns one red). Install (deployment, needs authorization): copy to `/root/.claude/hooks/` and add to `~/.claude/settings.json`:

```json
"SubagentStop": [{"matcher": "f8-reviewer",
  "hooks": [{"type": "command", "command": "python3 -I /root/.claude/hooks/f8-review-record.py", "timeout": 10}]}]
```

## f8-handoff-check.py (SubagentStop, 2026-12-22)

Compares the `F8-HANDOFF` section that ends an implementer's report (`core-src/claude-agents/f8-implementer.md`) with git and with the implementer's own transcript. It catches "said it ran, did not run it"; whether the code is right is for CI and the review.

| Item | Compared | Gap |
|---|---|---|
| a | the report ends with the section, or its first line with text is `F8-BRIEF: UNCLEAR` (then nothing else is compared) | `no-handoff` |
| b | `commit:` is a full sha that exists in the brief's `Worktree:`, and `git status --porcelain` there is empty; `none` is right only in a clean worktree | `commit-missing`, `worktree-dirty` |
| c | every command of the brief's `Check:` (inline code, or a line of a code block, up to the next label line) is on a `check:` or `not-run:` line | `check-unlisted` |
| d | every `check:` command is part of a Bash call after the last `Edit` or `Write` in that worktree that did not fail, and that call's result is no error | `check-not-run`, `check-stale`, `check-failed` |

- Each hand-off is one row of `handoffs.jsonl` next to the `f8-ship` ledger: `ts`, `agent_id`, `commit`, `checks` (`command`, first 120 characters; `ran`, `after_last_edit`, `ok`), `gaps`, `unknown` (the items that could not be judged: git timed out, no transcript, no path, no command in `Check:`; never a gap) and `unclear`.
- **It only records now:** exit 0, no output. With `--enforce` in the wired command a gap sends the implementer back once (exit 2, the gaps on stderr); with `stop_hook_active` it is let go. Turn it on after the first 10 real hand-offs show no wrong gap and every gap code has fired correctly at least once; turn it off by removing the flag.
- Skipped: every other agent type, and a workflow agent (`inWorkflowRun` in the `.meta.json`), which hands in structured output.
- The report and the brief are read as `f8-review-record.py` reads them; the two files are installed alone, so neither imports the other. `LABEL_RE` is a copy of the one in `scripts/f8_route.py`; a test compares them.
- A command left running in the background is `unknown`, and so is a `check:` line in another form. The summary that Claude Code writes after a compaction is not read as a brief.
- Known limits: a file changed through Bash (`sed -i`) is no edit here; one good run after the last edit is enough, also when a later one failed; a command that is only printed (`echo`) counts as run; an exit code hidden in the command (`cmd; echo $?`, `cmd | tail`) reads as no error; prose in backticks inside `Check:` counts as a command, which is why the brief rules allow only commands there.
- Any exception is one line on stderr and exit 0.

The matcher `f8-implementer|f8-route:f8-implementer-high|f8-route:f8-implementer-xhigh` is a regular expression, because it has a `:` (Claude Code hooks reference). Checked with a real dispatch on Claude Code 2.1.337: it fired for `f8-route:f8-implementer-high` and not for `f8-scout`. The script compares the type again.

Tests: `python3 -B test_f8_handoff_check.py`. Installed and wired by `install-wiring.py`.

## f8-lang-guard (Stop hook): replies to the user in Traditional Chinese

The global rule (user decision 2026-12-09): answer the user in Traditional Chinese. Three layers:

1. **Prevent:** `"language": "traditional chinese"` in `~/.claude/settings.json` (official setting), and a `## Compact instructions` section in `~/.claude/CLAUDE.md` so compaction summaries are written in Chinese. For every client, the shared block `language` (`f8-rules`, canonical `/root/.serena/memories/global/shared-rules/language.md`) heads `CLAUDE.md`, Codex `AGENTS.md`, both AGY `GEMINI.md` and Hermes `SOUL.md`.
2. **Verify:** `f8-lang-guard-rs/` is a Claude Code Stop hook. A reply with 15 or more plain English words and no Han character exits 2. Words inside code, `>` quotes and URLs do not count, and neither do paths or identifiers. Claude then rewrites the reply in Chinese. It lets the reply through when `stop_hook_active` is set, so it never blocks twice in a row. It also lets it through on unreadable input and on any bug. It runs in about 5 ms per reply (Python would take about 42 ms).
3. **Measure:** `lang-scan.py` reports the English-reply rate from the transcripts. `--hook BIN` replays every reply through the binary and fails on any decision that differs from the script.

The baseline before the hook covers main-session replies of 15 or more words, 2026-11-01 to 12-09:

| Reply | English |
|---|---|
| Ordinary | 45/775 (5.8%) |
| First after a compaction | 8/34 (23.5%) |

Once a session drifted into English, it stayed there.

Install: `f8-lang-guard-rs/install.sh`. It builds the binary, runs `test_f8_lang_guard.py` on the staged binary, then moves it to `/root/.claude/hooks/bin/f8-lang-guard`. Then add this entry to `hooks.Stop`:

```json
{"hooks": [{"type": "command", "command": "/root/.claude/hooks/bin/f8-lang-guard", "timeout": 5}]}
```

Limits:
- A Stop hook acts after the reply is shown, so the English reply stays visible and the Chinese rewrite follows it. The prevention layer is what stops the reply from being English in the first place.
- Codex, AGY and Hermes get only the rule text for now. No transcript data has been collected for them, so no hook was added.
- Simplified Chinese is not detected. The baseline did not measure it.
- An English reply the user asked for (an English letter, JSON for a script) is blocked once too. The message then says to send it again unchanged; the second stop passes through `stop_hook_active`.
