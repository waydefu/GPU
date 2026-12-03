---
name: ptrace-step1-fastpath
description: 12-01 熱路徑去 ptrace 第 1 步隔離原型：proot-fp（補丁 10 trampoline 位址 BPF＋11 cwd 同步）＋libf8fp.so；git status 4×；審查後重做，五個坑
metadata:
  type: project
---

2026-12-01 隔離原型（未部署；報告 `evidence/session/proot/PTRACE-HOTPATH-STEP1-20261201.md`，來源 `src/f8-proot-fast` 分支 `feat/fastpath-20261201`，worktree `src/f8-proot-fast-fastpath`，建置在 `~/build/proot-fastpath/`）：
- 補丁 10：seccomp 對 openat/close/readlinkat/newfstatat/fstat/statx 若第 6 參數＝FP_MAGIC（"F8FPATH2"）直接放行。補丁 11：chdir/fchdir 不再 PR_void，核心 cwd 跟到 host 路徑（不行就停在 host "/"）；首個 tracee 先停 "/"。
- libf8fp.so：自己轉路徑→O_PATH 開→讀 /proc/self/fd 比對「核心到達的＝字面轉換的」才採用，套 fake_id0（host uid→假 saved uid）；其餘交回 PRoot。git status 790→153 ms（5×）、走訪 4.6×、grep 1.9×、python 1.2×、node 1.1×（pnpm symlink／.l2s 都交回）。單次 fstat 60.85→0.22 µs。
- 差異測試 0 真差異；git/node/python/npm/pip/apt/Chromium/Claude 桌面版（Xvfb :97）輸出或啟動相同。

**Why:** 這是「質變」路線的第一個實證；之後擴充 openat、ENOENT、部署都從這裡接。
**How to apply:** 坑一定要記：(1) 通行碼留在 x5 會被下一個 glibc 4 參數 syscall 帶走、跳過 PRoot 轉換——每次 magic svc 後必須清 x5（症狀：git「not a git repository」，加任何記錄就消失）。(2) syscall(2) 攔截要寫成純組語 stub（vfork 經 syscall 時 C 框架會被子程序寫壞）。(3) Android app seccomp 擋 openat2（SIGSYS）。(4) PRoot 本來把 chdir 整個模擬，核心 cwd 不動。(5) PRoot 假 root 會暫時 chmod 權限不足的路徑元件、下一次停下才還原，自己的結果也隨順序變——這類物件一律交回。(6) `env -i` 的無頭 claude-desktop 在現役也 segfault，煙霧測試要用私有 Xvfb。相關：[[ptrace-step0-20261201]]、[[claude-ui-lag-cold-scan]]。

**12-01 審查後（a63e4d3）**：opus 審查抓到 1 blocker＋4 major（全重現），改成 **trampoline 位址放行**（BPF 看 instruction_pointer＝0x10000000+8，不再用參數通行碼：信號在 svc 後、清 x5 前送達就會漏——用戶空間關不掉）。另加：名稱後的 ./.. 交回 PRoot（PRoot 實際走）、chroot/mount/unshare 後永久關、init 比對 rootfs dev/ino、gcwd 快取比對 kernel cwd（cwd 被別人改名）、1 KB 緩衝＋sigaltstack 退回、syscall() 改 id 也關。**第六個坑**：raw6 asm 的 x8 只宣告成輸入，PRoot 自行代答時把 x8 改 -1，編譯器沿用 x8 當下一個 syscall 號碼——所有 syscall 暫存器都要 "+r"。測試 fixture 要放 >2 s（否則 ctime 規則讓快速通道沒跑到）。self kill/raise 在 PRoot（live 也是）收不到，測信號用 setitimer。結果 git status 4.1×、走訪 4.3×，fpdiff 0 差異，紅色對照（舊版 7/7 變紅）。
**複驗後（ee45e07）**：PRoot 一個實例的所有程序**共用一張 bind 表**（talloc_reference），所以只關發出 mount 的程序不夠——改用 `<rootfs>/.f8fp-off/<tracer pid>-<starttime>` 標記，每次查詢檢查。trampoline 搬到 0x28f8f00000（PRoot loader 在 0x2000000000/0x3000000000），並攔 mmap/munmap/mremap/mprotect 碰到該頁就關（程式 MAP_FIXED 蓋掉會 SIGSEGV）。readlink 碰到緩衝上限要當截斷。突變對照用 `make-mutants.sh`，g-review/g-diff 自動判定必須變紅。git status 3.8×、走訪 4.3×（基準浮動大）。m2 是已記錄的預期差異。
**第二輪複驗後（71796b1）**：「讓做 mount 的程序自己留標記」不可靠（沒掛 preload 的程序、cwd 在 bind、guest 刪標記都會漏）→ 改由 PRoot 自己記：補丁 12 在 insort_binding2/remove_binding_from_all_lists 把 `<dirname(rootfs)>/.f8fp-gen-<pid>-<start>` 計數 +1，libf8fp 唯讀 mmap，非 0 就整個 instance 關。測 mount 類案例要**每案新 proot instance、preload 那次先跑**（否則計數已被加過＝空測）；驅動腳本 fastpath/run-review.sh。
**最終（3be2f97）**：計數改成**封印 memfd**、第一個 tracee 以 **fd 900 繼承**（tracee 經 /proc 開 tracer 的 fd 是 EACCES；一般檔案被 guest 截短會讓 PRoot SIGBUS、tracee 脫離追蹤）。補丁 13 用逐物件 {dev,ino} 槽清單＋序號關掉 m2（全域「未還原數」會讓任一長等待程序拖垮全部→1×）；fable 抓到還原要「chmod→序號＋1→釋放槽」。**效能陷阱**：Python subprocess／Chromium 會關光 fd → 要攔 close/close_range/closefrom 保住 fd 900，不然子程序全關（實測 1× 與 Electron 0 命中）。突變版 sed 可能只改一半→ make-mutants 要檢查防護真的被拿掉。/tmp 是共用的，比較時忽略其 nlink/size。結果：git status 3.9×、走訪 4.6×、9 組紅色對照全紅、fpdiff 0、live vs fp 0。
