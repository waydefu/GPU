# 熱路徑去 ptrace｜第 1 步：stat 類快速通道隔離原型（2026-12-01）

> 隔離原型，**未部署**：現役 `out8/` 沒動。來源在 `src/f8-proot-fast` 分支 `feat/fastpath-20261201`（worktree `src/f8-proot-fast-fastpath`），最終 commit `3be2f97`。歷程：
> - `a7613bb` 初版
> - `4e50807` syscall stub 改成組語
> - `a63e4d3` 審查後修正
> - `ee45e07` 第一輪複驗後修正
> - `71796b1` 第二輪複驗後修正
> - `3be2f97` 第三輪複驗與 fable 協定檢查後修正
>
> 原始資料在 [`ptrace-step1-20261201/`](ptrace-step1-20261201/)（`sha256sums.txt`；`proot-fp` 與 `libf8fp.so` 的 SHA256 在 `proot-fp.sha256.txt`）。第 0 步見 [`PTRACE-HOTPATH-STEP0-20261201.md`](PTRACE-HOTPATH-STEP0-20261201.md)。

## 結論
`PROTOTYPE_PASS`（隔離）。stat 類查詢在 PRoot 內大多不用再停一次。

**速度**：`git status` 快 3.3–3.9 倍，走訪目錄快 4.6 倍，`git grep` 快約 2 倍。python、node 只快約 1.1–1.25 倍（原因見「限制」）。

**正確性**：
- 和 PRoot 逐欄比較，沒有任何真正的差異；和現役 PRoot 的比較也是 0 差異。
- 四輪獨立審查與一次協定檢查找到的問題都已修正。每道防護都有對應的突變版當紅色對照，全部確認會變紅。

**部署**：要另外由使用者決定。

## 做法（`3be2f97`）

### PRoot 端（建在 fast9+09c 上的 4 個補丁）
- **補丁 10（trampoline 放行）**：
  - 函式庫在固定位址 `0x28f8f00000` 映射一小段程式「`mov x8,x6; svc; ret`」（trampoline）。
  - 從這裡發出的 `openat`／`close`／`readlinkat`／`newfstatat`／`fstat`／`statx`／`getuid`／`getgid`，PRoot 的 seccomp 過濾器直接放行，不停下來。
  - 判斷依據是指令位址，不是呼叫參數，所以信號處理函式或其他程式不可能意外沿用。
- **補丁 11（cwd 同步）**：
  - PRoot 原本把 `chdir`／`fchdir` 完全模擬掉（`PR_void`），核心看到的工作目錄一直停在啟動處。
  - 改成讓核心也真的切過去；切不過去，或是第一個程式剛啟動時，先停在主機的 `/`。
- **補丁 12（bind 表世代計數）**：
  - PRoot 只要新增或移除任何 bind（例如 mount、umount、pivot_root、chroot），就把計數加一。
  - 計數放在一個封印的 memfd 裡（禁止縮小、擴大，也不能再有新的寫入者），由第一個程式以 fd 900 繼承，之後所有 guest 程序都會帶著它。
  - guest 無法截短或寫入，不佔磁碟，PRoot 被殺掉時也不會留下檔案。
- **補丁 13（放寬中物件清單）**：
  - PRoot 的假 root 會暫時放寬某些路徑元件的權限，等該程序下一次被攔下時才還原。
  - 同一頁記錄「目前被放寬的物件」：{dev, ino} 槽、溢位計數、事件序號。
  - 順序固定：放寬時「登記槽、序號加一、屏障、chmod」；還原時「chmod、序號加一、釋放槽」。

### 程式內（`libf8fp.so`，LD_PRELOAD）
- **攔截的呼叫**：`stat`／`lstat`／`fstatat(64)`／`statx`，以及經 `syscall()` 呼叫的 statx／newfstatat（node 的 libuv 走這條）。`syscall()` 的攔截寫成純組語 stub，經它做 vfork 也安全。
- **查詢流程**：
  1. 自己把 guest 路徑轉成主機路徑。
  2. 經 trampoline 以 `O_PATH` 開啟，讀 `/proc/self/fd/N` 取得實際路徑。
  3. **實際到達的路徑必須和照字面轉出來的完全相同**，才採用核心的 fstat 結果，並套上假 root 的 uid／gid 改寫。
  4. 若這個物件正在清單上、清單溢位，或查詢期間事件序號有變，就丟掉結果、交回 PRoot。
