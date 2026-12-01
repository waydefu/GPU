# DP-CA1A 派送分解結果（ET-07／V2，2026-12-01，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` 第 2 步（PR #75 `449317b`）；任務包 `device-packs/ca1/`（`main` `3ce4fa4`）；`src/` 四檔與現役、`core-src/f8-proot-fast/shard/` 逐位元相同。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。Termux 原生以 `termux-bg-run` 執行 `launch.sh` → 凍結 runner。

## Attempt 一覽

| attempt | FREEZE sha256 | 結果 |
|---|---|---|
| A1 | `146cf76c…c918` | **INVALID（基礎設施）**：21:13:01 第一次 guard 檢查就中止，0 cell、0 樣本。原因：guard 的 `cpu*` 比對讀到 `cpu-hw-trip-0/1`，這兩個 zone 恆為 95000（硬體跳脫門檻），不是溫度。保留不動，見 `A1/`。 |
| A2 | `652a4656…c51b` | **`CHOREO_DOMINANT`（v2 進入 V3）**，見 `A2/`。 |

A2 的執行條件寫在 FREEZE §E（看到資料前寫入）：
- 電池溫度改用換算檔監看（使用者決定）。
- guard 的 thermal root 排除兩個 `cpu-hw-trip-*` zone。
- 外接散熱開啟。
- 使用者指示不等熱態穩定。

## A2 判讀（`ca1a-judge.json`）

| 項目 | 值 | 門檻／說明 |
|---|---|---|
| 有效 v1i 樣本 | 60（作廢 0） | ≥ 40 |
| 應紅對照 v1x（拿掉 S3） | 6 個樣本，0 個五段齊全 | 必須 0：**紅了** |
| 時間戳擾動 \|v1i−v1p\| | 9.47 ms | ≤ 20 ms |
| 牆鐘跳動（clock.tsv） | 各 cell 0.000 ms | ≤ 2 ms |
| 孤兒 | 0（寬限 1 s） | 0 |
| am 後備路徑占比 | 0.0 | — |
| 編舞占比 (S2−S1 + S5−S4)/(S5−S1) | **0.576** | ≥ 0.5 → CHOREO_DOMINANT |
| 交接占比 (S3−S2)/(S5−S1) | 0.329 | < 0.5 |
| 各段 p50 | S1→S2 72.71、S2→S3 74.47、S3→S4 13.75、S4→S5 57.61 ms；總和 226.33 ms | 牆鐘 p50 252.36 ms |
| 介面 tracer 每條指令 stop 數中位數 | v1p 1283、v1i 1284 | 前幾名：openat、fstat、fstatat64、faccessat |

依手冊：判 `CHOREO_DOMINANT` → 進第 3 步 DP-CA1B。

## Stable 與現役

`A2/snap-end.txt` 與執行前的快照一致：Stable `:1` PID 25654、X1 inode 3129097，現役五檔與 `~/.local/bin/git` 的 sha256 都沒變。
