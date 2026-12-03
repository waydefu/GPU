---
name: perf-baseline-20261027
description: 2026-10-27 這台的效能基線：CPU 8 核都能用、主要拖慢是路徑類 syscall（stat 46us）與網路、RAM 可用 4.3G／swap 6.9G、磁碟 95%
metadata:
  node_type: memory
  type: project
  originSessionId: 53a21e3f-bf86-4800-9f83-db97c7f1bf5a
  modified: 2026-10-26T18:28:45.062Z
---

2026-10-27 02:2x 現場量（腳本 perf_eval.py，當時機器約 1 核忙、Hermes 在背景裝 Node 套件，略有污染）：

- CPU：單核 openssl sha256 1.73 GB/s；4 行程 ×3.92、8 行程 ×7.11 → 8 核擴展正常。純 Python sha256 鏈 1.9M/s。
- **PRoot 開銷在路徑類 syscall**：`getppid` 0.32 µs（seccomp 放行、近原生），`stat` 46 µs/次（被追蹤器攔），2000 個小檔建立 3.3k/s。→ git／npm／uv 這類 metadata 密集工作最慢（Hermes 的 Node 安裝 30+ 分鐘就是例子）。spawn `/bin/true` 2.8 ms、`node -e 0` 46 ms。追蹤器 proot-fast8 當時 0.28 核（上限 1.0），分流後尚有餘裕。
- 記憶體：RAM 14.7G，可用 4.3G（30%），swap 6.9/16G；最大是 claude-desktop 1.0G、背景 Chromium（hermes-chrome）0.9G。memcpy 量到 1.6 GiB/s，但這測法含新配置頁面，是**下限**，不可當硬體上限。
- 磁碟：循序寫+fsync 976 MiB/s；**空間 95%（剩 26G）**，f8-doctor 因此 FAIL。我這輪新增約 3G（兩個 apt 套件、Hermes 備份 268MB、uv 快取 640MB、Hermes installs 1.3G）。
- 網路：GitHub 單次請求 5–7 s、git 傳輸 50–300 KB/s，是目前升級最大的實際拖累。
- GPU：f8-doctor 看得到 Adreno 840。f8-doctor 其餘 18 項 PASS。

**Why:** 之後要判斷「變快／變慢」需要同一台機器同一天的基準；`/proc/stat`、`ps` 的 %CPU 在 PRoot 不可信（nan／生命週期平均），要用各行程 `/proc/<pid>/stat` 的 ticks 取樣。
**How to apply:** 重量時先看有無背景工作（Hermes finish-update、apt）；與 [[tracer-shard-v7]]、[[proot-tracer-saturation]] 對照；磁碟要清先問使用者。
