---
name: proot-l2s-hides-links
description: "PRoot link2symlink 讓指向 `.l2s.*` 的符號連結對 lstat/realpath/islink 隱形（Termux home 下連 readlink 都 EINVAL）；只有 d_type 仍是 DT_LNK"
metadata:
  node_type: memory
  type: project
  originSessionId: 11cdf7d9-4df8-46d5-9e15-01cee23032bb
  modified: 2026-11-28T04:11:54.993Z
---

PRoot（proot-fast9，PROOT_L2S_DIR=<rootfs>/.l2s，全域）把硬連結做成 `名稱 → <l2s>/.l2s.<原名><NNNN> → <同名>.<count>` 兩跳鏈。PRoot 內：
- 目標檔名以 `.l2s.` 開頭的連結：`lstat` 可能 EPERM 或回報目標 → `os.path.islink` False、`realpath` 停在連結本身。
- Termux home 掛載下，「連結 → `.l2s.*` 符號連結 → 任意路徑」整條被當成硬連結隱藏：`readlink` EINVAL，所有存取都被替換到最終目標（無範圍檢查）；`/tmp` 下則 `readlink` 仍可見。
- 唯一可靠訊號：`scandir` 的 `is_symlink()`（d_type DT_LNK）與 d_ino ≠ lstat ino。
- 原生側（Termux，不在 PRoot）看得到原始連結；PRoot 寫的 git 物件在宿主側全是 l2s 符號連結。

2026-11-28 Stage 7.6 因此發現 F14/F15：Hybrid 2.0 PRoot 路由四個工具可讀到映射根目錄外（7.2 起就存在）。修補在 PR #55 `c583002`，日用試點尚未替換。

**Why:** 任何在 PRoot 內做路徑安全檢查的程式都會被騙；測試要在 Termux home 路徑下做，`/tmp` 會給出錯誤的安心結果。
**How to apply:** PRoot 內判斷連結用 readlink + d_type，遇到「d_type 是連結但 readlink 失敗」視為無法驗證的連結。相關 [[stage75-tiered-governance]]。