- **一律交回 PRoot 的情況**：
  - 錯誤結果，或路徑中途有 symlink。
  - 名稱之後出現 `.` 或 `..`（PRoot 會實際走一次）。
  - 路徑在 bind 底下。
  - `.l2s` 硬連結。
  - 空路徑或特殊 flags。
  - 尾端 `/`，或單一名稱 ≥255 字元。
  - 缺擁有者權限的物件（PRoot 自己的 stat 和 statx 對它回的結果就不一致）。
  - 相對路徑，而 PRoot 記錄的 cwd 和核心 cwd 不一致。
  - 正在 sigaltstack 上執行。
  - 結果碰到 1 KB 緩衝上限。
- **會關閉快速通道的情況**：
  - 世代計數不是 0：整個 PRoot 實例關閉，包含沒掛函式庫的程序做的 mount。
  - 做過 `chroot`／`unshare`／`setns`／set*id：只關閉該程序。
  - `mmap`／`munmap`／`mremap`／`mprotect` 碰到 trampoline 頁：只關閉該程序。
- **保住 fd 900**：`close`／`close_range`／`closefrom` 會跳過 fd 900，因為 Python 的 `subprocess` 和 Chromium 開子程序前都會關掉所有 fd。程式若自己用 `dup2`／`dup3` 把東西放到 900，就不再保護。
- **啟動檢查**：以下全部成立才啟用，任何其他 PRoot 底下都保持關閉。
  - trampoline 映射成功。
  - 同一個 `readlink /proc/self/cwd`，經 PRoot 和經 trampoline 的結果不同（代表補丁真的在作用）。
  - `F8FP_ROOT` 的 dev／ino 和 PRoot 給的 `/` 相同。
  - bind 清單完整。
  - fd 900 是那個 memfd，而且計數是 0。

## 過程中修掉的問題（全部有重現證據與紅色對照）
1. 原生的 `openat2(RESOLVE_IN_ROOT)` 被 Android app 的 seccomp 以 SIGSYS 擋下，所以改用「`O_PATH` 開啟後讀回實際路徑比對」。
2. 初版用第 6 個參數帶通行碼。通行碼留在 x5 暫存器，被下一個 glibc 4 參數 syscall 帶走而略過 PRoot，git 因此回報「not a git repository」。另外，信號在 svc 返回、x5 清掉之前送達時也會漏出去（4,973／5,000 次），用戶空間無法封堵。**改成以指令位址判斷**後，從設計上根除。
3. `raw6` 的 asm 把 x8 宣告成只讀。PRoot 自行代答某個 syscall 時會把 x8 改成 −1，編譯器卻沿用 x8 當下一個 syscall 的號碼。改成所有 syscall 暫存器都宣告為 in/out。
4. 審查（opus，共四輪）：
   - 第一輪：`.`／`..` 照字面處理；chroot、bind mount 沒感知到；cwd 被別的程序改名；測試 fixture 太新，快速通道根本沒跑到；sigaltstack 被寫壞 1,117 B；經 `syscall()` 改 id 沒關閉；bind 清單為空仍啟用；uid 的取得方式和 PRoot 不同。
   - 第二輪：程式用 `MAP_FIXED` 蓋掉 trampoline 後會 SIGSEGV；dirfd 指向超長路徑時 readlink 結果被截斷。
   - 第三輪：「由做 mount 的程序自己留標記」不可靠。子程序沒掛函式庫、子程序 cwd 在 bind 底下、標記被刪掉這三種情況都會漏，所以改由 PRoot 自己記（補丁 12）。
   - 第四輪：計數檔是一般檔案，guest 截短它就會讓 PRoot 本身 SIGBUS，被追蹤的程式失去追蹤後繼續跑。改成封印的 memfd。tracee 無法經 `/proc` 開啟 tracer 的 fd（EACCES），所以改成繼承 fd 900。
5. **fable 協定檢查**：「還原時先釋放槽、後加序號」的順序，會讓放寬後的 mode 漏出來（附最小反例），已改成「加序號後才釋放槽」並補上屏障。
6. **兩次效能回退**：
   - 一開始用「全域未還原數」：任何一個長時間等待子程序的程序（例如 bash）只要留著一個放寬，所有查詢就都會交回 PRoot，倍數降到 1.01。改成逐物件的槽清單後解決。
   - Python 的 `subprocess` 開子程序時會關掉 fd 900，子程序的快速通道因此沒有啟用，倍數降到 1.0。Electron 的子程序也一樣是 0 次命中。改為保住 fd 900 後恢復。
