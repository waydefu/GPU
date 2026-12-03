---
name: redline-hook
description: 12-01 啟用 F8 紅線 PreToolUse hook；晚間改跑 Rust 版（~/.claude/hooks/bin/f8-redline，15 ms，找不到就退回 Python；PR waydefu/GPU#65）；f8-offload 曾讓所有 hook 讀到空 stdin（11-30 起 rtk/hybrid2 hook 也空轉），已修並實測擋下
metadata:
  type: project
---

2026-12-01 在 `~/.claude/settings.json` 的 PreToolUse 加入 `python3 -I /root/.claude/hooks/f8-redline.py`（matcher `Bash|Write|Edit|MultiEdit|NotebookEdit|Agent|Task`，與 rtk 並列）。擋 Stable `com.termux.x11`／`:1`、broad kill、非 5038 的 adb、寫凍結 gate-a-a1 證據；動現役 proot-fast8／shard／f8desk 與 adb install 會 ask；記憶體 < 1500 MB 擋開子代理。原始碼與 213 條測資備份在 waydefu/GPU `core-src/claude-hooks/`（PR #65）；回退檔 `settings.json.pre-redline-20261201`。使用者決定先維持 Python 版（約 70–100 ms／次）。12-01 已裝 Rust 1.100.1（rustup minimal，~/.rustup 505 MB）並預抓 regex／serde_json；骨架 `~/.claude/hooks/f8-redline-rs/` 實測 5–7 ms／次（Python 68–71）。要移植須 213 條測資全同＋Opus 審查。

**12-01 實測：** 第一次新會話實測 INACTIVE。根因不是載入時機，而是 `CLAUDE_CODE_SHELL_PREFIX=f8-offload` 也包 hook 指令、給 /dev/null stdin → 所有 hook 收到空輸入照設計放行（rtk hook、hybrid2 提示從 11-30 起也空轉）。修法：f8-offload 遇 `CLAUDE_PROJECT_DIR`（只有 hook 有）就原地執行；修後同一會話 `killall` 探針被擋、`echo` 放行。設定改動在已開的會話會熱載入。Opus 審查（12-01）：APPROVE_WITH_FIXES，只補註解；CLI 起的 stdio MCP（serena）也走前綴、同樣缺 stdin，serena 長期 `CONNECTION_CLOSED` 可能就是這個，12-01 晚已確認：修正後新會話 serena `Connection established`（Serena 1.28.1）——長期 CONNECTION_CLOSED 就是這個原因（12-01 對照：經 f8-offload 帶 CLAUDE_PROJECT_DIR 時 serena 回 initialize、不帶則無回應；CLI 起 MCP 是否設這個變數未證實，不行就在 ~/.claude.json serena env 加旗標）。f8-offload 測試的 T8／T13 清理檢查在多會話同時跑時會誤報（全系統計數），與此修正無關。f8-offload 修前備份在會話 scratchpad（易失），repo 版即正本。

**Why:** 紅線原本只靠文字，子代理和長上下文會漏；hook 由程式執行，不佔 token。
**How to apply:** 改規則先改 `f8-redline.cases.tsv` 再改程式，跑 `f8-redline.test.sh` 並做一次紅色對照；改完同步到 PR 目錄。hook 沒反應時先查 stdin 有沒有到（暫時在 hook 記 `os.fstat(0)` 與長度），別先假設是載入問題（無頭 `claude -p` 未登入，不能用）。實測探針用 `killall <不存在的名字>`，不要用 `adb devices`（hook 沒生效時會起 5037）。相關 [[claude-context-trim-20261129]]。

**12-01 晚 Rust 移植：** 實作 opus、中途審 opus、最終審 fable（APPROVE_WITH_FIXES）。審查順帶抓到原版 Python 的寫入繞過：空字串 token、黏住的 `)>`、`>& f`、session cwd 在凍結目錄、`sort --output`、指數變數展開；Python 先修＋測資 248 條，再鏡像 Rust。部署設計：install.sh 驗過才裝到 `~/.claude/hooks/bin/f8-redline`，binary 內嵌 .py 偵測漂移就退回 Python，settings 指令找不到 binary 也退回 Python。跑舊版對照一律 `ulimit -v`（12-01 曾因此 OOM）。

**12-01 晚部署：** settings 指令改為 `b=/root/.claude/hooks/bin/f8-redline; [ -x "$b" ] && exec "$b"; exec python3 -I .../f8-redline.py`（回退檔 `settings.json.pre-rust-20261201`）。實測：記錄包裝證明跑的是 Rust、拿掉執行權限時改由 Python 擋下。改規則：先改 .py＋cases.tsv → 鏡像 src/main.rs → `f8-redline-rs/install.sh`（自己會排 f8-heavy，別外包一層）。原始碼在 `~/.claude/hooks/f8-redline-rs/`，PR #65 `7154371`。系統 python3 升級後要重產 pyclass.rs。

**12-01 收工狀態：** Rust 版上線、所有審查修正已完成並推上 PR #65（`7154371`，OPEN，待使用者合併）。沒有未完成項目；下次只需在 python3 升級或改規則時跑 `install.sh`。
