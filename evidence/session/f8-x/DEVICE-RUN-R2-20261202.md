# F8-X 手機第二輪總表（2026-12-01 深夜～12-02，依 `13-DEVICE-RUNBOOK.md` §5）

執行者：Claude Opus 5.5（手機本機會話）。任務包取自 main `7a9bdea`；啟動器取 PR #78 版。每一項開跑前都經使用者確認，紀錄在各 job 的 `RUN-NOTE.txt`。**這些是實驗判決，不是部署授權**；現役沒有任何變動，每包前後都核對過 Stable `:1` 與現役雜湊。

| 序 | 項目 | 結果 | 目錄 |
|---|---|---|---|
| 1 | DP-CA1B 新 attempt | **A4 = `GO`**：v2 p50 38.43 ms，是 v1 的 0.16 倍；stop 數是 v1 的 0.015 倍；語意全部 PASS；daemon 0 死亡。A2、A3 在效能模式開著時因溫度中止，判 INVALID。首輪 `NOT_GO` 保留，成因已更正 | `dp-ca1b-r2-20261201/` |
| 2 | DP-EXITKILL v4 | **沒有跑**：現役 zip 與標籤 `v5.1.107.92` 的整棵原始碼樹相同，依手冊的替代做法，首輪的 `D4 PASS` 直接適用 | `exitkill-zip-vs-tag-20261201/` |
| 3 | DP-GITCFG v2 | Bash 工具發出的 `add`／`commit` 沒有帶 `GIT_CONFIG_NOSYSTEM` → system 層對這類寫入可用；桌面版自己的唯讀 git 帶 `NOSYSTEM=1` | `dp-gitcfg-r2-20261202/` |
| 4 | DP-00 ADB `getprop` | `hypervisor.version=gunyah`、`protected_vm.supported=true`，沒有非受保護 VM | `dp-00-adb-20261201/` |

## 待使用者或任務包設計者決定

- **`f8x-guard.sh` 的 CPU 溫度規則**：效能模式開著時，突發負載會讓熱點感測器瞬間衝到 87–93 °C，有沒有散熱都一樣，所以單一樣本 ≥ 85 °C 就中止的規則會讓計時包判 INVALID（A2、A3）。關掉效能模式後峰值約 52 °C，A4 完整跑完。要不要改規則，或把「關閉效能模式」寫進任務包的前置條件，由任務包設計者與使用者決定（`dp-ca1b-r2-20261201/BURST-CONDITIONS.md`）。
- **D1 部署**：v2（`f8d4` relay＋`f8c3`）實驗判 `GO`；換掉現役 `f8-offload` 需要使用者另行授權，原生 daemon 的殘餘記憶體安全風險也要在部署時重新表態。
- 部署提案 A（只有補丁 15）的前提已經滿足（`D4 PASS` 適用於現役來源）；部署仍需另行授權。
- 部署提案 B（`core.createObject=rename`）：system 層對 Bash 工具的寫入可用，但 DP-CA3 是 `D2 INCONCLUSIVE`。
