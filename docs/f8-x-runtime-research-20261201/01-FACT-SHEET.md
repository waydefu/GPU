# F8-X 共用事實表（既有證據濃縮，2026-12-01）

> 給所有研究員的共同起點，避免各自重讀整個倉庫。數字皆出自倉庫內既有紀錄，路徑為倉庫相對路徑；`推導` 表示由紀錄計算而非直接量測。要引用時請回原檔核對。

## A. 裝置與宿主

- POCO F8 Ultra（`myron`），Android 16 SDK 36，HyperOS OS3.0.302.0；kernel `6.12.23-android16-5`，4K page。（`TEST-MATRIX.md:49`、`docs/HYBRID2-STANDALONE-ENGINEERING-20261129.md:7`）
- SoC SM8850（Snapdragon 8 Elite Gen 5）：cpu0–5「M」核 硬體上限 3.6288 GHz、cpu6–7「L/prime」核 4.608 GHz；無小核。GPU Adreno 840（3 slice @1.2 GHz，KGSL `Adreno840v2`）。（`V1-CORE-EXECUTOR-MASTER-PLAN-V2.3.md:323-327`）
- 平衡模式上限：cpu0–5 2.7456 GHz（75.7%）、cpu6–7 2.88 GHz（62.5%）；效能模式前 30 s +6.4%，90–180 s 越 85 °C、cpu6 被砍到 2.23 GHz，收益歸零；日常維持平衡。（`evidence/session/proot/STAGE6-2-POWER-MODE-RESULT-20261127.md`）
- 記憶體：MemTotal ≈14.66 GiB、ZRAM 16 GiB 閒置已用 56–57%、閒置 MemAvailable ≈2.7–3.2 GiB；Antigravity 佔 UID PSS 76.9%（547.6/711.9 MB）。PSI 與 `zram0/mm_stat` 對 app UID 不可讀（記 `null`）。（`evidence/session/proot/STAGE6-3-4-CLOSURE-20261127.md`）
- PRoot 內程序身分：UID 10365、全部 capability 0、`NoNewPrivs:1`、`Seccomp:2`（Android app filter＋PRoot filter）。
- 已知可用：`process_vm_readv/writev`、`pidfd_open/getfd`、memfd sealing（含 `F_SEAL_FUTURE_WRITE`）、`MAP_FIXED_NOREPLACE`、`close_range`、匿名頁 RW→RX、`SECCOMP_RET_TRAP`（原生 2.46 µs）、`SECCOMP_RET_USER_NOTIF`（原生 35.7 µs）、inotify（`termux-bg-run` 使用）。
- 已知被擋：`openat2` → SIGSYS；Ubuntu `ld.so` 原生執行連 `true` 都被 app seccomp 以 SIGSYS 殺（rc −31，`glibc.pthread.rseq=0` 無效）；user namespace → EINVAL；rtnetlink；`/dev/dri` EACCES（`/dev/kgsl-3d0` world rw）；`/proc/vmstat`。（`evidence/session/proot/PTRACE-HOTPATH-STEP0-20261201.md:10`、`PTRACE-HOTPATH-STEP1-20261201.md:74,169-175`）
- **倉庫內無證據**：io_uring、userfaultfd、binfmt_misc、Yama ptrace_scope、Termux app 版本、W^X／SELinux execmem 明文、確切是哪一個 syscall 讓 glibc 啟動被殺。

## B. PRoot 成本模型（裝置實測）

- 一次 fstat 經 PRoot：62.8 µs 牆鐘；tracee 26.1 µs sys、tracer 11.0 µs user＋38.2 µs sys；`waitpid` 牆鐘 18 µs ×4。（`evidence/session/proot/PROOT-STAT-COST-01.md:4-16`；**注意**：2026-09-25 量於 `proot-fast2`，不是現役 fast9+09c——Haiku H1-4）
- 每個 stop 約 30–34 µs（原文「約 30 µs」，1 停 31、2 停 63／67 µs；**更正**：先前寫的 38 µs 找不到來源，38.2 是 tracer 每次 fstat 的 sys 時間，不是每停成本——Haiku H1-3），與 handler 工作量無關；tracer 在 `waitpid` 前自旋 20–200 µs **無效**且 CPU +40–50%。（`PROOT-FAST4-SPIN-01.md:4,21-22`）
- 共用 tracer 競爭：App 啟動時 tracer 0.94–1.16 核，fstatat p99 71–80 ms；獨立 shard ≈1 ms。冷目錄掃描時 tracer 只用 22% CPU，探針 p99 2.8→22 ms（tracer 自己等快閃記憶體 I/O）。（`TRACER-SHARD-01-FREEZE.md:160-161`、`HANDOFF.md:62`）
- 現役補丁 01–09c：clone/socket 不陷入、kompat-lean（futex/epoll/fcntl 由 31–63 µs 降到 0.2 µs）、enter-time stat/statx 自答、cross-tracer `SO_PEERCRED`、autoshard（Electron/終端機自動分到獨立 tracer）、AArch64 ioctl BPF 白名單、去 `GETEVENTMSG`、close 不停、memfd ENOSYS、socket inode 檢查。（`core-src/f8-proot-fast/README.md:12-24`）
- 調查中曾判讀：「同核與未綁核的 USER_NOTIF 結果排序不同，不能以綁同核微測代表日用」，並建議「不固定大核、不調 governor」。（`docs/F8-WORKSTATION-ARCHITECTURE-REVIEW-20261127.md:64,78`）

