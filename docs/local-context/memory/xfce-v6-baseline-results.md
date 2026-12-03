---
name: xfce-v6-baseline-results
description: XFCE-V6-BASELINE-01 兩部分都已判定（2026-09-25）：A 日常卡頓 REMAINS（主要剩 fstatat 停頓），B GT 對 C 分不開；8.4 GB raw-logcat 待使用者同意壓縮
metadata:
  node_type: memory
  type: project
  originSessionId: 15593d4c-0bff-4617-8ec3-20c0b027bf16
  modified: 2026-09-25T09:48:00.226Z
---

2026-09-25 XFCE-V6-BASELINE-01 兩部分都 `JUDGED`（凍結文件 §10／§11；PR waydefu/GPU#30、#31 疊在 #30 上）。

- **Part A（日常 `:1`，Stable 無 Gate A）**：A0 `CONTROL_REPRODUCES`（stock E=148）、A1 `DAILY_STUTTER_REMAINS`（v6 E=48、14；門檻 37）、
  A2 `X_SERVER_STALLS_PRESENT`（v6-1 S3=1）。X 往返卡頓 S2 57→1/1 幾乎消失；**剩下的是 fstatat >100 ms（S1 47／13）**，
  getppid p99 6 µs → 不是整機滿載，原因未量。
- **Part B（實驗 `:3`，f592241）**：B1 `GT_NO_TAIL_STALLS`、B2 p50／p99 `NO_SEPARATION`、B3 `NO_SEPARATION`（X3 核 GT 0.625–0.645 vs C 0.495–0.631，差一點分開）。
  §5.4 三種事先讀法都不適用。G0 尖峰在 v6 下仍在（6 次 >100 ms，max 449 ms）。
- raw-logcat 8 份已 gzip（使用者同意、解壓雜湊驗過、POST-CAPTURE-CHANGES.md 留痕；PR #31），磁碟 89%。
- 使用者 09-25 決定兩條都做：A 追蹤器分流（[[tracer-shard-v7]]）、B EXA（先剖析 X3）。

**Why:** 兩部分的結果決定主線 #2 往哪走；判決已凍結，不重判。
**How to apply:** 談 XFCE 卡頓或 GPU 2D 值不值得時先引用這裡；見 [[xfce-v6-part-a-runbook]]、[[mainline-priority-20260925]]、[[gpu-path-slower-than-cpu]]。
