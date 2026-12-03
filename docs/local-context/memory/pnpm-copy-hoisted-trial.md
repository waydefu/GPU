---
name: pnpm-copy-hoisted-trial
description: 12-01 試驗：pnpm 改 packageImportMethod=copy＋nodeLinker=hoisted 讓 node_modules 沒有 .l2s／連結；Node 載入 582→127 ms，單元測試與 isolated 完全相同；已套用 copy 一半
metadata:
  type: project
---

2026-12-01 晚，取代「快速通道 `.l2s` 刀」的較優解（報告 `evidence/session/proot/FPNM-PNPM-LAYOUT-TRIAL-20261201.md`）。

- 在暫存 clone 試驗，clinic 本身沒動：Node 載入 eslint＋firebase-admin 從 582 ms（現況）降到 127 ms（新配置＋快速通道）。`tsc`、`eslint` 以計算為主，沒差。
- A/B（兩份都用 copy，只差 isolated／hoisted）：`test:unit` 6411 項，兩邊都是相同的 44 項失敗（全是 `pwsh` 沒裝），hoisted 沒有多出任何失敗。

**Why:** pnpm 的硬連結在 PRoot 裡被 link2symlink 模擬成 `.l2s`，加上 isolated 的目錄連結，Node 讀每個套件檔都要繞路，快速通道也只能交回 PRoot。
**How to apply:**
- pnpm 11 要寫在 `pnpm-workspace.yaml` 或全域設定，`.npmrc` 無效。
- 建議只在這台手機設全域（不改 clinic repo、不影響 CI），然後重裝 clinic 的 `node_modules`，再跑 `verify`／`test:unit`；是否套用由使用者決定。
- 相關：[[ptrace-step1b-open-dir]]、[[proot-l2s-hides-links]]。

**12-01 晚套用**：全域 `packageImportMethod: copy` 已設（`~/.config/pnpm/config.yaml`），clinic 已重裝（舊 node_modules 備份在 `/root/clinic-nm-backup-20261201/`），test:unit 只有 pwsh 44 項失敗、verify 16 項全過；Node 載入的攔截 2018→832。`nodeLinker` 全域設不了，hoisted 要改 clinic 的 `pnpm-workspace.yaml`（待使用者決定）。

**hoisted PR 沒開（12-01 晚）**：改 hoisted 後 clinic 容器的 `pnpm deploy --prod --legacy` 不讀 lockfile、正式版本偏離（@fastify/error 4.2.0→4.3.0 等），會繞過供應鏈稽核 → 不開 PR，worktree／分支已刪。替代：維持 copy-only，或 Dockerfile 強制 isolated，或改新版 deploy；都要走 clinic 的 Planned 流程。