## C. 去 ptrace 快速通道（隔離原型，未部署）

- Step 0（同一批 Termux Bionic 執行檔、唯一差別是 ptrace，中位數；倍率為兩輪合併比，逐輪 git status 19.2／19.5×、spawn50 4.6／2.9×——Haiku H2-08）：`git status` 19.3×、`git grep` 10.8×、走訪＋lstat 10.0×、python import 2.2×、50× spawn 3.5×、`git log --stat` 1.6×；lstat 每檔 ≈55 µs vs ≈3 µs。（`PTRACE-HOTPATH-STEP0-20261201.md:18-28`）
- 設計（補丁 10–14＋`libf8fp.so`，glibc/aarch64）：BPF 對固定 IP 的 trampoline（`mov x8,x6; svc #0; ret`）放行 openat/close/readlinkat/newfstatat/fstat/statx/getuid/getgid；`libf8fp` 以 LD_PRELOAD 接 stat 族、唯讀 open、完整 DIR 實作與 `syscall()`；`resolve()` 以 `O_PATH` 開啟後 readlink `/proc/self/fd/N` 必須等於字面 host 路徑（證明沒跨 symlink／bind）；bind 異動以 memfd 代號 fd 900 失效；fake_id0 加寬物件以 seqlock 頁協調。（`core-src/f8-proot-fast/fastpath/libf8fp.c`、`patches/10..14`）
- 第三刀後（5 次、三方交錯）：`git grep` 7.6×、`git status` 8.8×、走訪 12.5×、python 2.0×、node 1.33×（相對 PRoot）。剩餘 stop：brk/mremap（PRoot heap 模擬）、`get*id`、`set_robust_list`、getcwd、`.l2s`；node 卡在 pnpm 連結（498）、`.l2s` 開檔（385）與 statx ENOENT。**node 理論上限**：移除所有剩餘 stop 最多省 290/757 ms。（`PTRACE-HOTPATH-STEP1C-20261201.md`、`STEP1-20261201.md:198`）
- 跨會話推導（非 A/B）：fast path 上的 Ubuntu glibc `git status` 49.6 ms vs Termux 原生 26.8 ms；`git grep` 85.5 vs 72.1 ms。
- 前一輪審查裁決：「沒有比延伸 LD_PRELOAD fast path 更好的路」；in-process SIGSYS 模擬器＝數週工程，陷阱：execve 後 handler 消失、SIGSYS 被 block 會被殺、Chromium 自帶 seccomp、vfork；PRoot 透傳 SIGSYS 仍需 38.6 µs signal-delivery-stop。（`STEP1-20261201.md:177-199`）
- 未涵蓋：靜態執行檔、Go、glibc 內部呼叫（無 PLT，如 `opendir` 的 `__open_nocancel`）、Bionic 程式；bind 變動會關閉整個實例。
- **更新（12-01 15:08，PR #71 合併後）**：fast path **P1 LIVE，但只給 Claude Desktop／Claude Code 自己的唯讀 git**（`f8-git` 開關讓 f8-shard 改用 `proot-fp` 並只對該 git 預載；其他程式照舊走 `out8/`）。保護：tracer 非 proot-fp 即自動關閉、約 1/50 抽樣三方比對、glibc 版本鎖（gate 12）、子程序移除 `LD_PRELOAD`。端到端（含 f8-offload 開 shard）：waydefu-GPU `git status` 舊路 742–1851 ms → 252–309 ms；clinic 285–698 → 244–251 ms。**每次呼叫仍有 f8-offload 開 shard 約 200 ms 的固定成本**（proot-fp 下 git status 本身只要 78–84 ms），「常駐暖 tracer」未處理。另記：PRoot 下帶計時器的多執行緒程式吞吐量大跌（與快速通道無關的既有問題）。（`evidence/session/proot/FASTPATH-P1-LIVE-20261201.md`）