7. **測試盲點**：
   - mount 類案例原本先跑「不掛函式庫」那次，計數已被加過，掛函式庫那次一開始就是關閉的。現在每案用全新 PRoot 實例，掛函式庫的先跑（`run-review.sh`）。
   - 有一個突變版的 sed 只改到一部分，悄悄留下一道防護，導致對照組誤報通過。現在每個突變版都檢查被拿掉的程式碼確實不在了。
   - `/tmp` 是全域共用的，其他工作階段在兩次執行之間新增或刪除項目，造成 nlink／size 變動。`fpcompare --shared-tmp` 只忽略這兩個欄位。

## 正確性（同一個 `proot-fp` 下，比較掛與不掛 `libf8fp.so`）
- **`fpdiff`**：
  - 89 組路徑 × 8 種呼叫（含 dirfd 版本）逐欄比較，0 差異。
  - 路徑包含：symlink 鏈、指進 bind、`/proc/self`、斷鏈、迴圈、`.l2s` 硬連結、FIFO、多種權限組合、`/bin/..`、`/etc/hostname/.`、`sym/..` 和相對路徑。
- **審查案例**（`run-review.sh`，意外 0 件）全部和 PRoot 一致：
  - 信號處理函式：3,000 次，0 失敗。
  - chroot 與其子程序；`syscall(SYS_chroot)`。
  - bind mount：自己做的、別的程序做的、環境被清空的子程序做的、cwd 在 bind 底下的子程序做的。這幾項每案都用全新 PRoot 實例，並確認 mount 前快速通道確實有命中。
  - 竄改計數：截短、寫入、可寫的 mmap 都回 EPERM；PRoot 仍存活並持續追蹤。
  - cwd 被別的程序改名；`syscall(SYS_setresuid)`；dirfd 指向超長路徑；`MAP_FIXED` 蓋掉 trampoline；sigaltstack（下方 0 B 被寫）。
  - m2：PRoot 正在放寬時查詢。
  - `close_range`／`close` 之後 fd 900 仍在；空 bind 清單時不啟用；vfork。
- **紅色對照**：
  - 9 組突變版（各拿掉一道防護）在對應案例全部變紅。
  - 不保留 fd 900 的版本，fd 900 確實被關掉。
  - 拿掉 uid 改寫、或把點號照字面折疊的版本，在 fpdiff 中分別有 40 組和 8 組差異。
  - 舊的計數檔版本被截短後 SIGBUS（rc 135）。
- **其他**：
  - git `rev-parse`（O0／O1／O2）正常；`git status` 輸出相同，9,371 次查詢走快速通道、42 次交回 PRoot。
  - node（824／2,322 次走快速通道）、python（542／603）輸出相同。
  - 相容性輸出與 rc 全同：`node`／`npm`／`pip --version`、`apt-cache policy`、`dpkg -l`、`git log`、`find`、`ls -la node_modules`、`tsc --version`、無頭 Chromium 截圖。
  - Claude 桌面版（Electron，私有 Xvfb `:97`）掛與不掛都跑滿 12 秒沒崩潰；掛上時 193 次查詢走快速通道。
  - 現役 fast9+09c 與 `proot-fp`（都不掛函式庫）0 差異；在現役 PRoot 下掛同一個函式庫，它會保持關閉。

## 效能（`proot-fp`，各 5 次取中位數，掛與不掛交錯；測試框架本身也掛函式庫、子程序用 Python 預設的 `close_fds`；ms；`perf-final5.json`）

| 工作 | PRoot | 快速通道 | 倍數 |
|---|---|---|---|
| `git status`（8.7k 檔） | 928.9 | 236.4 | **3.9×** |
| 走訪 8.7k 檔＋`lstat` | 1662.2 | 361.5 | **4.6×** |
| `git grep -c -I proot` | 1923.1 | 920.6 | 2.1× |
| python import | 310.2 | 247.9 | 1.25× |
| node 載入 eslint＋firebase-admin | 1051.5 | 954.4 | 1.1× |

