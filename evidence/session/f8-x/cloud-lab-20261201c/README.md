# F8-X 雲端實驗室（三）：手機首輪之後的修正（2026-12-01，`CLOUD-x86_64-VM`）

> 回應手機首輪（[`../DEVICE-RUN-20261201.md`](../DEVICE-RUN-20261201.md)）。全部是雲端 x86_64，不是手機實測。前兩個目錄已發布，依治理規則不再修改。

| 子目錄 | 內容 |
|---|---|
| `F8D5/` | `f8d5`：照抄呼叫端的 SIGPIPE 處置（`f8d4-to-f8d5.diff`）。`result-emu.txt` 是唯一有效的結果，PRoot 使用與手機同樣會洩漏的版本（標籤 `v5.1.107.92` 移除上游 `6c8b9ad` 後加 01–09c）：呼叫端忽略時 `f8d4` 2 項 FAIL（重現手機）、`f8d5` 全過；呼叫端預設時兩者皆過。`result-tagbuild-has-6c8b9ad.txt` 使用未移除 `6c8b9ad` 的建置，guest 一律重設 SIGPIPE，`f8d4`、`f8d5` 都 FAIL，因此無法用來驗證。三個 `result-INVALID-inplace*.txt` 是 Opus 的測試錯誤，指令其實在原地執行，沒有走到 v2；原因依序為 `CLAUDE_PROJECT_DIR` 觸發原地執行、PRoot 內相對路徑的 `AF_UNIX` 連不上、呼叫端 tracer 沒有 `PROOT_L2S_DIR` 而被 daemon 拒絕。判斷依據是 guest 的 TracerPid 與呼叫端相同 |
| `EXITKILL-V3/` | `dp-exitkill-run.sh` v3 的雲端乾跑：由 zip（標籤移除 `6c8b9ad`，代表手機的 `proot-5.1.107.92.zip`，見 `zip-provenance.txt`）建 base／ek（+15）／ek16（+15+16）。三版回歸皆過；SIGKILL 後存活數 base 3×5、ek 0×5、ek16 0×5；父行程忽略 SIGPIPE 時 base 的 guest 繼承且印出 Broken pipe，ek16 都沒有，判 `D4 PASS`、`S16 PASS`。`red-controls.txt` 為兩個應紅對照（base 不洩漏 → `S16 INVALID`；16 無效 → `S16 ELIMINATED`）。`dryrun-runner.diff` 是乾跑唯一的改動 |
| `GUARD-V2/` | `f8x-guard.sh` v2 的離線測試：略過 `cpu-hw-trip-*`、電池節點讀不到時改讀 `battery` thermal zone，加兩個應紅對照 |

雜湊：[`sha256sums.txt`](sha256sums.txt)（不含本 README）。

## 更正（2026-12-01，PR #77 審閱後）

手機本機會話在 PR #77 留言指出，上面 `F8D5/` 與 `EXITKILL-V3/` 的前提錯了。上面兩列與兩個目錄都原樣保留。
- **錯誤的前提**：現役 zip 沒有上游 `6c8b9ad`，所以 guest 會繼承「忽略 SIGPIPE」。實際上現役 zip 本來就有 `6c8b9ad`。首輪的差異來自 `termux-bg-run` **阻擋** SIGPIPE 的訊號遮罩。
- **對兩個目錄的影響**：
  - `F8D5/` 驗的是「呼叫端忽略」這個情境，結果本身沒錯，但跟手機無關，`f8d5` 撤回。
  - `EXITKILL-V3/` 用的「移除 `6c8b9ad`」替身 zip 不代表手機。在真正的 zip 上，補丁 16 會被 `--batch` 反向套用，所以補丁 16 與 `S16` 撤回。

| 子目錄 | 內容 |
|---|---|
| `PR77-VERIFY/` | 雲端核對手機的說法。`patch16.txt`：標籤 `event.c` 的雜湊與手機的 zip 相同、已含重設；16 用 `--batch` 會被反向套用（偏移與手機逐字相同），加 `--forward` 則 rc=1。`sig.txt`：阻擋與不阻擋 SIGPIPE 的差別；Python `execv` 會把「忽略 SIGPIPE」帶給子程序（手機修法 (a) 若照字面寫會中這個陷阱）；`env --default-signal` 也能解除阻擋。`launcher-test.txt`：`launch.template.sh` v3 在模擬的 `termux-bg-run` 遮罩下讓 runner 回到空遮罩（`PIPESTATUS=141 0`）；舊版重現手機的 `Broken pipe`；Python 沒重設時拒絕啟動 |
| `PR77-VERIFY/EXITKILL-V4/` | `dp-exitkill-run.sh` v4 的雲端乾跑：用未修改的標籤 zip（`event.c` 與手機的 zip 相同），只建 base／ek，補丁都加 `--forward`，並經 `launch.template.sh` v3 在模擬遮罩下啟動。回歸兩版都過；存活數 base 3×5、ek 0×5；孤兒 0；判 `D4 PASS`。`source-sigpipe-reset.tsv` 記錄兩版來源都已含重設（只記錄，不判決） |
