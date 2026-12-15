---
paths:
  - 'evidence/session/gate-a-a1/**'
  - 'evidence/session/gl/**'
  - 'docs/GPU-*.md'
  - 'TEST-MATRIX.md'
---

# GPU／顯示實驗（Gate A、主線 #3）：碰到才需要的規則

> 2026-12-15 自 `AGENTS.md` 搬來，內容照原文（「子代理同受全部 redlines」一條留在 `AGENTS.md`，這裡不重複）。GPU 兩條線已結案（重開條件在 `AGENTS.md`），日常的代理系統工作用不到這些，所以不再每次載入。
> Claude Code 只在碰到上列路徑時載入本檔；其他客戶端，以及在原始碼樹（`/root/projects/GPU加速/src/…`）工作的會話，動 GPU、顯示或 Termux:X11 之前先讀本檔。
> 紅線本身仍在 `AGENTS.md`，任何工作都適用；本檔只是細節。

## ART JIT 偶發當機（0x4800xxxx / dalvik-jit 類）

- 特徵：faulting PC 落在 `[anon_shmem:dalvik-jit-code-cache]`（`0x4800xxxx`）、`SIGSEGV`／`SEGV_MAPERR`／`si_addr=0x0`、`Uraw 60` 含 `undleMonitorStub`、`libXlorie.so` 內只看得到 `p2a3CrashHandler`。完整簽名見 `mem:global/art-jit-crash-triage`（`/root/.serena/memories/global/art-jit-crash-triage.md`）。
- 定性：Termux:X11 以 `app_process64` 起 ART 時的 Android 16／HyperOS JIT 系統級競態，**不是** `libXlorie.so` 或 Gate A DDX／renderer／socket pump 的問題；**嚴禁**為它改 C/C++ 核心（socket pump、waiter、DDX）。
- 處置：低階代理只回最小特徵包（maps 對齊、PC/Uraw、Build ID、logcat），不判定「軟體 bug」。高階代理標 `OBSERVED`，經授權才做一次有界重跑；重跑 PASS 判 `NON-REPRODUCED / ROOT CAUSE NOT PROVEN`。任何未授權的啟動當機先停後續 R3/R4，不得 silent-retry。

## 子代理分工（GPU／Gate A 研究）

- 通用規則（管道、模型、並行上限、記憶體門檻、Hermes 指令格式與 `--source tool`、writer 隔離、session 與回報格式）以全域規則與 `mem:global/dispatch-roster`、`mem:global/hermes-luna-subagent-sop` 為準，本檔不重述。
- 分工：Luna（`gpt-6-luna-900k --reasoning max`）做 Serena 符號導航、call/reference tracing、局部 source、git 溯源、build/log/benchmark 整理、文件比對、低風險 static audit；Sol 只保留 Gate A／Gate D 架構裁決、AHB／EGLImage byte contract、ownership／fence semantics、跨 thread lifecycle、高風險 root cause 與最終決策，並親自複核影響 invariant 的 decisive source。
- Serena project 用既有名稱 `gpu-f8-ahb`；source 研究先用 `find_symbol`／`find_referencing_symbols`／`get_symbols_overview`，不先全文讀大型 source 或全 repo grep。