- 單次 `fstat`：經 PRoot 約 60 µs；從 trampoline 約 0.2 µs。
- 這一輪 PRoot 的基準比上午慢約 1.7 倍（`git status` 從 548 ms 變成 929 ms），因為機器負載高（使用者同時在用 clinic）。所以倍數只當相對參考；`perf-final6.json` 在更重的負載下量到 3.3 倍與 4.6 倍。

## 限制
- 只處理 stat 類。`openat`、`access`、`readlink` 仍走 PRoot；grep、讀檔和模組載入的大部分成本在這裡，下一刀是 `openat` 和直接回傳 ENOENT。
- 路徑中途有 symlink、`.l2s` 硬連結、錯誤結果都交回 PRoot，所以 node（pnpm）和 python 模組搜尋的收益小。
- 用其他方式關 fd 的程式（例如 raw syscall 的 close 迴圈），它的子程序會失去 fd 900，快速通道因此關閉。只影響速度，不影響正確性。
- 只要 PRoot 實例內有任何 bind 表變更，整個實例就關閉快速通道，包含只改私有表的 chroot、`clone(CLONE_NEWNS)`、除錯器的 auxv binding。這是刻意偏保守的取捨。
- 呼叫 glibc 內部（不經 PLT）的 stat、靜態連結程式、Go 程式不受影響：結果正確，只是不會變快。
- 附帶觀察（與快速通道無關）：在 PRoot（現役 fast8 也一樣）下，程式對自己送 `kill`／`raise` 信號，處理函式沒有執行。待另查。
- 還沒做：Claude 桌面版長時間 soak、多執行緒壓力測試、熱與記憶體，以及最終版的獨立複驗。

## 補充量測（12-01 下午）：快速通道下還剩哪些 stop
> 資料與腳本在 [`ptrace-step1-20261201/remaining-stops/`](ptrace-step1-20261201/remaining-stops/)。
> - stop 數：`proot-fp -v 5` 記下每次 sysenter／sysexit，扣掉只跑 `/bin/true` 的基線（`count-ana.py`）。
> - 時間：`perf.py` 各 3 次取中位數。

| 工作 | PRoot（ms） | 快速通道（ms） | stop：PRoot → 快速通道 | 快速通道下還剩的主要 stop |
|---|---|---|---|---|
| `git status` | 737.7 | 198.2 | 11049 → 1682 | openat 816、fstat 615、fstatat64 52 |
| 走訪＋`lstat` | 1246.7 | 285.9 | 10614 → 1302 | fstat 613、openat 606、fstatat64 27 |
| python import | 222.5 | 181.0 | 1348 → 803 | fstat 312、openat 181、void@exit 77、getcwd 70、fstatat64 66 |
| node require | 823.0 | 757.6 | 3418 → 2792 | statx 1496、openat 462＋385@exit、readlinkat 70＋70@exit |
| `git grep` | 1210.8 | 667.6 | 18129 → 9440 | openat 9291 |

**每避開一次 stop 省多少**：Δ時間 ÷ Δstop，各工作分別是 58／103／76／104／62 µs。照這個換算，快速通道剩下的時間裡，PRoot stop 約佔：

| 工作 | 佔比 |
|---|---|
| `git grep` | 約 88% |
| `git status` | 約一半 |
| 走訪 | 約 45% |
| python | 約三分之一 |
| node | 約 38%（其餘是 JS 本身的 CPU） |

**node 的 1496 次 statx 為什麼交回 PRoot**（測試用計數版 `libf8fp-why.c`）：
- 735 次：ENOENT
- 498 次：路徑經過 pnpm 的 symlink，讀回的路徑和預期不符
- 263 次：末端是 `.l2s` 硬連結

python 交回 61 次，其中 60 次是 ENOENT。

**替代機制探測**（`mech.c`、`ns.c`，原生與 PRoot 下各跑一次）：

| 機制 | 原生 | PRoot 下 |
|---|---|---|
| getppid（基線） | 0.38 µs | 0.20 µs |
| `SECCOMP_RET_TRAP`＋程序內 SIGSYS | 2.46 µs | 38.6 µs，而且結果被吃掉（回 −1） |
| `SECCOMP_RET_USER_NOTIF`＋另一個 supervisor 程序 | 35.7 µs | 43.8 µs |

- `unshare(CLONE_NEWUSER)`：EINVAL，kernel 沒有 user namespace。

