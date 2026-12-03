# GPU 研究期記憶索引（已暫停的軌道，按需讀取）

Gate A 2D 加速、XFCE EXA、GL/VK present、X3 可行性、Electron GPU 等研究的記憶。2026-11-29 自 MEMORY.md 移出以減少每次載入；記憶檔本身未變。研究、回顧舊決策、碰到 Gate A／X3／EXA／GL 相關問題時先讀這份。

- [XFCE telemetry 洪水＋NOTEL-01 結果](xfce-runner-telemetry-firehose.md) — telemetry 吃 X3 +0.18 核；關掉後 GT 對 C 全 NO_SEPARATION（#33）；XFCE EXA 是否暫停待使用者定。
- [XFCE v6 基線結果](xfce-v6-baseline-results.md) — A：日常卡頓 REMAINS（剩 fstatat 停頓）；B：GT 對 C 分不開；logcat 已壓縮。
- [XFCE v6 Part A 執行手冊](xfce-v6-part-a-runbook.md) — 已結案 09-25：JUDGED，A1 DAILY_STUTTER_REMAINS（E stock 148 → v6 48/14），PR #30；不得再補跑。
- [主線順序](mainline-priority-20260925.md) — 09-26 使用者定：XFCE 2D GPU 加速（#2）暫停，改做 #3 DRI3＋AHB client；#1 日常卡頓已由分流解。
- [Master plan 版本權威](master-plan-version-authority.md) — 現行是 V2.3（R8 10/10、V2-P009 常設閘門）；V2.md 其實是 V2.1，別讀錯。
- [Gate A 只加速 PictOpOver](gatea-only-accelerates-pictopover.md) — 用別的 operator 會靜默走 CPU fallback；但「沒 event=5」有三個設計上正常的例外（C4／C5-full／C5-overflow）。
- [Gate A nonce/generation 生命週期](gatea-nonce-generation-lifetimes.md) — 兩半生命週期不同；renderer 比對的是自己 latch 的那份；stale READY 的 rebind 是 fatal 不是無聲。
- [DE_RESET 會殺掉 Gate A](de-reset-kills-gatea.md) — 最後一個 X client 離線就永久停用 Gate A，無 fatal 無 log；已用 -noreset 解決（D-01），不是 -terminate。
- [R9 觀測終結器只能觸發一次](r9-obs-terminal-one-shot.md) — lorieR8ObsEnd("r") 一個 process 一次；D-02 用另加 epoch record 繞過，別動原終結器。
- [R9 DESIGN FREEZE 完成](r9-design-freeze-complete.md) — 11 題全解；D-01/D-02 已定案；擋路的是 D-02 實作與新 artifact，不是 trace。
- [dc94485（已被取代）](r9-artifact-dc94485.md) — 2026-09-22 的產物；2026-09-23 被 bfb5769 取代，三代證據不得混判。
- [PR #10 檔案清單核對](pr10-scope-quick-check.md) — 2026-09-21 唯讀盤點 121 檔全文字無 binary，含唯一一個 Q8 灰區 evidence 檔。
- [Gate A 沒有可到達的 generation boundary](gatea-no-reachable-generation-boundary.md) — 每個 X process 只 bump 一次；x-bump-unterminal 是純防禦碼，COLD-2 因此不可構造。
- [R9 結案 2/2 PASS](r9-complete-2-of-2.md) — 只剩 F1/F2 兩格；fixture 換成不需 R8 extension 的 p_r9_boundary；dump/SIGTERM 三個陷阱。
- [產物 bfb5769（已被取代）](artifact-bfb5769-pga-gap1.md) — PGA-GAP-1 修補：p2a2 stamp 預設關；工具別再依賴 stamp。
- [X3 必須不被追蹤](x3-must-run-untraced.md) — PRoot 內起的 X 被 ptrace，效能量測無效；用 TermuxService 啟動。
- [現行產物 83d45a9](artifact-83d45a9-pga-gap3.md) — PGA-GAP-3 修補已裝；記憶體洩漏已修、mapping 殘差未解；舊 runner 綁 bfb5769。
- [GPU 路徑比 CPU 慢](gpu-path-slower-than-cpu.md) — OPLAT＋B.3＋XFCE 一致；V1 方向（預設送不送 GPU）要問使用者。
- [PRoot 追蹤器滿載](proot-tracer-saturation.md) — 09-23 卡頓主嫌（原版 ~1 核）；09-25 已解：v6 日常 0.007 核。
- [Serena gitignore 全樹掃描](serena-gitignore-walk-loads-tracer.md) — 每次開 session 讓追蹤器多吃 0.5 核、持續 6–8 分鐘；09-23 已關閉。
- [同步 EXA 延遲拆解](sync-exa-latency-decomposition.md) — 主因是 renderer 沒來拿工作（畫面迴圈），不是 GPU；最好情況仍慢於 CPU → 必須非同步。
- [PGA-GAP-4 BGRA 目的地](pga-gap4-bgra-destination.md) — depth 32 GPU 寫入回不到 AHB（renderer 不建 BGRA EGLImage）；d1c86dd 改走 CPU。
- [非同步 EXA 原型](async-exa-prototype.md) — 11b3b79 op 層過關；XFCE 無改善，尖峰來自小 pixmap 逐一升級（PGA-GAP-5），方向待使用者決定。
- [依尺寸分流 f592241](size-routing-f592241.md) — 使用者選分流；≤64×64 留 CPU，XFCE 尖峰消失，但 2D 桌面尚無 GPU 收益。
- [GL：Zink+Turnip 可行](gl-zink-turnip-feasible.md) — 預設 llvmpipe；關掉隱式 layer 後 Zink 走 Adreno 840；呈現路徑可能是 CPU 複製。
- [GL benchmark 結果與觸控作廢](bench-touch-invalidation.md) — GL-BENCH-02 GL／VK 都 BENEFIT；01 放包包被觸控作廢；CPU 驅動波動可達 1.6×。
- [Electron 開 GPU 會死＝libpci exit](electron-gpu-libpci-exit.md) — ANGLE 載入 libpci 找不到 PCI 就 exit(1)；藏掉 libpci＋mesa-kgsl 後 Cursor 拿到 Adreno 840。
- [PROTO=1 遇 renderer 斷線就停機](gatea-proto1-halts-on-any-renderer-hup.md) — 滑掉／force-stop／LMK 都讓 X `_exit(127)`（x-hup/6），連 idle 也是；日常別開 PROTO=1。
- [EXA devPrivate 警告非致命](exa-devprivate-warning-nonfatal.md) — 本 build 是 ErrorF；來自 lorie 直接呼叫 Prepare/FinishAccess；先比 launcher log mtime 再談因果；次數可決定，Gate A 另有寫入點（Fix-2 不夠）。
- [Cursor 開 GPU 無收益](electron-gpu-no-benefit.md) — ELECTRON-BENCH-01：安全但 CPU 只少 3.5%；Cursor 的 CPU 幾乎全在 JS，閒置就吃 0.33 核。
- [proot 攔截所有 socket 收發](proot-socket-syscalls-trapped.md) — 5/23 為 bwrap 加的；send+recv 慢 35 倍，Electron IPC 全經單執行緒追蹤器。
- [GL 上屏路徑（:3）](gl-present-paths-on-x3.md) — GL-PRESENT-03 判決：VK/GLX 走 DRI3 LINEAR，上屏 CPU＝X3 Present 逐像素複製；EGL/Zink 不上屏；01/02 INVALID（判定器漏洞）。
- [X3 端可行性 FEAS-01..03](x3-direct-feasibility.md) — EGL／GLES 不收 dma-buf（零複製不行）；系統 Vulkan 可 GPU 複製進 AHB（+5300 bytes 限制）；收益小，方向待使用者定。
