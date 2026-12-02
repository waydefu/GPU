# D1 能否給其他代理用：Codex、Hermes、Antigravity 的 shell 指令執行方式（2026-12-02，唯讀研究）

> 唯讀研究，沒有改任何代理的設定，也沒有執行任何代理任務。動到任何代理的設定或程式碼都是現役變更，要另外授權。
> 方法：三個 sonnet 唯讀代理分頭查（原始碼、設定檔、`--help`、binary 的 `strings`），主代理逐家複核關鍵證據。

## 為什麼 Claude 能「自動」用 D1

Claude Code 有正式設定 `CLAUDE_CODE_SHELL_PREFIX`：每個 Bash 指令都以 `<prefix> '<整段腳本>'` 執行。D1 接在 `f8-offload` 這個 prefix 上，不靠 md 規則或 hook，所以不會因為模型沒照規則做而失效（`16-D1-DEPLOYMENT-DESIGN.md`）。

Hybrid 2.0 的 `hybrid2` MCP 工具（唯讀的清單、搜尋、git）本來就在 Termux 原生的 daemon 執行，不經 PRoot，**不需要 D1**。需要研究的是各代理自己的 shell 指令。

## 結果

| 代理 | 版本（核對過） | 怎麼執行指令 | 有沒有 prefix 類設定 |
|---|---|---|---|
| **Hermes** | `/usr/local/lib/hermes-agent` git `8fc0374447` | **已確認**：每個指令起一個新的 `bash -c <腳本>`（`login` 時 `bash -l -c`），`tools/environments/local.py:1286`；`subprocess.Popen(..., stdin=DEVNULL（有 stdin_data 時才用 PIPE）, start_new_session=True)`（:1290-1296）。腳本由 Hermes 自己組成：載入 session 快照、`cd`、使用者指令、cwd 標記。bash 由 `_find_bash()` 找（staged bash → `which bash` → `/usr/bin/bash` …，`$SHELL` 只是很後面的備援） | **沒有**（`local.py`、`base.py`、`terminal_tool.py` 都找不到 prefix／wrapper 類設定）。`terminal.shell_init_files`／`auto_source_bashrc` 只是在同一個 bash 裡先 source 檔案 |
| **Codex** | `codex-cli 0.171.0-alpha.13.2`（ChatGPT 桌面版內附 `/usr/lib/chatgpt/resources/codex`；`~/.codex/version.json` 的 0.153.2 是舊值） | **未實測**。binary 含 `unified_exec`（102 處）、`write_stdin`（37）、`allow_login_shell`、`shell_zsh_fork`、`use_linux_sandbox_bwrap`、`use_legacy_landlock`：工具是 `exec_command`＋`write_stdin`，代表**互動式 PTY、可以中途寫 stdin**；`~/.codex/shell_snapshots/*.sh` 有 `shopt -s login_shell`，推測是 login bash；沙箱可能是 bwrap | **沒有** prefix 類設定。`shell_environment_policy` 只過濾環境變數。唯一的攔截點是 `~/.codex/hooks.json` 的 `PreToolUse`（目前接紅線 hook），只能放行或擋，不能包裝執行 |
| **Antigravity（agy）** | 1.5.12（Go binary） | **未實測**。binary 的 `RunCommandToolConfig` 有 `ShellPath`、`ShellSetupScript`、`EnablePty`、`EnablePersistentMode`（持久終端機）、`ExecutionMode`、沙箱等欄位；`~/.gemini/antigravity-cli/persistent_terminals/` 存在 | **沒有文件化的設定**。`ShellPath` 是 proto 欄位，沒找到對應的 settings 鍵或環境變數；`--settings` 接受的鍵名未驗證 |

## 結論

**三家都沒有像 `CLAUDE_CODE_SHELL_PREFIX` 那樣「改一個設定就自動套用」的正式入口。** 要讓它們用 D1，只有三種做法，各有代價：

1. **在 PATH 前面放一個假的 `bash`**（攔 `bash -c <腳本>` 轉給 `f8-offload`）。不用改代理程式碼，但：
   - 影響範圍是整個 PATH，同一環境的其他程式呼叫 bash 也會被攔，必須只放進該代理專用的啟動 PATH；
   - Hermes 的腳本依賴真的 bash（快照、cwd 標記），假 bash 必須處理 `-l`、`-c`、stdin，脆弱；
   - Hermes 會先找 staged bash，PATH 的假 bash 不一定會被用到（未驗證）。
2. **改代理的程式碼一行**（只適用 Hermes）：在 `local.py:1286` 的 `args` 前面插入可設定的 prefix。最小、最可控，但 **Hermes 更新會蓋掉**（`hermes-update` 的已知模式），要做成更新後自動重套的補丁，或推給上游。
3. **代理不支援時就不用**。

**語意上的差異比入口更關鍵**：D1 驗證過的是 Claude 的用法（一次性 `bash -c`、stdin 為 `/dev/null`、指令結束就回）。
- **Hermes**：一次性 `bash -c`、stdin 預設 `/dev/null`，**和 D1 最接近**。有 `stdin_data` 的指令要保持原路徑（D1 不轉送 stdin）。
- **Codex**：互動式 PTY＋`write_stdin`，D1 的 relay 沒有 PTY、也不能中途寫 stdin，**不相容**，除非 Codex 有非 PTY 的執行模式（未驗證）。
- **Antigravity**：可能是持久終端機或 PTY，**很可能不相容**（未驗證）。

## 建議

- **Hermes 值得試**：與 D1 語意最接近，改動最小。下一步（需授權）：
  1. 實測 Hermes 實際用的 bash 路徑與 argv（`strace -f -e execve` 一個無害指令，或讀 `run_env`）。
  2. 做一行 prefix 補丁的實驗版，在 job 內跑 D1 的語意清單；`stdin_data` 與背景指令的行為另外驗。
  3. 處理 Hermes 更新會蓋掉補丁的問題。
- **Codex、Antigravity 暫不做**：先各用一個無害任務實測 argv 與是否用 PTY（需授權執行代理任務），確定有非 PTY 的一次性執行模式再評估。
- 不建議全域的假 `bash`：影響太廣，與「不碰現役」的原則衝突。

## 證據與限制

- Hermes 的兩處程式碼已由主代理重讀確認（`local.py:1284-1296`、git HEAD）。
- Codex 的版本與 binary 字串計數、Antigravity 的版本與 `RunCommandToolConfig` 字串，已由主代理重新核對；**執行時的 argv、PTY、stdin 行為三家都沒有實測**（研究範圍限制為不執行代理任務）。
- 研究過程留在 `/tmp` 的一份 agy 字串傾印已刪除。