**fable 架構裁決**（只讀了 `libf8fp.c`，沒跑程式；主代理已複核標 ✔ 的項目）
- 沒有比「擴大 LD_PRELOAD 快速通道」實質更好的路線：
  - 程序內 SIGSYS 模擬器：原理可行，但等於在程序內重寫 PRoot，要數週以上。陷阱包括 execve 後 handler 消失、SIGSYS 被 block 時 kernel 直接殺、Chromium 自帶的 seccomp、vfork。
  - 讓 PRoot 放行 SIGSYS：仍有 signal-delivery-stop，實測 38.6 µs。
  - 原生 git daemon：原生 git 會把 `.l2s` 硬連結看成 symlink，status 會錯；hooks 也會在 host 上執行。
- 「canonical path 仍在 rootfs 內、而且沒碰到 bind 就接受」**不 sound**：
  - 反例一：symlink 目標是含 host rootfs 前綴的絕對路徑。
  - 反例二：rootfs 裡被 bind 遮住的殘留目錄。
  - 反例三：`..` 爬出 rootfs 再回來。
  - 可行的替代（D-lite）：在第一個分歧元件 `readlinkat`，照 PRoot 規則改寫路徑，再重跑整個 `resolve()`，上限 40 次。
- 排序（stop 減少量）：
  1. 唯讀 openat，加上包 `opendir`／`fopen`：grep −9291、status 約 −800、走訪 −606、import −181。
  2. `fstat` 與 DIR 家族：import −312，status／走訪各約 −613。
  3. ENOENT 自己答：node −735、import −60。
  4. D-lite：node −498。
  5. `.l2s` 末端自己答：−263。
  6. getcwd：−70。
  7. readlinkat：−140。
- 抓到我的漏洞：
  - ✔ glibc 2.39 的 `opendir` 內部走 `__open_nocancel`（GLIBC_PRIVATE）與內部 fstat，符號 interposition 攔不到。repo 有 582 個目錄，正好對上走訪剩下的 openat 606／fstat 613。
  - 58–104 µs 含 PRoot 的轉譯工作，純 stop 約 38 µs。
  - Node 的上限低：剩下的 stop 全部消掉也只省 ≤290 ms（總時間 757 ms）。
  - ENOENT 自己答有兩個條件：父目錄開不了時不能當成 ENOENT（祖先可能是絕對 symlink）；`resolve()` 只擋「在 bind 底下」，還要擋「是 bind 的祖先」（PRoot 用 glue 讓它存在）。

## 第 2 刀（12-01 晚）：唯讀開檔、讀目錄、fstat、結尾斜線、補丁 14

> 資料在 [`ptrace-step1-20261201/slice2/`](ptrace-step1-20261201/slice2/)。
> - 二進位雜湊：`binaries.sha256.txt`。`proot-fp` 是 `5dfa0716…`、loader 是 `4de42dbd…`、`libf8fp.so` 是 `31101cf6…`。
> - 原始碼：本機分支 `feat/fastpath-20261201` 的 `2b8423e`。
> - 仍是隔離原型，沒有動現役 PRoot。

### 做了什麼
- **唯讀開檔**：涵蓋 `open`／`openat`／fortify 版本，以及 `fopen` "r"。
  - 先用 `resolve()` 驗證成 `O_PATH`，確認是一般檔或目錄，再經 `/proc/self/fd/N` reopen，所以開到的一定是驗證過的那個 inode。
  - 用 `dup3` 搬進最低可用的 fd；暫時的 fd 一律 close-on-exec；保留 cancellation point。
  - 交回 PRoot 的情況：寫入、建檔、`O_NOFOLLOW`（`F_GETFL` 會不同）、`EACCES`（交給假 root 放寬權限）。
- **讀目錄**：glibc 2.39 的 `opendir` 內部用 `__open_nocancel` 和內部 fstat，攔不到。所以整組 DIR 函式自己實作，用 magic 和 glibc 的 DIR 區分。`fdopendir`／`readdir`／`readdir_r` 的語意對照 glibc 2.39 反組譯。
- **fstat**：原生 fstat 再改寫 uid／gid。`.l2s`、symlink、已刪除的檔、PRoot 正在放寬權限的物件，都交回 PRoot。
- **結尾斜線**：git 開目錄時用 `docs/`。照 PRoot 的規則：跟著最後的連結走、結果必須是目錄，碰到連結或非目錄就交回。
- **補丁 14**：PRoot 的 loader 在程式碼執行前，先映射 trampoline 頁；無法設成可執行就 munmap。
  - 原因：Electron 主程序約有 1/6 的機率初始化失敗（`gate=3`），因為 PartitionAlloc 在別的函式庫的 constructor 裡，先預留了隨機位址的大池，蓋到固定位址。
  - 函式庫遇到 `EEXIST` 時，讀回比對內容並自己設 RX。
  - `off()` 改成黏著：初始化之前就被關閉的程序，不會再被打開。

