# D1 P1 第 3 步：觀察期結果（2026-12-05 17:45 寫回，手機本機）

- 依據：[`../d1-p1-20261202/RESULT.md`](../d1-p1-20261202/RESULT.md)「第 3 步：觀察期」，停止條件於 2026-12-02 事前寫定，本次未改。
- 觀察期：2026-12-02 18:50 起 24 h（至 12-03 18:50）。寫回時已上線約 71 h，以下同時列出整段。
- 方法：只讀現役狀態檔（`$PREFIX/var/run/f8d7/`、`/root/.config/f8d7/`），沒有改動、重啟或測試任何現役元件，沒用 ADB。
- 執行者：Claude Fable 5.2（手機本機 Claude Code 會話）。
- **結果：四個停止條件都沒有觸發，D1 維持上線。** 24 h 之後有兩件事要記：12-05 上午整個 Termux 重啟一次（D1 自動補啟；使用者說明原因是剪片的 log 爆量），以及 12-05 16:48 一筆 `125`。

## 停止條件

| 條件（任一成立 → `disabled`） | 觀察值（至 12-05 17:45） | 判定 |
|---|---|---|
| `anomaly` | `anomaly` 檔不存在；`unmatched` 0；`disabled` 不存在、`enabled` 在 | 未觸發 |
| supervisor 恢復 > 3 次 | `recoveries` 0；`probes_fail` 0／`probes_ok` 16,182；`health.log` 0 bytes（無 HANG、無 construction 紀錄） | 未觸發 |
| `fallback.log` 的 `125` 一天 > 50 行 | 整段共 1 行（12-05 16:48:55）；12-02～12-04 為 0 行（檔案到 12-05 16:48 才建立） | 未觸發 |
| 使用者回報重複執行、rc 錯誤或輸出遺失 | 本紀錄量不到（`null`）；使用者 12-05 指示寫回時沒有提出 | 未觸發（依使用者未回報） |

現役雜湊不變：`f8-offload` `037b9e5e…`、`f8c5` `f97f2e02…`，與 [`../d1-p1-20261202/live/live-files.sha256`](../d1-p1-20261202/live/live-files.sha256) 相同。

## 24 h 之後的事件

`f8d7.log` 沒有時間戳，以下時間由檔案 mtime、`start.log` 與探測行數推得，推估處已標明。

1. **記憶體閘拒絕 9 行**（`reject (MemAvailable < 1536000 kB or unreadable)`，log 第 13,455–13,585 行）。
   - 探測每 15 s 至少一行，所以最早也在上線後約 55 h（12-05 02:30 之後），不在 24 h 觀察期內。
   - 判讀（推論，未直接證明）：這 9 行是 supervisor 探測拿到的拒絕，不是使用者指令。依據是當時 `fallback.log` 還不存在，而 `f8c5` 交回 v1 一定會在那裡留一行；探測計數也沒有失敗。
2. **整個 Termux 重啟（12-05 10:08 前後）**。
   - `start.log` 多一行 `2026-12-05 10:09:15 started pid=30029`；supervisor 也是新的（pid 30041，`recoveries` 仍為 0，所以不是 supervisor 的恢復動作）。
   - Stable `:1` 同時換了：X server pid 26480 → 25113、`X1` socket inode 2631476 → 590511、socket 建立時間 10:08:18。`f8d7` 比它晚 57 s 起來，補啟鏈有作用，之後探測全過。
   - 停機長度：探測數換算運轉約 67.4 h，對照牆鐘約 70.8 h，停機上限約 3.6 h（推估；停止時刻未知，`health.log` mtime 06:28 只是線索）。這段期間 Claude Bash 走 v1，依設計不寫 `fallback.log`。
   - 原因（使用者 12-05 說明，本紀錄未獨立查證）：剪片工作的 log 爆量。重啟前的記憶體閘拒絕與此相符；與 D1 無關。D1 的 kill 只針對自己 pidfile 的 pid，本次沒有執行過。
3. **`125` 一筆（12-05 16:48:55）**。有對到 daemon 的拒絕（`unmatched` 0），沒有觸發 `anomaly`。log 在那之後沒有記憶體閘或其他非 `parse` 的拒絕行，原因未查；依第 0 步 0c，超過上限或 40 KB 的請求會得到 `125` 且不執行。

## 沒量的

- 經過 D1 的指令數：`f8d7` 不記成功的請求，`null`。
- 觀察期內的延遲：沒有重量，仍以第 2 步的 p50 112.2 ms 為準。
- 計數器與 log 行數沒有逐行對帳（log 無時間戳；`reject` 行 16,184、`daemon_rejects` 16,183，快照與計數之間還在跑）。
- `[event-loop-stall]` 對照沒做。

## 檔案

`health.json`、`start.log`、`fallback.log` 是 17:45 的現役副本；`f8d7-log-linecounts.txt` 是各種行的計數，`f8d7-log-nonprobe-lines.txt` 是非探測行與行號。完整 `f8d7.log`（340,794 bytes，SHA256 `1d1e7290…`，16 千行幾乎全是探測）不發布，見 [`PUBLISHED-SUBSET.md`](PUBLISHED-SUBSET.md)。