## D. 原生分流（Hybrid 2.0）與 Agent 工作負載

- Stage 7.3 ABBA（n=10 對）：tree_scan_cpp 5.74×（tracer CPU 1213.7→0.13 ms）、git_grep 3.81×、六步混合 AI 回合 2.74×；**JSON 0.669×**（Termux Python 3.14.6 無 computed goto／PGO／LTO）；**四路並行 0.608×**（**推測**單一 GIL 序列化；比較同時改了行程模型、PRoot vs 原生與工具版本，成因未分離——Haiku H1-2）。冷啟 1125 ms。（`evidence/session/proot/STAGE7-3-ABBA-BENCHMARK-20261127.md`）
- 分級治理：2/4/6 路 GO、8 路 HOLD（PSS 理論 318.2 MiB 超標）；日用 4 relay 租約。（`STAGE7-5-TIERED-GOVERNANCE-20261128.md`）
- f8-offload：每條 Claude Code Bash 指令走獨立 tracer；同一 20 s `find`：介面 tracer 80.9%→2.5%，每條 +0.19 s。f8-git：桌面版自身 git 移出介面 tracer（11-30 共 366 次 diff、115 次 >1 s；8.7k 檔 repo 一次 status 0.65–2 s）。仍有 1.1–1.5 s 卡頓疑為 `memory:snapshot` 與換出回填。（`HANDOFF.md:61-67`）
- Serena 延遲啟動：5.65 s／520 MB → 0.21 s／13 MB。Hermes 1.7 GB → 0.7 GB。
- 派工紀律：最多 4 個唯讀代理、2 個外部 CLI、1 個 writer；MemAvailable ≥1500 MB 才啟動子代理。
- Amdahl：工具序列 2.743× 若只佔整回合 10%／30%／50%，整回合約 1.07×／1.24×／1.47×（情境計算）。（`docs/F8-FULL-SOURCE-RESEARCH-20261129.md:63`）

## E. GPU 與顯示（研究完成／暫停）

- XFCE-NOTEL-01（`evidence/session/xfce-v6/XFCE-NOTEL-01-FREEZE.md:131-145`）：關掉 telemetry 後 CPU 與 GPU 路徑無差異（X3 0.29–0.30 核）；89% pixmap ≤64×64 留 CPU；GPU 單次 2D op p50 0.9–1.5 ms vs CPU 69 µs；固定往返 2.7–5 ms。
- Android EGL/GLES 不收 dma-buf（`EGL_LINUX_DMA_BUF_EXT` 不存在、8 種組合 `EGL_BAD_MATCH`）；系統 Vulkan 可 copy，省 0.03–0.11 核卻每幀 +1.19 ms GPU。（`evidence/session/gl/X3-DIRECT-FEAS-RESULT.md`）
- 全螢幕 1200×2464 present copy 0.82–1.9 ms/幀（`X3-DIRECT-FEAS-RESULT.md:40,56`）；GL-PRESENT-01 擬合 vk 0.22 ns/px、glx 0.64 ns/px（`GL-PRESENT-01-RESULT.md:47-49`；先前誤標為 GL-PRESENT-03——Haiku H1-7）。Zink/Turnip（自建 Mesa 26.0.6 `/opt/mesa-kgsl`）可用；Chromium ≥145 因 `/dev/dri` EACCES 退 SwiftShader；Electron GPU 無收益（CPU 比 0.963）。rAF p50/p95 16.7 ms；點擊 RTT p95 68–95 ms；input-to-photon **未量**。
- 條件式待辦：EGL kopper 黑屏／不上屏（Chromium/Electron/WebGL 走這條）。
- 已關閉閘門與凍結 cell：見 [`AGENTS.md`](../../AGENTS.md) 與 [`TEST-MATRIX.md`](../../TEST-MATRIX.md)；不得重開或重跑。

## F. 前一輪架構審查的替代方案裁決（`docs/F8-WORKSTATION-ARCHITECTURE-REVIEW-20261127.md`）

