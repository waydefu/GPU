---
name: evidence-logs-zstd
description: 2026-09-27 起 GPU 證據裡 ≥1 MiB 的 txt/log（raw logcat 等 275 個）都是 .zst；讀用 zstdcat，清單在 evidence/COMPRESSED-LOGS-20260927.tsv
metadata:
  type: project
---
2026-09-27 使用者要求整理 F8 空間，同意把 `evidence/` 底下 ≥1 MiB、24 小時內沒改過的 `*.txt`／`*.log` 做無損 zstd 壓縮：
275 個檔案，10348 MiB → 312 MiB。每個都先解壓驗 sha256 才刪原檔，0 個失敗。
因此像 `raw-logcat.txt`、`logcat-follow.txt`、`x3-launcher.raw.log` 這類檔名，現在實際是 `<名稱>.zst`。

**Why:** raw logcat 從來不推 GitHub，本機是唯一的一份，只能壓縮、不能刪；frozen 證據只換儲存格式，內容不變。
**How to apply:**
- 找不到舊 attempt 的 log 時，先找同名的 `.zst`。讀用 `zstdcat`；要還原用 `zstd -d`（還原後 sha256sums.txt 才驗得過）。
- 清單（路徑、原始大小、原始 sha256）在 `evidence/COMPRESSED-LOGS-20260927.tsv`，說明在同目錄的 `.md`。
- 之後新產生的大 log 不會自動壓縮。需要時可以重跑 `evidence/COMPRESSED-LOGS-20260927.zlogs.sh <dir> <manifest>`（要在 Termux 那側跑）。
相關：[[latest-handoff]]、[[gpu-repo-pr-pitfalls]]。
