# OPUS-POST：裁決後 Opus 的雲端補充（2026-12-01，`CLOUD-x86_64-VM`）

新增檔案，不改本證據目錄既有檔。判讀見 [`rounds/OPUS-POST-VERDICT.md`](../../../../../docs/f8-x-runtime-research-20261201/rounds/OPUS-POST-VERDICT.md)。

| 檔 | 內容 |
|---|---|
| `o9-respawn.sh`、`o9-respawn.txt` | **O9 更正**：`core.fsmonitor=true` 時，`fsmonitor--daemon stop` 之後的下一次 `git status` 會自動重啟 daemon，並在 `.git` 留下 `fsmonitor--daemon.ipc` 與 cookie 目錄；設定拿掉後不會（紅色對照）。O9 原本「daemon 停止後退回完整掃描」的對照因此沒有測到它宣稱的情境 |
| `gitcfg-cloud.jsonl` | `dp-gitcfg-probe.py` 在本研究容器觀察 60 秒的 git 呼叫：只記子命令、祖先行程名稱、白名單 `GIT_*` 變數（布林／列舉值或 `set`）。首列是 `claude` 執行檔內的 `GIT_CONFIG_*` 字串與 system 層設定的**鍵名** |
| `guard-selftest/` | `device-packs/f8x-guard.sh` 的離線自測：逾時回 124、執行期溫度超標時監看程序寫 STOP 並只訊號自己登記的 pid、EXIT trap 清理 |
| `ca3-dryrun/` | `device-packs/dp-ca3-run.sh` 的雲端乾跑（上游 PRoot 代替 fast9，`dryrun-runner.diff` 是唯一改動：拿掉 fast9 雜湊檢查）；`red-controls.txt` 為四個應紅對照。n=2、200 檔，**只證明流程可用，計時不得引用** |
