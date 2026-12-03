---
name: serena-gitignore-walk-loads-tracer
description: Serena 啟動時走遍整個 GPU加速 樹找 .gitignore（6–8 分鐘、追蹤器 0.75 核）；2026-09-23 已關閉
metadata:
  type: project
---

Serena 的 `ignore_all_files_in_gitignore: true` 會讓 `GitignoreParser` 從專案根目錄 scandir 整棵樹，
**不理會 project.yml 的 `ignored_paths`**（src/evidence 照走）。GPU加速 根目錄底下有 15 個 xserver worktree
加上龐大的 evidence 樹：09-23 實測每次 6 分 34 秒～8 分 11 秒，期間 PRoot 追蹤器 0.755 核
（掃描後 0.25–0.27 核）。兩個 session 同時開就疊兩份。19:30 那次整個 Termux 凍結前 8 分鐘，兩個 Serena 正同時在掃。

2026-09-23 已改 `/root/.serena/projects/GPU加速/project.yml` → `ignore_all_files_in_gitignore: false`
（備份 `.bak-20260923-gitignore-walk`；根目錄本來就沒有 .gitignore，ignored_paths 已涵蓋 src/evidence/logs/outputs）。

**Why:** 這是可證明的背景負載來源，每開一次 session 就會重來一次；它不是當機的已證明根因（手機端證據尚未取得）。
**How to apply:** 新增的 Serena 專案，如果根目錄底下有大型樹，也要關掉這個選項；驗證方式是看 `~/.serena/logs/<date>/mcp_*.txt`
裡的 "Gathering ignore spec ... completed in" 是否降到秒級。相關：[[proot-tracer-saturation]]
