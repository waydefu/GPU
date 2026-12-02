# D1 P0：安裝並手動驗證（2026-12-02，手機本機）

- 依據：`16-D1-DEPLOYMENT-DESIGN.md` §7 P0（`docs/d1-deployment-design` 分支，`source-commit.txt`）。
- 授權：使用者 2026-12-02「授權 P0」（含接受 §10 殘餘風險的前置；P1 另行授權）。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。**現役 `f8-offload` 沒有變更（仍是 `e0640953…`），沒有建立 `enabled`；結束時 daemon 已停。**

## 安裝（新檔，`installed.sha256`）

| 檔案 | sha256 |
|---|---|
| `/root/.local/bin/f8c5`（v1，guest 內 `gcc -O2 -static`） | `e71f662c…b365` |
| `~/build/f8d7/bin/f8d7`（步驟 1 那支，允許清單＝現役 `out8/bin/proot-fast8`，7／7 PASS） | `acd21d1e…3bf2a` |
| `~/build/f8d7/f8d7-start.sh`（v1） | `eff321dc…4ceb` |

## 門檻

| # | 門檻 | 結果 |
|---|---|---|
| 2a | 第一次啟動、第二次不動作 | PASS：start1 rc 0、start2 rc 0 同一 pid、只有 1 支 daemon |
| 2b | daemon `SigBlk` 只剩 bit 31 | PASS：`0000000080000000` |
| 2c | daemon `SigIgn` 只有 SIGPIPE | **照字面 FAIL**：`0000002000001000` = SIGPIPE（bit 12）**加 bit 37（signal 38）**。bit 37 在整個 Termux 環境都被忽略：日常 Claude Bash 本身就是 `SigIgn=0000002000000000`，python 重設不了它（與 SigBlk 的 bit 31 同類）。門檻是事前寫的，不事後改；實質影響另外量了（下一列） |
| 2c′ | （補量）指令在 D1 與 v1 下拿到的訊號狀態 | 相同：兩者都是 `SigBlk=0 SigIgn=0000002000000000`，各自在新 tracer 下（`sigcmp.txt`） |
| 2d | 依 pidfile 結束後再啟動 | PASS：新 pid、能連線 |
| 2-紅 | 不經 python 重設直接啟動（設計寫「必須是 `0x80001206`」） | **照字面不符，但有紅**：實測 `SigBlk=0000000080001204`（SIGPIPE、SIGQUIT、SIGUSR1 被阻擋；沒有 bit 1／SIGINT，因為它被**忽略**而不是阻擋，見 `SigIgn`）、`SigIgn` 含 SIGINT／SIGQUIT。對照要證明的是「不重設就不乾淨」，這點成立；與事前寫的數值不同如實記錄（fable 第三輪 m5） |
| 3a | 部署路徑跑 `ca1b-semantic.sh` G 類 | PASS：v2（`f8c5`）22／22（`ca1b/semantic.tsv`）。adapter＝只把 `ca1/sock.path` 指向部署 socket、`ca1/v2/f8c3` 指向 `/root/.local/bin/f8c5`，腳本本身未改 |
| 3-紅 | `f8c5` 以 `-DF8C_TEST_BREAK_RC` 建置 | 有紅：G FAIL 3 項（`rc0` 與兩個管線項的 rc 0→1） |
| 3b | 100 次請求 daemon 死亡 0 | PASS：100 次 rc 全 0，daemon 同一 pid |
| 3c | 並行上限拒絕 → 交回、只執行一次 | PASS：`MAX_ACTIVE=1` 的測試 daemon 回拒絕（`reject (cap)` 1 行），`F8C_FALLBACK` 替身被呼叫 1 次、指令執行 1 次 |
| 3d | 40 KB 請求 → 交回、只執行一次 | PASS：交回 1 次、執行 1 次；對照（小請求）不交回、執行 1 次 |
| 4 | 補啟鏈（`f8-shard` → `termux-bg-run --rc-file` → 啟動腳本） | PASS：1.4–1.6 s 內 daemon 起來、`start.rc`=0、能連線 |
| 4-紅 | 啟動腳本不存在時要計數 | **第一次沒紅**（`p0-chain.v1-redcontrol-not-red.out`）：上一次成功留下的 `start.rc=0` 還在，`termux-bg-run` 起不了腳本時不會先清掉它，草稿用「檔案存在」判斷就漏算。**這是草稿的真缺陷**，已修：啟動前先寫 `pending`，結束後仍是 `pending` 就計數（設計與離線測試同步更新）。修正後重跑：有紅（`start.rc=pending`、`failcount=1`） |
| 5 | Stable `:1` 與現役雜湊不變 | PASS（`snap-start.txt`＝`snap-end.txt`） |

## 清理（construction，pid 都記在輸出裡）

- 2d：TERM daemon pid 4231；紅色對照 TERM pid 6845。
- 3c：測試 daemon pid 30425（`p0-testd-stop.out`）。
- 4：補啟鏈測試前 TERM pid 6813、643（兩次）。
- 結束：TERM pid 7829，刪除 socket／pidfile（`p0-end-stop.out`）。沒有殘留的 `f8d7` 程序。

## P0 之後的變更（P1 第 0 步會重裝並重驗）

`f8c5` v2（退回原因碼）、`f8d7-start.sh` v2（帶起 supervisor）、新檔 `f8d7-supervise.py`（§13）、`f8-offload` 草稿的 `pending` 修正與 `unhealthy` 檢查。