### 效能（`proot-fp`，3 次中位數，ms；`perf-final.json`）
| 工作 | PRoot | 快速通道 | 倍數 | 第 1 刀時 | stop：PRoot → 快速通道 |
|---|---|---|---|---|---|
| `git status` | 754.8 | 80.8 | **9.3×** | 3.7× | 11043 → 474 |
| `git grep` | 1215.8 | 148.6 | **8.2×** | 1.8× | 18131 → 738 |
| 走訪＋`lstat` | 1079.5 | 142.6 | **7.6×** | 4.4× | 10614 → 97 |
| python import | 184.4 | 126.8 | 1.45× | 1.2× | 1350 → 363 |
| node require（pnpm） | 690.2 | 631.9 | 1.09× | 1.1× | 3480 → 2793 |

- 三次量測彼此相差不到 5%。
- 剩下的 stop 大多是「檔案不存在」的探測，例如 git 對每個目錄找 `.gitattributes`／`.gitignore`，以及 python import 的搜尋。
- Node 沒有變快：pnpm 的檔案在 PRoot 裡全是 link2symlink 模擬的硬連結，`openat@exit` 那 385 次就是 `.l2s` 開檔。

### 驗證（全部在最終二進位上跑；`reg-part1-*.log`、`reg-part2-*.log`）
- **審查案例**：`REVIEW_RESULT unexpected=0`，原有的 9 組紅色對照全紅。
- **stat 差異**：108 組 0 差異。corpus 新增了結尾斜線的情況，紅色對照多了 `mut-noslashdir`。
- **開檔／讀目錄差異**：137 組 0 差異。
  - 測試由另一個子代理只依規格撰寫，沒看過實作。
  - 9 個紅色對照全紅：最低 fd、多批讀目錄、`seekdir`、`.l2s` 的 fstat、放寬權限、uid、`fdopendir` 的 CLOEXEC、`O_NOFOLLOW`、結尾斜線。
- **opus 審查兩輪**：
  - 第一輪 5 項：暫時 fd 沒有 CLOEXEC、cancellation point、`fdopendir(O_PATH)`、`readdir` 的 `d_ino==0`、已刪除的檔。
  - 第二輪 1 項：loader 的 mprotect 失敗後，頁面留在 RW，會直接當掉。
  - 全部修好。審查用的探針：新版和不掛函式庫時相同；修正前的版本必紅。
- **trampoline 先佔測試**：讓一個依賴庫的 constructor 先動那一頁或先改 uid。
  - 新 loader：被先佔時 `on=1`；其餘情況安全關閉，沒有任何崩潰。
  - 舊 loader：被先佔時 `on=0`，紅色對照成立。
  - 修正前的函式庫遇到頁面改成 RW 時 `rc=139`（`reg-red-tblock-before-fix.log`）。
- **其他**：
  - 現役 fast9+09c 對 `proot-fp`，兩邊都不掛函式庫：0 差異。
  - 相容性：npm、pip、apt、dpkg、git、find、ls、tsc、無頭 Chromium 全部相同。
  - Electron 跑 12 秒沒有崩潰，822 次走快速通道。補丁 14 之後連跑 4 次都正常。

### 限制與下一步
- 沒做：長時間 soak、多執行緒壓力測試、熱與記憶體量測。
- 已知取捨：每個 `proot-fp` 程序都有一個固定位址的 syscall 跳板頁。能力沒有擴大（以前任何程式都能自己映射），只是 ASLR 少了一點。
- 回歸測試曾在 Chromium／Electron 階段吃光記憶體，Termux 被殺；已改成每步各自檢查記憶體門檻。
- 下一刀：
  1. 檔案不存在時自己回 ENOENT（git、python）。要擋住兩種情況：上層目錄本身就打不開，以及路徑落在 bind 的上層目錄。
  2. 處理 `.l2s`（Node）。
  3. readlinkat。
