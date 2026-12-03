---
name: ptrace-step0-20261201
description: 熱路徑去 ptrace 第 0 步（12-01）：同一 Termux 執行檔 PRoot 對原生，路徑類 10–19×、CPU 類 1.6×；Ubuntu glibc 原生被 seccomp SIGSYS 殺
metadata:
  type: project
---

2026-12-01 量測（報告 `evidence/session/proot/PTRACE-HOTPATH-STEP0-20261201.md`）：同一份 Termux bionic 程式、同一 repo（waydefu-GPU 8.7k 檔），PRoot（無爭用 shard）對原生（termux-bg-run）。git status 19×（每檔 lstat 約 55 µs 對 3 µs）、git grep 11×、走訪＋lstat 10×、python import 2.2×、spawn 3.5×（含 bionic linker 在 PRoot 的額外成本；Ubuntu 程式 spawn 不比原生慢）、git log --stat 1.6×。輸出摘要兩邊全同。

**Why:** 這是「熱路徑去 ptrace」值不值得做的上限；路徑類遠超 2× 門檻 → 第 1 步 GO。
**How to apply:** Ubuntu glibc 經 `ld.so` 原生跑連 `true` 都 SIGSYS（rc −31，rseq tunable 無效）→ 原生對照只能用 Termux 執行檔；Termux 沒有 node／rg。原生執行用 `termux-bg-run`（不收參數，要包一個 .sh）。腳本在 `/data/data/com.termux/files/home/f8-bench-ptrace0/`。相關：[[perf-baseline-20261027]]、[[avf-blocked-gunyah]]、[[research-sheet]]。
