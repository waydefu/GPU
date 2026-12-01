# F8-X 手機第二輪總表（2026-12-01 深夜～12-02，依 `13-DEVICE-RUNBOOK.md` §5）

執行者：Claude Opus 5.5（手機本機會話）。任務包取自 main `7a9bdea`；啟動器取 PR #78 版。每一項開跑前都經使用者確認，紀錄在各 job 的 `RUN-NOTE.txt`。**這些是實驗判決，不是部署授權**；現役沒有任何變動，每包前後都核對過 Stable `:1` 與現役雜湊。

| 序 | 項目 | 結果 | 目錄 |
|---|---|---|---|
| 1 | DP-CA1B 新 attempt | A2、A3 都因溫度中止判 **INVALID**，第二輪沒有判決，首輪的 `NOT_GO` 保留。A2 已完成的語意資料（診斷用）：v2 兩項 pipe 都 PASS | `dp-ca1b-r2-20261201/` |
| 2 | DP-EXITKILL v4 | **沒有跑**：現役 zip 與標籤 `v5.1.107.92` 的整棵原始碼樹相同，依手冊的替代做法，首輪的 `D4 PASS` 直接適用 | `exitkill-zip-vs-tag-20261201/` |
| 3 | DP-GITCFG v2 | Bash 工具發出的 `add`／`commit` 沒有帶 `GIT_CONFIG_NOSYSTEM` → system 層對這類寫入可用；桌面版自己的唯讀 git 帶 `NOSYSTEM=1` | `dp-gitcfg-r2-20261202/` |
| 4 | DP-00 ADB `getprop` | `hypervisor.version=gunyah`、`protected_vm.supported=true`，沒有非受保護 VM | `dp-00-adb-20261201/` |

## 待使用者或任務包設計者決定

- **`f8x-guard.sh` 的 CPU 溫度規則**：目前取所有 CPU zone 的最大值，單一樣本 ≥ 85 °C 就中止。在這支手機上，即使整機很涼（開跑前 30 °C），負載一突增，熱點感測器就會瞬間衝到 86–90 °C，三次中止都是這樣。DP-CA1B 要拿到判決，需要新版規則（例如連續 N 個樣本，或改看中位數）、新的 FREEZE 與新的授權。
- 部署提案 A（只有補丁 15）的前提已經滿足（`D4 PASS` 適用於現役來源）；部署仍需另行授權。
- 部署提案 B（`core.createObject=rename`）：system 層對 Bash 工具的寫入可用，但 DP-CA3 是 `D2 INCONCLUSIVE`。
