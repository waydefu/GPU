# DP-GITCFG 結果（2026-12-01，手機本機，PRoot guest 內唯讀）

- 依據：`13-DEVICE-RUNBOOK.md` 第 5a 步（PR #75 `449317b`）；探針 `device-packs/dp-gitcfg-probe.py`（`main` `3ce4fa4`，sha256 見 `inputs.sha256`）。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。job：`~/f8x-dp-gitcfg-20261201-A1/`。

## 判決

**`null`**。依凍結規則，只有「Claude 衍生且會建立物件」的呼叫才算數。這段期間，探針歸為 Claude 衍生的呼叫是 0（`claude_calls: 0`），所以不得推論。

## 觀察（300 s，`gitcfg.jsonl`）

- 自測 `--selftest`：PASS（帶與不帶 `GIT_CONFIG_NOSYSTEM` 的呼叫都看得到）。
- 共 8 筆 git 呼叫：`worktree`、`branch`、`reset` 各 1 筆，`add`、`commit` 各 2 筆，`log` 1 筆。全部都沒有帶 `GIT_CONFIG_NOSYSTEM`，探針也全部判為 `claude_ancestor: false`。
- 這 8 筆都是本會話的 Bash 工具發出的：用 `git worktree add` 建證據 worktree，再提交 DP-00 證據與 DP-CA1A 的 FREEZE。時間戳對得上這兩次提交。
- 系統層：guest 沒有 `/etc/gitconfig`（`git config --system --list` rc 128，鍵名清單為空）。
- `claude` 執行檔的靜態字串：`null`（guest 的 PATH 上找不到 `claude`；桌面版自帶 Claude Code）。
- 觀察期間沒有看到桌面版自己的 git 呼叫（12-01 起經 `~/.local/bin/git` → `proot-fp`），或者它們短到輪詢抓不到。

## 為什麼歸因是 0（方法限制，不是結論）

自 2026-11-30 起，Claude Code 的 Bash 指令經 `CLAUDE_CODE_SHELL_PREFIX=/root/.local/bin/f8-offload` 送到 Termux 端的 `shard-daemon.sh`，再交給新的 tracer 執行。所以這些 git 的祖先鏈到 `proot-fast8 → shard-daemon.sh` 就結束了，看不到 `claude`。`shard-daemon.sh` 也服務 Electron 等其他程式，所以不能把它當成 Claude 的代理來歸因。

**延長觀察不會改變結果**：只要 Bash 經 `f8-offload`，它衍生的 git 永遠不會被歸為 Claude。要回答 ET-11，探針的歸因方式得改，例如在 `f8-offload` 副本裡加標記，或改由 `CLAUDE_CODE_SHELL_PREFIX` 包一層記錄器。這是新的任務包版本，要另案處理，本次不改凍結探針。

## 參考（不改判決）

本會話用 Bash 實際做的 add／commit 都沒有帶 `GIT_CONFIG_NOSYSTEM=1`，跟雲端試跑「Bash 工具（實際 add／commit）沒有」的觀察一致。
