# F8-X 部署提案（2026-12-01，手機首輪之後）

> **這是提案，不是授權，也沒有執行。** 每一項都需要使用者**明確授權**，並由手機上的會話依 `AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation` 執行。依據：[`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) §7.1（手機結果）、[`evidence/session/f8-x/DEVICE-RUN-20261201.md`](../../evidence/session/f8-x/DEVICE-RUN-20261201.md)、[`rounds/OPUS-POST-VERDICT.md`](rounds/OPUS-POST-VERDICT.md) P10–P11。

> **修訂（2026-12-01，PR #77 手機審閱後）**：P7、P8 撤回。現役 zip 本來就有 SIGPIPE 重設，補丁 16 撤回，提案 A 只剩補丁 15。D1 的做法也改了，見下表。

## 使用者已做的決定（2026-12-01，同意 Opus 的建議）

| 層 | 決定 |
|---|---|
| D3 同核 | **不再追**。手機先導統計力不足（σ 0.228，需 50 輪約 2 小時，取樣器擾動 0.216），D3 維持預設關閉 |
| D1 派送（v2） | 原決定：走路線 (a)，用 `f8d5` 以新 attempt 重跑 DP-CA1B。**已更正**：`f8d5` 撤回，差異來自測試環境阻擋 SIGPIPE；新 attempt 維持 `f8d4`，改用 `launch.template.sh` v3。做法變了，開跑前需使用者重新確認 |
| 任務包工具缺陷 1–5 | 修進 `device-packs/`（v2；EXITKILL 包現為 v4，啟動器為 v3） |
| 其餘 | 照下方提案，部署另行授權 |

## 提案 A：PRoot 補丁 15（EXITKILL）

- **內容**：在現役 `fast9+09c` 補丁序列後加上 [`15-f8x-exitkill.patch`](device-packs/15-f8x-exitkill.patch)。
- **好處**：tracer 被 SIGKILL 時，tracee 一起結束，不會留下空轉吃 CPU 的孤兒（BS-23）。
- **風險**：tracer 異常死亡時，常駐的 guest 程序會一起結束。Fable 裁決 §2.8 判這是較安全的失敗方式。
- **撤回的部分**：原提案的補丁 16（SIGPIPE 重設）撤回。現役 zip 本來就有這項重設（上游 `6c8b9ad`）。`deploy-proot-candidate.sh:117` 用 `patch --batch`，遇到已套用的補丁會自動反向套用，加進 `PATCHES` 反而會**靜默移除**現役的重設（P10）。
- **附帶建議**：部署腳本的 `patch` 加上 `--forward`，讓「已套用」直接報錯，不會被反向套用。這是 `core-src/` 的變更，要走自己的 PR 審閱。
- **前提（擇一，尚未滿足）**：
  1. 手機以 `dp-exitkill-run.sh` **v4**（由現役 zip 建置、`--forward`、只有補丁 15）判 `D4 PASS`；或
  2. 比對現役 zip 與 git 標籤 `v5.1.107.92` 的整棵原始碼樹完全相同（例如兩邊各自算出所有檔案的 sha256 清單再比對；`event.c` 已確認相同）。若相同，首輪以標籤建置的 `D4 PASS` 就直接適用。
- **步驟（授權後）**：
  1. 在 `core-src/f8-proot-fast/deploy/deploy-proot-candidate.sh` 的 `PATCHES` 加 15（建議同時加 `--forward`），先以程式 PR 提交審閱。
  2. `--dry-run`：只建 staging，跑 `fast9_regress` 與 `claude-desktop` 非 SIGTRAP 冒煙。
  3. 正式換版（`out8/`）。
  4. 觀察一段時間。
- **回退**：`deploy/rollback-to-fast8.sh`，或還原換版前的 `out8/` 備份；雜湊回到 `4a6bc677…`。
- **需要的授權**：dry-run 本身不改現役，但會建置與執行實驗程式；換版是現役變更。**兩者分別授權。**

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
| D1 v2 原生派送（**B2：Rust `f8d7`**＋client `f8c4`；2026-12-02 使用者同意 Fable 重新裁決） | 手機第二輪 DP-CA1B A4 判 `GO`（`f8d4`，p50 0.16×、stop 0.015×）。C 版 `f8d6` 不部署，只當差分對照。`f8d7` 的雲端閘門 G1–G6 PASS（`cloud-lab-20261202c-rust-b2/`） | 還差：<br>①手機 G0、G2、G6（`build-f8d7.sh` 7／7、佈局比對）；<br>②G7：DP-CA1B 新 attempt（`V2_DAEMON=f8d7`；`f8d4` 的 GO 不轉移）；<br>③**部署設計**：見 [`16-D1-DEPLOYMENT-DESIGN.md`](16-D1-DEPLOYMENT-DESIGN.md)（2026-12-02；①② 已完成：PR #84、#85）；<br>④殘餘風險表態；<br>⑤部署授權 |
| D3 同核 | 使用者決定不追 | 無 |
| 執行環境 chroot-ng（fake-chroot-ng） | 研究中（DP-FCNG）；與 D1 互補，不互相取代。若日後採用，D1 的身分與啟動介面要配合重設計（目前以 ptrace tracer 為前提） | 手機依交接文件跑 DP-FCNG；判決只是研究結果 |
| DP-00 ADB `getprop` | 無線偵錯關閉 | 使用者開啟無線偵錯後補跑（唯讀） |
