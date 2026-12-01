# f8d6 手機審查修正與重建（D1 第 1 步後續，2026-12-02，手機本機）

- 授權：使用者在 PR #81 回報後說「你直接修」。範圍是修正 `f8d6.c` 與 `build-f8d6.sh`、在手機上重建並測試。**daemon 沒有啟動，也沒有安裝或部署。**
- 執行者：Claude Opus 5.5（手機本機會話）。job：`~/f8x-f8d6-build-20261202-r2/`。job 內的原始碼與 repo 版本逐位元相同（`cmp`）。雜湊見 `inputs-and-outputs.sha256`。

## 修正（`device-packs/ca1/`）

1. `f8d6.c` 的 `peer_tracer()`：改為 `strstr(sb,"\nTracerPid:")`、偏移 11，從行首比對。修正前，同 UID 的程序可以把 comm 設成 `TracerPid:<pid>`，騙過身分閘（PR #81 已在手機上實證）。
2. `f8d6.c`：exe 允許清單抽成 `tracer_exe_ok()`。讀完 T 的 cmdline／environ 之後，跟 TracerPid 一起再驗一次，補上 pid 重用的空窗。
3. `build-f8d6.sh`：
   - 加上 `set -o pipefail`。
   - 閘門改成「恰好 6 行 PASS 且沒有 FAIL」，報告被截斷或不存在時會 fail closed。
   - 拿掉沒用到的 `fail` 變數。
   - 允許清單不得有空項目，每一項都必須是一般檔案；HOSTENV 必須是絕對路徑且可執行。
4. 新增 `test-f8d6-gate.c`（紅綠對照）。重新產生 `f8d4-to-f8d6.diff`，並更新 `README-ca1-packs.md`。

## 手機結果

- 重建（`build-run.log`、`f8d6.hardening.txt`）：clang 21.1.8，0 個警告，6 項 readelf 檢查都 PASS。允許清單是本會話 Bash 讀到的 `readlink /proc/<TracerPid>/exe`，也就是現役 `out8/bin/proot-fast8`（`4a6bc677…`）。產物 sha256 `4b1f4157…41fb`，不發布。
- 閘門紅色對照：把報告截成前 9 行（只有 3 行 PASS）後，新閘門會拒絕。
- `test-f8d6-gate`：comm 設成 `TracerPid:12345`。

| 環境 | 真實 TracerPid | 新解析 | 舊解析（紅色對照） | exe 在清單內 | 父程序 exe（紅色對照） | 結果 |
|---|---|---|---|---|---|---|
| Termux 原生（`t-native.out`） | 0 | 0 | 12345 | 1 | 0 | PASS |
| PRoot guest（`t-guest.out`） | 25132 | 25132 | 12345 | 1 | 0 | PASS |

## 審查

opus 唯讀審查判定可合併，沒有 blocker 或 major。3 個 minor 處理如下：
- 測試缺 exe 的反例：已補。
- diff 與 README 過時：已更新。
- 用 `-DF8D_TEST_NOGATE` 建置時，`tracer_exe_ok` 有一個 unused-function 警告：不修。只影響測試建置，發行建置是 0 個警告。

repo 裡其他解析 `TracerPid` 的地方都已錨定，只剩 `f8d4.c:59` 和凍結證據裡的副本，這兩處依規定不改。

## 尚未做的事

雲端的語意清單（22 項）與 fuzz 還沒在修正後重跑。daemon 也還沒在手機上實際執行。這兩件事加上部署設計、殘餘風險表態，都是部署授權之前要完成的。
