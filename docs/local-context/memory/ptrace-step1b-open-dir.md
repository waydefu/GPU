---
name: ptrace-step1b-open-dir
description: 12-01 晚快速通道第 2、3 刀：唯讀開檔／自寫 DIR／fstat／結尾斜線＋補丁 14（loader 先佔 trampoline 頁）；git status 9.5×、grep 7.5×；Node 卡在 .l2s
metadata:
  node_type: memory
  type: project
  originSessionId: ffccdc86-97af-48dc-a2d4-c8469e5616ef
  modified: 2026-12-01T01:37:23.513Z
---

2026-12-01 晚，接續 [[ptrace-step1-fastpath]]（同一建置目錄 `~/build/proot-fastpath/`、分支 `feat/fastpath-20261201`），使用者要求驗證無誤就推上 GitHub（開 PR，不合併）並更新踩坑日誌。

- 範圍：唯讀 open／openat／fortify、`fopen` "r"、整組 DIR 函式自寫（glibc opendir 內部 `__open_nocancel`＋內部 fstat 攔不到）、fstat（`.l2s`／symlink／" (deleted)"／widened 交回）、`resolve()` 處理結尾斜線（git 開 "dir/"）。
- 補丁 14：PRoot loader 在程式碼執行前就映射 trampoline 頁 `0x28f8f00000`（Electron 的 PartitionAlloc 偶爾先佔，主程序 gate=3、整個瀏覽器沒加速）；函式庫遇 EEXIST 讀回比對＋自己 mprotect RX。
- 效能（3 次中位數，負載中）：git status 747→79 ms（9.5×）、走訪 7.5×、git grep 7.5×、python 1.5×、node 1.1×。

**Why:** 第 1 步只攔 stat，剩下的時間多半是開檔與讀目錄；fable 判定沒有比擴大 LD_PRELOAD 更好的路線（SIGSYS 模擬器要重寫 PRoot、USER_NOTIF 每次 36 µs 無收益、user ns 是 EINVAL）。
**How to apply:**
- 紅色對照每次回歸開頭都要從當下原始碼重編（舊 .so 在補丁 14 後全部變「不紅」）。
- 偶發問題要做成必定觸發的測試，並在統計裡記錄 `gate=`。
- 下一刀：ENOENT 自己答（git 的 `.gitattributes`／`.gitignore` 探測、python import），然後是 `.l2s`（Node）。
- 細節：`docs/PITFALLS-LOG.md` 12-01 晚 P1–P9。

**第 3 刀（ENOENT 自答，同晚）**：`missing()` 三條件（不是 bind 上層、父目錄 readlink 相符、葉名 nofollow 也不存在）才回 ENOENT，含 `O_NOFOLLOW` 開檔（git 探 `.gitattributes`）。同輪交錯量：`git grep` 4.1→7.6×、`git status` 6.2→8.8×、node 1.10→1.33×。報告 `PTRACE-HOTPATH-STEP1C-20261201.md`（已發布的 STEP1 不能改）。PRoot glue 平常是 rootfs 內佔位目錄，要唯讀上層（`/fpro`，留著當 fixture）才逼得出臨時 glue。下一刀：pnpm 連結＋`.l2s`（Node）。
