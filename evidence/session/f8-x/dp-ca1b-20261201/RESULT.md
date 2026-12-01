# DP-CA1B v1／v1.5／v2 同場 ABBA 結果（ET-08／V3，2026-12-01，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` 第 3 步（PR #75 `449317b`）；任務包 `device-packs/ca1/`（`main` `3ce4fa4`）。前提 DP-CA1A A2 判 `CHOREO_DOMINANT`。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。attempt A1，FREEZE `d4923fe9…8000`，執行條件見 FREEZE §E：電池換算檔、排除 `cpu-hw-trip-*`、外接散熱、不等熱態穩定。
- v2（`f8d4` relay＋`f8c3`）只建置並執行於 job 目錄內。殘餘記憶體安全風險由使用者在手冊 §0 接受，範圍只限實驗。

## 判決

**`NOT_GO`**（p50 過關，但 v2 的 G 類語意有 FAIL：先修）。依 FREEZE §B，NOT_GO 不得重跑。

## 數據（`ca1b-judge.json`）

| 項目 | v1 | v1.5 | v2 | 門檻 |
|---|---|---|---|---|
| 樣本數（rc≠0 個數） | 30（0） | 30（0） | 30（0） | ≥ 24 |
| 派送 p50 | 210.55 ms | 162.63 ms | **41.87 ms** | — |
| v2/v1 p50 | | | **0.199** | GO ≤ 0.40 ✔ |
| 介面 tracer stop 數中位數 | 1280 | 817.5 | **19** | — |
| v2/v1 stop 比 | | | **0.015** | ≤ 0.10 ✔ |
| v1.5/v2 p50 | | 3.88 | | ≤ 1.5 才選 v1.5 ✘ |
| daemon 死亡（每 100 次請求） | | | 0（100/100 OK） | ≤ 1 ✔ |
| A/A（v1 對 v1b） | 通過（未判 INVALID） | | | ≤ 0.10 |
| 應紅對照 v2x（rc 0→1） | `rc0` 等 G 類 FAIL：**紅了** | | | 必須紅 |
| 孤兒 | 0 | | | 0 |

**v2 的 G 類 FAIL（2 項）**：
- `pipe:seq 1 1000000 | head -1`：參考端輸出 `1`、`seq: write error: Broken pipe`、rc=0；v2 輸出 `1`、rc=0。
- `pipe:yes | head -1`：參考端輸出 `y`、`yes: standard output: Broken pipe`、rc=0；v2 輸出 `y`、rc=0。

v1、v1b、v1.5 這兩項都 PASS，其餘 G 類項目 v2 全部 PASS，包括 `bg-no-sigpipe`、`exactly-once`、`nohup-survives-rc` 與清理項。

## FAIL 的機制（診斷，不改判決）

- 參考端是在同一個 guest 內執行的 `bash -c`。在 fast9+09c 底下，guest 程序會繼承**被忽略的 SIGPIPE**。本會話 Bash 的 `SigIgn` 含 bit 12（`0x…1000`），桌面主 tracer 也是。所以讀端提早結束時，寫端拿到的是 EPIPE 並印出錯誤，而不是被 SIGPIPE 靜默終止。
- 這是 Termux 上 proot-distro 的已知洩漏。`waydefu/proot` 的 `stat-at-enter` 分支有修正 `6c8b9ad`（"tracee: don't leak an ignored SIGPIPE into the guest"，在 `event.c` 的 fork 子程序執行 `signal(SIGPIPE, SIG_DFL)`），但 fast9+09c（補丁 01–09c）沒有收這個修正。
- v1／v1.5 沿用繼承下來的「忽略」，所以跟參考端一致。v2 的 `f8d4.c:95` 依 H3S2-3 刻意重設成 `SIG_DFL`（「guest 不繼承 SIG_IGN」），結果成了「正常系統」的行為：寫端被靜默終止、沒有錯誤訊息，於是和參考端不同。
- 雲端乾跑沒看到這個差異，因為雲端參考端的 SIGPIPE 本來就是預設值。
- 結論：這兩項 FAIL 是「v2 採用正常系統語意」與「現役 guest 的洩漏語意」之間的取捨，不是 v2 執行錯誤或重複執行。要修有兩條路，選哪條是使用者決定，而且都要新版本、新 attempt、新授權：
  - （a）讓 v2 保留繼承下來的處置方式，跟 v1 一致；
  - （b）先把 SIGPIPE 修正收進 PRoot，讓參考端也變成 `SIG_DFL`，再重量。

## 記錄項（不判 FAIL）

- `late-output-after-rc`：各臂都是 `[started ]`，rc 之後的背景輸出被丟棄，跟設計說明一致。
- v1／v1.5 的 `cleanup-setsid-child`：5/5 存活（現役行為）。v1b 有 1/5 的子程序沒啟動（記錄項）。

## Stable 與現役

`A1/snap-end.txt` 與執行前一致。
