# 熱路徑去 ptrace｜第 0 步：PRoot 對原生的上限量測（2026-12-01）

> 非凍結量測、只讀不改：沒有動現役 `proot-fast8`、分流或任何設定。原始資料與腳本在 [`ptrace-step0-20261201/`](ptrace-step0-20261201/)（`sha256sums.txt`）。

## 問題
「把路徑類 syscall 改在程式內處理、不經 ptrace」最多能拿回多少？先量同一件工作在 PRoot 與原生的差距，當作上限。

## 方法
- **同一個執行檔、同一批檔案，兩邊唯一的差別是 ptrace**：兩邊都跑 Termux（bionic）的 `git 2.55`、`python 3.14`、`bash`。
  - Ubuntu 的 glibc 程式不能拿來比：經 Ubuntu `ld.so` 在原生端啟動，連 `true` 都被 Android app seccomp 以 SIGSYS 殺掉（rc −31）；`GLIBC_TUNABLES=glibc.pthread.rseq=0` 也一樣。這就是「原生 glibc」路線（試算表 Hybrid 3.0）要改 glibc 的原因。
- PRoot 端：這個會話的 Bash（f8-offload，自己一條沒人爭用的 tracer）＝ PRoot 的最佳情況。原生端：`termux-bg-run` 經 TermuxService 執行，兩邊都在 `/foreground` cpuset、CPU 0–7。
- 每項先暖一次，再量 5 次取中位數；PRoot／原生交替兩輪（00:38:56–00:40:29）。每次都記輸出的 SHA-256 前 12 碼：**所有輪次、兩種模式完全一致**，rc 全為 0。
- 檔案：`/root/projects/waydefu-GPU`（8.7k 個已追蹤檔）；`git` 加 `-c core.checkStat=minimal`（PRoot 的假 root uid 與原生 uid 不同）、`GIT_OPTIONAL_LOCKS=0`。
- 干擾：量測時使用者同時在 clinic 工作（原生第 2 輪 spawn 偏慢即為此類雜訊）。

## 結果（中位數，ms；第 1 輪／第 2 輪）

| 工作 | 類型 | PRoot | 原生 | 倍數 |
|---|---|---|---|---|
| `git status --porcelain` | 路徑（lstat 每個檔） | 513.9／489.8 | 26.8／25.1 | **19.3×** |
| `git grep -c -I proot` | 路徑＋讀檔 | 774.0／762.2 | 72.1／69.9 | **10.8×** |
| 走訪 8.7k 檔＋逐一 `lstat`（python） | 路徑 | 793.0／1000.0 | 83.0／96.8 | **10.0×** |
| `python3 -c "import asyncio, ssl, …"` | 啟動＋模組搜尋 | 242.1／309.7 | 97.3／156.9 | 2.2× |
| 50 次 `bash` 迴圈執行 `true` | 程序建立 | 1808.2／1806.2 | 395.6／627.6 | 3.5× |
| `git log -200 --stat` | CPU（解壓、比對） | 506.6／409.7 | 292.0／292.8 | 1.6× |

只有 PRoot 端的參考（Ubuntu glibc 程式，日常 agent 實際跑的）：`python3.12` 同樣 import 172.6／183.4；50 次 spawn 354.7／329.2；`node` 載入 eslint＋firebase-admin 660.9／652.0；Ubuntu `git status` 517.3／437.7。
- 換算：PRoot 每個檔的 `lstat` 約 55 µs，原生約 3 µs（git status：(500−26) ms／8.7k）。
- spawn 與 python import 的 Termux 數字含 bionic linker 在 PRoot 下的額外成本；Ubuntu 程式在 PRoot 下的 spawn（約 6.8 ms／次）其實不比原生 bionic（約 8–12 ms／次）慢，所以**程序建立不是重點**。

## 判讀
- **路徑／中繼資料密集的工作差 10–19 倍**：`git status`、檔案搜尋、走訪目錄、`git grep`——正是 agent 日常（Claude 的搜尋、git 簿記、Node 模組解析、測試框架掃檔）。達到「超過 2 倍進第 1 步」的門檻，而且遠超過。
- **CPU 運算型只差 1.6 倍**：去 ptrace 對編譯、壓縮、模型推理這類幫助有限。
- 這是上限：程式內處理仍要做路徑轉換，拿不回全部；而日常 tracer 有爭用，實際 PRoot 端會比這裡更慢。
- 與 Stage 7.3 hybrid2 的方向一致（tree_scan 5.74×、text_search 2.52×，含 relay 開銷）。

## 裁決
`GO` 第 1 步（隔離原型），範圍只限路徑類 syscall（`newfstatat`／`statx`／`faccessat`／`openat`／`readlinkat`／`getdents64` 等），其餘照走 PRoot。`node` 與 Ubuntu glibc 程式沒有原生對照（原生端沒有 node；glibc 被 seccomp 擋），第 1 步要直接在 PRoot 內做 A/B。