R07 USER_NOTIF 全面取代 ptrace：NO-GO；R14 原生 glibc、R15 原生 Node/CLI：CONDITIONAL GO（逐應用）；R17 Proroot／全替代：NO-GO；R26 fakechroot 單 app：CONDITIONAL GO；R19 同版 CPython 對照、R20 GIL／路由、R29 llama.cpp OpenCL：CONDITIONAL GO；R30 NPU（Hexagon/QNN）：HOLD，無任何量測。外部專案：Sprout 0.6.1 stat −96%（≈2.2 µs/次）但 node SIGABRT、Chromium 逾時、靜態檔看到真 UID → RETIRED；tawcroot（RET_TRAP＋IP 白名單）僅觀察；Pons `PROOT_NO_HEAP`（brk stop 1101→0）未移植。

## G. 證據明確留下的開放問題（節錄）

1. node 與 Ubuntu glibc 程式沒有原生基準；日用 tracer 競爭不在 Step 0 上限內。
2. fast path 未做：長 soak、多執行緒壓力、溫度／記憶體、ENOENT TOCTOU 窗口、`PROOT_DONT_POLLUTE_ROOTFS`、casefold。
3. 自送訊號（kill/raise 給自己）的 handler 在 PRoot 下不執行（含現役 fast8）——待查。
4. ptrace 與版本混淆（Python 3.14 vs 3.12、git 2.55 vs 2.43）未分離；同版 CPython 對照未跑。
5. 「冷掃描改到別條 tracer 就不卡」未直接證明；1.1–1.5 s 殘餘卡頓未解釋。
6. glibc 原生路線 B（Electron under grun）從未嘗試；KGSL 版 glibc Mesa 未建。
7. NPU、input-to-photon、present latency、外接高解析顯示皆無量測。

## H. 本研究期間更正與環境條件（2026-12-01）

- 雲端容器的全域 `/root/.gitconfig` 由映像預設 `core.checkStat=minimal`、`core.trustctime=false`（檔案時間戳 1980-01-02，非研究員寫入）。未自行隔離全域設定的雲端 git 計時都在此條件下（兩組條件一致，比較仍有效）；裝置 Step 0 也使用 `core.checkStat=minimal`。
- E 節的「GPU 單次 2D op 0.9–1.5 ms vs CPU 69 µs」「89% pixmap ≤64×64」「固定往返 2.7–5 ms」「rAF 16.7 ms」「點擊 RTT p95 68–95 ms」由前一輪事實整理引用，Haiku H1 本輪未定位到原檔行號，視為**未驗證**引用，使用前須回原檔核對（Haiku H1-8）。

## I. 本機限制總表（PR #73，2026-12-01 由使用者上傳）重點

來源：[`docs/F8-MACHINE-LIMITS.md`](../F8-MACHINE-LIMITS.md)、[`docs/PITFALLS-LOG.md`](../PITFALLS-LOG.md)。與本研究直接相關者：

- **AVF／VM 不可行（2026-11-30 實查）**：Gunyah 只開受保護 VM（`ro.boot.hypervisor.vm.supported` 空白）；系統有 AVF 元件，但 Linux Terminal 需要的非受保護 VM 開不起來，屬廠商韌體決定。→ CA-6 的 AVF 分支應關閉；同時證實裝置在 **Gunyah** 之下（H-O8 的前提成立，但 IPI 是否被 trap 仍未知）。
- **lmkd 殺的是整個 Termux**（PRoot、Stable 桌面、Claude、adb 全在其下）；**phantom process killer 已由使用者關閉**（`persist.sys.fflag.override.settings_enable_monitor_phantom_procs=false`）。→ O10「tracer 單獨被 SIGKILL」的觸發情境比先前估計少，主要剩手動 `kill -9` 與未來設定被重置。
- PRoot 實測（10-27）：`stat` 46 µs、`getppid` 0.32 µs；PRoot 內 `/proc/stat` 與 `ps` %CPU 不可信；`/proc/vmstat` 只有 adb shell 讀到的是真的。
- 磁碟常在 89–95%：任何會複製 repo、建索引或保留快取的候選，必須把磁碟占用列入成本。
- Termux procps 的 `pgrep`／`ps` 把程序名截成 7 字；部分程序 cmdline 是整串帶空格。→ 實機任務包的程序比對要用 `/proc/*/comm`。
- `CLAUDE_CODE_SHELL_PREFIX` 也包 hook 與 MCP；分流時 stdin 變 `/dev/null` 會讓 hook 靜默放行（f8-offload 遇 `CLAUDE_PROJECT_DIR` 原地執行）。→ CA-1 v2 必須保留這條規則。
- 網路慢（GitHub 單次請求 5–7 s、git 傳輸 50–300 KB/s）。→ 遠端卸載（H-REMOTE）的 `D/B` 項不利。
