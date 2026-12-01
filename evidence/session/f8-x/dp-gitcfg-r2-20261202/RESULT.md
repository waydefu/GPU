# DP-GITCFG v2 結果（第二輪，2026-12-01 深夜，手機本機，PRoot guest 內唯讀）

- 依據：`13-DEVICE-RUNBOOK.md` §5 第 3 項（main `7a9bdea`）；探針 `device-packs/dp-gitcfg-probe.py` v2，改用 `CLAUDECODE` 歸因，sha256 見 `inputs.sha256`。
- 授權：使用者在本會話確認第二輪要跑這一項（`RUN-NOTE.txt`）。執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。job：`~/f8x-dp-gitcfg-20261201-A2/`。
- 自測 `--selftest`：PASS（`env_attribution: ok`；應紅對照，也就是不帶 `CLAUDECODE` 的呼叫，沒有被算成 Claude）。

## 判讀（依任務包 README 先寫死的規則）

**system 層對 Claude 會建立物件的 git 呼叫是可用的**：觀察期間 Claude 發出的會建立物件的子命令有 `add`、`commit` 各 1 筆，都沒有帶 `GIT_CONFIG_NOSYSTEM`。

| 項目 | 值 |
|---|---|
| git 呼叫總數（300 s） | 46 |
| 判定為 Claude 發出 | 25（祖先鏈含 claude／claude-desktop，或環境帶 `CLAUDECODE`） |
| 其中帶 `GIT_CONFIG_NOSYSTEM=1` | 16 筆，**全部是唯讀**：`diff`、`ls-files`、`merge-base`、`rev-list`、`rev-parse`。來自桌面版自己的 git（祖先鏈是 `claude-desktop → proot-fast8`） |
| Claude 發出、會建立物件 | `add` ×1、`commit` ×1。來自本會話的 Bash 工具（靠 `CLAUDECODE` 歸因，祖先鏈是 `bash → proot-fast8`），`NOSYSTEM` 未設定 |
| 未歸為 Claude | 21 筆，大多是 `bash → proot-fp → shard-daemon.sh`，也就是桌面版經 `f8-git` 的唯讀 git（這條路徑不帶 `CLAUDECODE`）。另有 1 筆 `bash → proot-fast8 → shard-daemon.sh`。全部是唯讀的 `ls-files`、`diff`、`rev-list` |
| guest `/etc/gitconfig` | 不存在（`git config --system --list` rc 128） |

## 限制

- 只觀察到 Bash 工具發出的寫入。如果桌面版自己的 UI 動作（例如它代為提交或開 PR）會寫物件，這次沒有觀察到；它的唯讀呼叫都帶 `NOSYSTEM=1`，所以這類寫入若也帶，就讀不到 system 層。
- 樣本只有一次提交（add＋commit）。

## 對部署提案 B 的意義

把 `core.createObject=rename` 放在 guest 的 `/etc/gitconfig`，對 Bash 工具發出的 `git add`／`commit` 有效。DP-CA3 的判決是 `D2 INCONCLUSIVE`，要不要部署仍需使用者另行授權。
