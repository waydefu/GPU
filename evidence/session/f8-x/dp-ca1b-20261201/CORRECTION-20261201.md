# 更正紀錄：DP-CA1B 首輪兩項 SIGPIPE 語意差異的成因（2026-12-01）

> 本檔在首輪證據發布後新增。`RESULT.md`、`A1/`、`sha256sums.txt` 都不改；首輪判決 `NOT_GO` 照舊保留，不重判。這裡只更正**成因的解讀**。

## 原本的解讀（錯誤）

`RESULT.md` 第 34–35 行寫：fast9+09c 的 guest 繼承了**被忽略的** SIGPIPE，原因是 fast9+09c 沒有收上游 `6c8b9ad`。`../DEVICE-RUN-20261201.md`、ADR §7.1 的 V3 列，以及 Opus 據此寫的 `rounds/OPUS-POST-VERDICT.md` P7、P8 都沿用了這個解讀。

## 更正後的成因

這兩項 FAIL 不是 PRoot 造成的，而是測試環境的訊號遮罩：

- `termux-bg-run` 啟動的程序會**阻擋**（block）SIGPIPE，不是**忽略**（ignore）它。被阻擋的訊號會跨 fork 與 exec 一路繼承。
- 參考端與 v1／v1.5 的 guest 都繼承了這個遮罩，所以寫端拿到 EPIPE，印出 `write error: Broken pipe`。
- f8d4 在子程序把遮罩清空，所以 v2 的寫端被 SIGPIPE 靜默終止，跟參考端不同。
- 日常 Claude Bash 經 `f8-offload` 走現役 shard tracer，**沒有**阻擋 SIGPIPE。所以 v2 的行為才跟日常一致。
- 現役 `proot-5.1.107.92.zip` 本來就含 `6c8b9ad`。

## 來源

| 項目 | 數值 | 來源 |
|---|---|---|
| 由 `termux-bg-run` 啟動的程序的 `SigBlk` | `0000000080001206`；其父程序 `timeout` 為 `…80001204`；兩者都含 bit 12 | 手機本機會話，PR #77 留言（comment id 7314719271） |
| 由 job 的 `run-copy-l2s.sh` 啟動的 guest | `SigBlk` 為 `0000000000001206`，`SigIgn` 不含 PIPE；`seq 1 1000000 \| head -1` 印出 `write error: Broken pipe`，`PIPESTATUS=1 0` | 同上 |
| 日常 Claude Bash（經 `f8-offload` 到現役 shard tracer） | `SigBlk` 為 `0000000000000002`（不含 PIPE） | 同上 |
| 現役 zip（`deploy-proot-candidate.sh` 的 `BASE_ZIP`） | sha256 `29385d1d…2135`；`src/tracee/event.c` sha256 `f7632cc7…ec8a`，第 111 行是 `signal(SIGPIPE, SIG_DFL);`；以凍結基準副本實測，父程序 `trap "" PIPE` 時 guest 的 `SigIgn` 為 `0000002000000001`（不含 PIPE） | 同上 |
| 首輪「`SigIgn` 含 `0x1000`」的由來 | Bash 工具的 hook 把 `grep` 改寫成 `rtk grep`；Rust 程式啟動時會把 SIGPIPE 設成忽略，Termux 的 gawk 也會。所以它們讀到的 `/proc/self/status` 是自己的狀態 | 同上（手機本機診斷腳本 `~/f8x-runs-20261201/diag-sigpipe*.sh`，未發布） |
| 雲端旁證 | ① 上游標籤 `v5.1.107.92` 的 `event.c` sha256 同為 `f7632cc7…ec8a`，第 111 行相同。② 在標籤加 01–09c 上用 `--batch` 套補丁 16，輸出 `Assuming -R`、`Hunk #2 succeeded at 101 (offset 4 lines)`，與手機逐字相同。③ 阻擋 SIGPIPE 時重現 `write error: Broken pipe`、`PIPESTATUS=1 0`；不阻擋時為 `141 0` | `../cloud-lab-20261201c/PR77-VERIFY/`（`CLOUD-x86_64-VM`，不是手機實測） |
| 雲端**未能**重現的部分 | 雲端的 `rtk grep` 會另起 `grep` 子程序讀檔，而子程序的 SIGPIPE 已被重設，所以讀到的 `SigIgn` 不含 PIPE；雲端也沒有安裝 gawk。這一項只採手機的觀察 | `../cloud-lab-20261201c/PR77-VERIFY/sig.txt` F 段 |

## 影響

- 首輪 `NOT_GO` 的兩項 FAIL，反映的是 `termux-bg-run` 測試環境，不是日常行為，也不是 PRoot。
- 新 attempt 改用 `launch.template.sh` v3：在啟動 runner 前清空遮罩，並把 SIGPIPE 設回預設。v2 臂維持 `f8d4`。`f8d5` 與補丁 16 都撤回（`rounds/OPUS-POST-VERDICT.md` P10）。
- 讀 `SigIgn`／`SigBlk` 一律用 `sed`，不要用 `grep`（在 Bash 工具裡會被改寫成 `rtk grep`）或 `awk`。
