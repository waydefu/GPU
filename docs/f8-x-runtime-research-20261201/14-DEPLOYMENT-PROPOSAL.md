# F8-X 部署提案（2026-12-01，手機首輪之後）

> **這是提案，不是授權，也沒有執行。** 每一項都需要使用者**明確授權**，並由手機上的會話依 `AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation` 執行。依據：[`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) §7.1（手機結果）、[`evidence/session/f8-x/DEVICE-RUN-20261201.md`](../../evidence/session/f8-x/DEVICE-RUN-20261201.md)、[`rounds/OPUS-POST-VERDICT.md`](rounds/OPUS-POST-VERDICT.md) P7–P8。

## 使用者已做的決定（2026-12-01，同意 Opus 的建議）

| 層 | 決定 |
|---|---|
| D3 同核 | **不再追**。手機先導統計力不足（σ 0.228，需 50 輪約 2 小時，取樣器擾動 0.216），D3 維持預設關閉 |
| D1 派送（v2） | 走路線 (a)：`f8d5` 照抄呼叫端的 SIGPIPE 處置，以新 attempt 重跑 DP-CA1B，只驗語意；SIGPIPE 洩漏另案處理（下方提案 A） |
| 任務包工具缺陷 1–5 | 修進 `device-packs/`（v2；EXITKILL 包另升 v3） |
| 其餘 | 照下方提案，部署另行授權 |

## 提案 A：PRoot 補丁 15（EXITKILL）＋ 16（SIGPIPE 重設）

- **內容**：在現役 `fast9+09c` 補丁序列後加上 [`15-f8x-exitkill.patch`](device-packs/15-f8x-exitkill.patch) 與 [`16-f8x-sigpipe-reset.patch`](device-packs/16-f8x-sigpipe-reset.patch)。16 是上游 termux/proot `6c8b9ad` 的 `src/` 部分；git 標籤 `v5.1.107.92` 已經有它，但現役用的 zip 沒有（P7）。
- **好處**：
  - tracer 被 SIGKILL 時，tracee 一起結束，不會留下空轉吃 CPU 的孤兒（BS-23）。
  - guest 恢復正常 Linux 的 SIGPIPE 行為，`yes | head -1` 這類管線不再印出 `Broken pipe`。
- **風險**：
  - 16 改變所有 guest 程式的 SIGPIPE 行為：原本對已關閉管道寫入會收到 EPIPE 並繼續，之後會被 SIGPIPE 靜默結束，這是一般 Linux 的行為。依賴「忽略 SIGPIPE」又沒自己設定的程式會受影響（預期很少；需要的程式通常自己設）。
  - 15 讓 tracer 異常死亡時，常駐的 guest 程序一起結束（Fable 裁決 §2.8 判為較安全的失敗方式）。
- **前提（尚未滿足）**：手機上以 `dp-exitkill-run.sh` **v3**（由現役 zip 建置）判 `D4 PASS` 且 `S16 PASS`。首輪的 `D4 PASS` 用的是 git 標籤來源，不能直接當作部署依據（P7）。
- **步驟（授權後）**：
  1. 在 `core-src/f8-proot-fast/deploy/deploy-proot-candidate.sh` 的 `PATCHES` 加 15、16，先以文件／程式 PR 提交審閱。
  2. `--dry-run`：只建 staging，跑 `fast9_regress` 與 `claude-desktop` 非 SIGTRAP 冒煙。
  3. 正式換版（`out8/`）。
  4. 觀察一段時間。
- **回退**：`deploy/rollback-to-fast8.sh`，或還原換版前的 `out8/` 備份；雜湊回到 `4a6bc677…`。
- **需要的授權**：dry-run 本身不改現役，但會建置與執行實驗程式；換版是現役變更，**兩者分別授權**。

## 提案 B：git `core.createObject=rename`（D2）

- **內容**：在 guest rootfs 的 system 層設定（`/etc/gitconfig`）加 `core.createObject = rename`，不寫任何 repo 的 `.git`。
- **依據（手機首輪）**：
  - rename 不再產生 `.l2s`，`git fsck` 乾淨。
  - 速度 1.178 倍；但原生對照也是 1.202 倍，所以速度差主要不是 PRoot 造成的。
  - 判決落在灰區 `INCONCLUSIVE`：不採納也不淘汰。
  - 實際的 add／commit 沒有帶 `GIT_CONFIG_NOSYSTEM`，guest 目前也沒有 `/etc/gitconfig`。DP-GITCFG 本身因工具缺陷判 `null`，v2 已修。
- **建議**：理由是機制，不是速度。新物件不再產生 `.l2s`，所以原生側工具看到的 repo 不會壞，而且速度不比 link 慢，一行就能回退。若要更穩，可先在手機以 DP-GITCFG v2 確認 Claude 的 add／commit 確實會讀 system 層。
- **已知限制**：失去 `link()` 的「不覆寫既有物件」檢查（內容定址，風險極低）；既有的 `.l2s` 物件原樣保留；F13–F15 不動。
- **回退**：刪除那一行（`git config --system --unset core.createObject`）。
- **需要的授權**：寫入 guest rootfs 的 `/etc/gitconfig` 是現役環境變更，需授權。

## 不提案部署的項目

| 層 | 原因 | 下一步 |
|---|---|---|
| D1 v2 原生派送（`f8d5`） | DP-CA1B 首輪 `NOT_GO`（僅 SIGPIPE 語意）；效能遠過門檻（p50 0.199×、stop 0.015×） | 手機以新 attempt 重跑 DP-CA1B（`f8d5`）；GO 之後還要補 ET-03 剩下的硬化（`/proc/<T>/exe` 允許清單、發行建置旗標），再談部署 |
| D3 同核 | 使用者決定不追 | 無 |
| DP-00 ADB `getprop` | 無線偵錯關閉 | 使用者開啟無線偵錯後補跑（唯讀） |
