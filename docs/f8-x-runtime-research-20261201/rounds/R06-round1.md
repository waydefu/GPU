# R06 第一輪報告｜替代架構與第一性原理（X04／X08）

標記：`既有技術`／`原創組合`／`原創實作`／`未驗證假說`。雲端結果一律 `CLOUD-x86_64-VM`。量不到寫 `null`。
工作目錄：`$F8X/work/R06/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。

## 0. 先給結論（對「從零設計是否仍選現役架構」）

**部分是，部分否。** 現役架構是「分層」：Bionic 原生做 Agent CLI（Hybrid 2.0）＋PRoot 做 glibc＋fast path 去掉熱路徑 ptrace。這個分層方向在帕累托前緣上。但「PRoot 為底、LD_PRELOAD 補洞」不是終點：

1. 我的推導與雲端靜態量測顯示，**要讓動態 glibc 程式的路徑類 syscall 完全不經 ptrace，只需要處理 Ubuntu aarch64 `libc.so.6`＋`ld.so` 內約 62 個路徑類 `svc` 站點**（共 565 個 `svc` 站點，雲端對真實 Ubuntu 24.04 arm64 libc 6 2.39-0ubuntu8.12 反組譯得出）。這比 LD_PRELOAD 符號攔截（要列舉所有名稱、含相容符號）覆蓋面更完整、更便宜。
2. **LD_PRELOAD 有已證實的覆蓋缺口**：以舊 glibc 編譯的二進位（pip wheel、官方預編 Node、本機 python3.13）呼叫相容符號 `__xstat/__lxstat/__fxstatat`，不經過 `stat/lstat` 這些名稱。雲端實測 python 的 483 次 stat 一次也沒被名稱攔截命中。
3. **repo 裡完全沒有評估過 AVF（Android Virtualization Framework）VM 路線**（全倉庫 grep：0 筆）。它是唯一能把翻譯成本降到 0 且相容性 100% 的路線，是否可用取決於裝置，可用唯讀指令幾分鐘確認（見實機任務包 P1）。
4. 我**不**主張淘汰 PRoot：static／Go／Rust-musl／未知二進位仍需要 ptrace 當最後一層後備。我主張的是**把 ptrace 從「基底」降為「最後一層後備」**。

---

## 1. 研究範圍與技術模型

### 1.1 需求反推
使用者要跑：Claude Desktop／Cursor 類 Electron（glibc、Chromium、GTK3）、Claude Code（Node／Bun）、Codex（Rust，官方多為 musl 靜態）、Hermes、git、node/pnpm、python、XFCE、瀏覽器。能不能「不翻譯」取決於程式屬於哪一類：

| 類別 | 代表 | 執行期需要翻譯？ |
|---|---|---|
| A. 可用 Bionic 重編 | git、python、node、rust（android target） | 不需要（Termux 原生；Hybrid 2.0 已做） |
| B. 動態 glibc、只能用現成二進位 | Electron、Chromium、Ubuntu apt 套件、官方 Node | 需要（路徑 `/usr`、`/etc`、`PT_INTERP`、`/bin/sh`、`/usr/bin/env`、偽 root） |
| C. 靜態／Go／自帶 libc | codex musl 版、Go 工具、Bun 編譯檔 | 需要，且不能靠 libc 攔截 |
| D. 需要真 kernel 功能 | namespace、Docker、binfmt、cgroup、FUSE | 任何翻譯層都做不到；只有 VM 能 |

### 1.2 成本從哪來
一次被翻譯的 syscall 成本 = 「把控制權交給翻譯者的機制成本」＋「翻譯邏輯成本」＋「原本的 kernel 成本」。工作負載總時間：

```
T = T_cpu + Σ_i N_i · ( c_native(i) + c_mech(tier(i)) + c_xlat(i) )
```

其中 `N_i` 為該類 syscall 次數、`tier(i)` 為該次所走機制。**機制成本是 4 個數量級的階梯**（裝置數字來自事實表 B/C；雲端為我量的 x86，`CLOUD-x86_64-VM`，持 `flock` 鎖，單次執行 n=100000，mechbench 的 `selftest` 已 PASS，原始輸出 `mech_ladder.txt`）：

| 機制 | 裝置（事實表） | 雲端 p50（x86） | 備註 |
|---|---|---|---|
| 原生 syscall（stat） | ≈3 µs（git status 每檔，含工作） | 0.53 µs（3 次：531／878／527） | 雲端為單純 `newfstatat` 迴圈 |
| 程序內函式攔截（LD_PRELOAD／libc 站點 stub） | null（未量） | null（未量） | ASC-Hook 論文自述 ≈33 ns/次（AArch64，**未驗證**，見 §2 先前技術） |
| `SECCOMP_RET_TRAP`＋程序內 SIGSYS | 2.46 µs | 1.69 µs（1691／1717／1685） | 原生下；PRoot 下變 38.6 µs 且結果被吃 |
| `SECCOMP_RET_USER_NOTIF` | 35.7 µs | 29.6 µs（中位；32.5／26.4／29.6） | 與 ptrace 同量級 |
| ptrace（seccomp 單 stop） | 30–38 µs／stop；一次 fstat 62.8 µs | 27.4 µs（中位；31.4／25.1／27.4） | 雲端的 `-secc` 單 stop |

排序在兩台機器上一致：**程序內 < SIGSYS（約 5×原生）≪ USER_NOTIF ≈ ptrace（約 60×原生）**。USER_NOTIF 沒有比 ptrace 好（與前輪 NO-GO 一致；R07 這點我不挑戰）。雲端 3 次執行（每次 10 萬 ops，各持鎖），p50 的中位數；p99 與 max 有尖峰；結論只用「數量級排序」，不用絕對值。

### 1.3 工作負載的 syscall 構成（雲端結構量測：次數，不是計時）
指令：`$W/cov.sh <name> <cmd>`（內部 `strace -f` 計次，同時用 `LD_PRELOAD=cov.so` 計「經 libc 公開名稱」的呼叫數）。repo 為 `$F8X/lab/repo`（8,700 檔）。原始輸出：`cov_results.txt`、`st.*.txt`、`cov.*.txt`。

| 工作 | 總 syscall | 路徑類（newfstatat+openat+access…） | 其中經 PLT 名稱被攔到 | 其餘（非路徑） |
|---|---|---|---|---|
| `git status --porcelain` | 13,003 | ≈10.3k（9403 stat＋840 open＋21 access） | ≈10.2k（lstat64 9324、stat64 25、open64 236、opendir 584、fopen64 11、access 20） | ≈2.7k（getdents64 1168、fstat 615…） |
| `git grep -c -I main` | 64,763 | ≈18.0k（openat 9305＋stat 8719） | ≈18.0k（open64 9274、lstat64 8683…） | ≈46k（read 等） |
| python3.13 `import asyncio,ssl,json,http.client` | 1,883 | ≈650（stat 483＋openat 156…） | **≈135（僅 open64／opendir／fopen64）；stat 483 次零命中** | ≈1.2k |
| node `require('fs','http')` | 679 | 約 42（openat 17、fstat 24…） | 10 | ≈640 |

重點：
- git 這類「規矩」的程式，PLT 攔截接近 100% 命中。**但 python3.13（相容符號）的 stat 完全漏掉。** 查證：`nm -D python3.13` 顯示它引用 `__xstat@GLIBC_2.2.5`、`__lxstat`、`__fxstatat64@GLIBC_2.4`。aarch64 的 Ubuntu `libc.so.6` 同樣匯出 `__lxstat@@GLIBC_2.17`、`__fxstatat@@GLIBC_2.17`（見 §1.4 反組譯符號清單），而 aarch64 的 ABI 基線就是 2.17，**manylinux2014_aarch64 wheel、官方 Node arm64 預編檔多半用這些舊符號**（此點推論，未對具體套件逐一驗證）。
- 我第一版攔截器漏了 `stat64/lstat64/fstatat64`（git 以 `_FILE_OFFSET_BITS=64` 編，呼叫這些名稱），第一次執行結果顯示 git 的 lstat 零命中，是**工具錯誤**；錯誤版本原始碼留在 `cov_v1_missing64.c`，修正後版本 `cov.c`。這同時示範了「符號列舉式攔截」容易漏：我這個專心做事的人都漏了一次。

### 1.4 libc 內的 `svc` 站點普查（雲端靜態分析，確定性，無計時）
來源：`http://ports.ubuntu.com/ubuntu-ports/pool/main/g/glibc/libc6_2.39-0ubuntu8.12_arm64.deb`（與裝置 rootfs 的 Ubuntu 24.04／glibc 2.39 同系，**具體 patch 版號與裝置是否一致：未驗證**）。腳本 `svc_census.py`、`svc_paths.py`；輸出 `svc_census.out`；反組譯檔 `arm64/*.dis`。

| 檔案 | `svc` 站點 | 靜態可解 syscall 號 | 動態 x8（如 `syscall()`） | 路徑類站點 | 不同 syscall 號 |
|---|---|---|---|---|---|
| `libc.so.6` | 517 | 510 | 7 | **52**（openat 8、newfstatat 4、statx 1、readlinkat 2、faccessat 3、execve 1、execveat 2、getcwd 1、chdir 1、unlinkat 3、renameat 3、mkdirat 2、symlinkat 2、linkat 2、fchmodat 2、fchownat 3、utimensat 2、statfs 1、xattr 類 7、mount 1…） | 257 |
| `ld-linux-aarch64.so.1` | 48 | 48 | 0 | **10**（openat 5、readlinkat 1、execve 1、faccessat 1、newfstatat 1、getcwd 1） | 29 |
| `libm.so.6` | 0 | — | — | — | — |

- 最大宗的 syscall 號是 98（futex）78 站、135（rt_sigprocmask）21 站——**非路徑，與翻譯無關，不需動**。
- `svc` 之後 100% 是 `cmn x0,#4095`＋`b.hi／b.cs／b.ls`（或 `mov`＋`cmn`）：glibc 的 errno 判斷樣式。**stub 只要保證「除 x0 外暫存器與原 svc 相同，回到 site+4」即可，不必管旗標**（`svc` 之後的 `cmn` 會重設旗標）。這是可行性的關鍵，也是 ASC-Hook 一般化所需處理的 x8 與 lr 問題在 glibc 這個特例下大幅簡化的原因。（lr 在 wrapper 中是活的，所以 `bl` 不能用，需 `b stub` 加 `b site+4`；一站一個 stub。）
- 另一結果：`ld.so` 本身 48 站，涵蓋啟動期呼叫的 syscall 號：`17 25 48 56 57 61 62 63 64 66 67 78 79 80 94 96 98 99 103 134 160 167 172 214 215 221 222 226 293`（arm64 號；293＝rseq，99＝set_robust_list，96＝set_tid_address，160＝uname，167＝prctl，214＝brk）。**事實表指出「確切是哪個 syscall 讓 glibc 啟動被殺」repo 無證據**；這份名單縮小了嫌疑範圍（`rseq=0` 已排除 293），見 P2。

---

## 2. 盲點清單

| # | 盲點 | 證據 | 為何既有工作沒看到 |
|---|---|---|---|
| B1 | **AVF／pKVM VM 路線從未評估** | 全倉庫 `grep -i "AVF\|pKVM\|virtualization\|Linux Terminal\|/dev/kvm"` 在 `*.md` 為 0 筆。公開資料：第三方 app 以 `adb shell pm grant … android.permission.MANAGE_VIRTUAL_MACHINE` 取得建 VM 權限（Podroid、koiTerminal 等專案做法），需裝置宣告支援非保護 VM；Qualcomm 稱 Gunyah 可作 AVF 後端（2024-01 文章，現況不明）。 | 專案一開始就把「非 Root、app UID、無 `/dev/kvm`」當成前提，沒有查「AVF 是否為不需 root 的官方路徑」。ADB lane 已存在（`f8-adb-port`），所以 `pm grant` 技術上本就在專案能力內。 |
| B2 | **LD_PRELOAD 符號攔截有結構性覆蓋缺口** | §1.3：python3.13 的 483 次 `stat` 零命中；原因為相容符號（`__xstat` 等）。另有：靜態檔、`dlopen(RTLD_DEEPBIND)`、libc 內部直呼叫（事實表「未涵蓋」已列）。 | 事實表只看到 glibc 內部呼叫與靜態執行檔兩類缺口，沒看到「**公開但舊名稱**」第三類，因為 Termux Bionic 對照組與 Ubuntu 24.04 套件都用新符號。 |
| B3 | **攔截面積比想像小，卻以最貴的粒度在做** | §1.4：真正需要換掉的 `svc` 站點約 62 個；LD_PRELOAD 要實作 stat 族、open 族、DIR、`syscall()`…並與 BPF 放行 IP 配合。 | 設計從「函式」切入（使用者可見的 API 名稱），而不是從「特權指令站點」切入（真正跨界的地方）。後者小一個數量級。 |
| B4 | **「node 理論上限 290/757 ms」只在『不改 PRoot 模型』下成立** | 事實表 C：剩餘 stop 為 brk/mremap、`get*id`、`set_robust_list`、getcwd、`.l2s`。這幾個全是 libc 內 `svc` 站點（`brk` 在 libc.so.6 的 `__brk`、`getuid` 等於 `svc` 站點；`getcwd` 也有站點，見 §1.4）。在 libc 站點層可就地回答，不需 stop。 | 上限是「去掉所有剩餘 stop」的假設值，但沒人問過「剩餘 stop 能否由程序內回答」。 |
| B5 | **翻譯成本與 Electron 實際成本結構可能無關** | Electron 熱點是 futex／mmap／epoll／ioctl（非路徑）；kompat-lean 已把 futex 降到 0.2 µs。事實表 E 顯示 Electron GPU 無收益、重點在 tracer 競爭與記憶體。 | 所有基準都以路徑密集的 git／走訪為主，Electron 的穩態成本分解（CPU／記憶體換出／I-O／tracer）沒做。 |
| B6 | **「glibc 原生」被當成一個選項，但它其實是 3 個獨立子問題** | (a) 啟動被 app seccomp 殺（未知 syscall）；(b) 路徑重定位（`/usr`、`/etc`、`/bin/sh`）；(c) 偽 root。事實表 A 寫「Hybrid 3.0 要改 glibc」但沒分離。 | 三者放在一起評，得到 NO-GO／CONDITIONAL；分開評則 (a) 是一次性小工程、(b)(c) 正是 §1.4 的 62 站。 |
| B7 | **遠端執行當成對立面而非「粗粒度卸載」** | 事實表 D：已有 f8-offload 把 Bash 指令分到獨立 tracer，但從未評估把「大任務（測試、建置、索引）」送去別的機器。 | 手機 sustained 熱降頻（>85 °C，cpu6 掉到 2.23 GHz）是硬約束，但被視為環境常數。 |

---

## 3. 候選假說

### H1｜Tier-1 改為「libc 站點分派」（In-libc syscall-site dispatch），LD_PRELOAD 降為過渡
**1. 盲點與問題**：B2、B3、B4。動態 glibc 程式的路徑類 syscall 在現役仍會因名稱列舉不全／相容符號／libc 內部呼叫而落入 ptrace。
**2. 根因**：fast path 設計單位是「API 名稱」，攔截點在使用者與 libc 之間；而真正的特權邊界是 libc 內的 `svc` 指令。
**3. 可被反駁的假說**：把 Ubuntu aarch64 `libc.so.6`＋`ld.so` 的約 62 個路徑類站點（加 `syscall()` 通用站與 `brk/getuid/getgid/getcwd` 等少數非路徑站）改成 `b stub`（或以原始碼層 macro 取代重編），可讓**動態 glibc 程式零 ptrace stop 地執行路徑類 syscall**，且在相同 8.7k 檔 repo 上 `git status`／`git grep`／`python import`／`node` 比現役 fast path 再快。
**會推翻它的結果（任一）**：
  - (a) 以 `SECCOMP_RET_TRAP`（或 ptrace 計 stop）對「站點以外的 IP」放行表外的路徑類 syscall，在 git／node／python／Electron 啟動各一次的工作負載中，**漏網次數 >0 且來源非 static／Go**（代表還有站點沒涵蓋，例如 IFUNC 內聯、vDSO、內嵌於 libpthread 的獨立副本）。
  - (b) 裝置上 `git status` 相對現役 fast path（8.8×）加快 <1.2×，或 `node` 載入 eslint 場景 <1.15×（現役 1.33×）。
  - (c) Electron 在 patched libc 下無法啟動或穩態行為與現役不一致（含 `fake_id0`、`/proc/self/*` 表現）。
  - (d) patched libc 使 `dpkg --verify libc6`／`apt upgrade libc6` 流程不可維護（見 §8 失敗條件）。
**4. 技術性質**：
  - 程序內 syscall 攔截、`svc` 二進位改寫：`既有技術`（zpoline、lazypoline、SaBRe；AArch64 為 [ASC-Hook arXiv 2412.05784](https://arxiv.org/html/2412.05784v2)；他們的工作是通用二進位；一位第三方審稿評論稱其假設 x8 在跳轉後仍有效、不一定成立，**一家之言**）。
  - LD_PRELOAD 路徑翻譯、fakechroot：`既有技術`。
  - 「僅改 glibc 的路徑類站點、把 PRoot 縮為 static／Go 後備、並以 `dpkg-divert` 管理替換」放進 Android 非 root PRoot 工作站：`原創組合`（**先前技術查證：只查了上述 4 個專案，未查 Android 專用實作；不宣稱首創**）。
  - 站點 stub 與 `ld.so` 啟動修補：`未驗證假說`。
**5. 理論上限與成本模型**：
  `T_path ≈ N_path · (c_native + c_stub + c_xlat)`，`c_stub ≈ 0.03 µs`（ASC-Hook 自述，未驗證）、`c_xlat`＝程序內 `resolve()`＋`O_PATH`/readlink 驗證（現役 `libf8fp` 內已有，量不到寫 `null`；以實作的 `resolve()` 兩次 syscall 估，約等於 2 次原生 syscall＝≈6 µs，這個估計**偏悲觀**，會讓 `c_xlat` 變成主導）。
  代入 git status（N_path≈10.3k）：現役 fast path 實測 8.8×（≈58 ms 推導自 514/8.8）；原生 26.8 ms；在 `c_xlat≈2·c_native`＝6 µs 的悲觀估計下，stub 方案 ≈ 26.8＋10.3k×(0.03+6)µs ≈ 89 ms（比現役慢，因為驗證成本主導）；若 `c_xlat` 用 dentry-cache 降到 ≈0.3 µs（H1 的實驗必須量），則 ≈ 26.8＋3 ≈ 30 ms（約 17×）。**所以 H1 的上限不是機制，而是 `resolve()` 的驗證成本；這點與 R02／R03 的快取結論聯動。**
  也就是說：**H1 本身不保證比現役 fast path 快；它保證的是「覆蓋完整性」與「去掉剩餘 stop（brk/get*id）」，速度要看 `c_xlat`。**
**6. 最小原型（兩階，不需手機即可先做第一階）**：
  - 階 1（雲端，功能）：在 x86_64 對 Ubuntu 24.04 glibc 2.39 原始碼（`apt source libc6`）改 `sysdeps/unix/sysv/linux/x86_64/sysdep.h` 的 `INTERNAL_SYSCALL` 對路徑類號改走 `__f8_dispatch`，重編 libc（一次重型建置，需 `flock .build.lock`，約數十分鐘），跑 `git status` 比對輸出一致，並以 seccomp-by-IP 證明「站點外零漏網」。紅色對照：**原版 libc 同一檢查必須「漏網>0」**（否則檢查不會失敗，不算對照）。
  - 階 2（aarch64 交叉編譯，只檢查建置與 §1.4 普查）：`gcc-aarch64-linux-gnu` 交叉建置，對產物重跑 `svc_paths.py`，要求「原始路徑類 `svc` 站點＝0」。無法在雲端執行（沒有 ARM64）；執行驗證在手機。
**7. 正向／負向／差異測試**：正向：輸出 SHA 與 PRoot 版一致；負向（應紅）：靜態 `busybox`／Go 程式在 Tier-1 下 stat 必須看到 host 路徑（證明 Tier-1 管不到它，不是「通過」，而是**路由器必須把它送回 PRoot**——此項的紅色對照同時驗證 H2）；差異：patched libc vs LD_PRELOAD fast path vs 現役，同一 8.7k repo 三方交錯。
**8. 相容性與失敗條件**：靜態／Go／musl 完全不受益；`ld.so` 被替換等於改信任根（須先在隔離前綴）；glibc 更新時需重打補丁（`dpkg-divert`＋post-invoke 重生成，且版本不符時必須「失敗關閉」退回現役）；若 Ubuntu 為 `libc6` 發布新 patch 版，站點數與偏移改變；若偏好 W^X：離線改檔不需執行期 `mprotect`，因此**不依賴 SELinux execmem 行為**（此點優於程序內執行期改寫，但裝置 SELinux 對 app 不明確，**未驗證**）。
**9. 可重現實驗**：見階 1／2；裝置端見任務包 P3。
**10. 回退與淘汰**：還原 `dpkg-divert`；任一反駁條件成立即淘汰，退回現役 fast path 並把 §1.4 普查當 coverage 稽核工具留用。

### H2｜按二進位分級的「攔截階層路由器」（Tier Router）
**1. 問題**：同一個 rootfs 內有 A/B/C 三種程式，現役用同一種機制（ptrace＋部分 LD_PRELOAD）對待；選錯代價是「Sprout 看到真 UID」型的靜默錯誤。
**2. 根因**：分類資訊（靜態／動態、glibc 版本符號需求、Go buildinfo）在 `execve` 當下就能取得，卻沒有被用於選機制。
**3. 假說**：在 `execve` 時以 ELF 標頭（`PT_INTERP`、`DT_NEEDED`、`.note.go.buildid`、是否引用 `__xstat` 類相容符號）就能 ≥99% 正確分流到 Tier-1（程序內）／Tier-2（SIGSYS＋IP 放行，成本 ≈2.5 µs）／Tier-3（ptrace 全量）。**反駁**：在 rootfs 內全部可執行檔（數千個）上，分類器與「實際行為探針」（以 ptrace 觀測到的路徑類 syscall 是否都被 Tier-1 吃到）不一致率 >1%，或任一誤分類導致靜默錯誤（輸出與 PRoot 版不同）。
**4. 性質**：ELF 分類本身是既有技術；「以分類結果切換翻譯機制」是 `原創組合`（未查證）；可持久化決策（以 `(dev,ino,mtime)` 為鍵的 `.f8route` 表）屬 X08 自我分析：`未驗證假說`。
**5. 上限**：單一程序啟動多一次 `pread` ELF 標頭（≈ 數 µs 量級，量不到寫 `null`）；收益＝避免全部程式承擔最貴機制。
**6. 最小原型**：離線掃描整個 rootfs（雲端可直接做：對 Ubuntu 24.04 amd64 rootfs 掃 ELF，統計 static／Go／相容符號比例；aarch64 以 arm64 deb 解包同做）。**這個統計我還沒跑**（見 §7）。
**7. 測試**：紅色對照＝靜態 busybox 在 Tier-1 下必須被抓出（若分類器放過，stat 會看到 host fs）。
**8. 失敗條件**：分類不確定 → 失敗關閉到 Tier-3。
**9. 方法**：掃描→抽樣 200 個二進位以 `strace -f -c` 驗證分類。
**10. 回退**：路由表刪除＝全部回 Tier-3（現役行為）。

### H3｜AVF VM 作為 Tier-V（相容性最高、翻譯成本為 0；先查可行性，不做建置）
**1. 問題**：D 類需求（namespace、Docker、binfmt、cgroup）任何翻譯層都做不到；VM 是唯一出路。
**2. 根因**：專案前提「非 root＝無 `/dev/kvm`＝無 VM」從未查證 Android 16 的 AVF。
**3. 假說**：POCO F8 Ultra（HyperOS OS3，Android 16）若 `ro.boot.hypervisor.vm.supported=1`（或 `ro.boot.hypervisor.protected_vm.supported`）且 `/apex/com.android.virt` 存在，則可以 `adb shell pm grant <pkg> android.permission.MANAGE_VIRTUAL_MACHINE` 讓第三方 app 建立 Linux VM（Podroid／koiTerminal 類做法）。**反駁**：任一屬性缺失、APEX 缺失、或 grant 被 `SecurityException` 拒絕 → 假說被推翻，H3 淘汰。
**4. 性質**：`既有技術`（AVF、crosvm、Linux Terminal app、Podroid／koiTerminal）；整合到本專案：`原創組合`（未查證）。
**5. 成本模型**：VM 內 syscall＝原生（≈0.5–3 µs），但付三筆新稅：①VM 常駐記憶體（本機 MemAvailable 閒置僅 ≈2.7–3.2 GiB、ZRAM 已用 56–57%，VM 預留記憶體與 Android 搶，**很可能是致命傷**）；②GPU：無 KGSL 直通，預期只有 virtio-gpu 軟光柵（未驗證）；③與 Termux:X11／Android 檔案系統的橋（virtiofs／9p／網路；未驗證）。
**6. 最小原型**：**不建置**。第一步只做 3 條唯讀指令（任務包 P1）。
**7. 測試**：紅色對照＝在 Stable 以外、不改任何 package 的情況下，`pm grant` 對沒宣告該權限的任意 package 必須失敗（證明檢查有效）。
**8. 相容性／失敗**：記憶體（VM RAM 固定預留）、熱（兩層 kernel）、App 生命週期（Terminal app 被殺 VM 就沒）、Xiaomi 是否砍掉 virt APEX。
**9. 方法**：P1 唯讀；若全過再寫 P1b（安裝 AVF 範例 app 於實驗 package，**需另行授權**，因為會授予新權限，屬放寬權限面的變更）。
**10. 回退**：`pm revoke`＋移除 app；P1 失敗則整條淘汰。

### H4｜粗粒度遠端卸載（Coarse offload），非逐 syscall
**1. 問題**：手機 sustained 熱降頻（>85 °C，prime 核掉到 2.23 GHz）讓長任務（建置、測試、索引）成本高。
**2. 假說**：工作量 `W`（CPU 秒，手機基準）超過損益點即應卸載：`W/s_phone > RTT + D/B + W/(s_phone·k)`，其中 `k`＝雲端相對加速、`D`＝需同步資料、`B`＝頻寬、`RTT`＝往返。**反駁**：典型 Agent 任務 `W` 小於損益點（例如 `git status` 之類 ≤1 s 工作永遠不值得），或同步成本把 `k` 吃光。
**4. 性質**：`既有技術`（遠端建置、devcontainer、remote dev）；對本專案：僅是選項，**不宣稱原創**。
**5–10**：第一輪簡略：最小原型＝一個 `f8-offload-remote` 外殼（不實作），實驗＝在 4 類任務上量 `RTT`、`D/B` 與雲端／手機時間比；`k` 在雲端 x86 與手機 ARM 之間不可直接比（`CLOUD-x86_64-VM` ≠ 手機），**所有 `k` 值＝`null`，須實機＋實際遠端**。**失敗條件**：隱私／離線需求不允許；回退：不啟用。

---

## 4. 雲端實驗紀錄

| # | 目的 | 指令（摘要） | 樣本 | 持鎖 | 原始檔 | 紅色對照 | 結果 |
|---|---|---|---|---|---|---|---|
| E1 | 機制階梯（x86 相對排序） | `flock $F8X/lab/.bench.lock $F8X/mech/f8x-mechbench -n 100000 -c 0,1 native sigsys unotify-cont ptrace-secc` | 3 次執行×10 萬 ops（皆持鎖，已全部收編） | 是 | `mech_ladder.txt` | `selftest` 全 PASS（含 unotify-emul／ptrace-xlat，會變紅） | p50 三次：native 531／878／527、sigsys 1691／1717／1685、unotify-cont 32462／26386／29590、ptrace-secc 31446／25056／27421 ns。一次 `NOTIF_RECV: No such file or directory` 警告，對應 `unotify-emul`／選項重複載入的行為，不影響已報結果（該行出現在 `unotify-cont` 之前；未深究，`INVALID` 的可能性不排除，所以 **unotify 數字僅作旁證**）。 |
| E2 | arm64 libc `svc` 站點普查 | 下載 `libc6_2.39-0ubuntu8.12_arm64.deb`、`dpkg-deb -x`、`aarch64-linux-gnu-objdump -d`、`svc_census.py`／`svc_paths.py` | libc.so.6、ld.so、libm（各 1 份） | 不需（無計時） | `svc_census.out`、`arm64/*.dis` | 紅色對照＝`libm.so.6`（理論應為 0 站點，結果 0，普查沒有亂報）；另第一版腳本因暫存器寫法（只匹配 `w8`）解出 0 個號，已修正為 `[wx]8` 後重跑（錯誤版本未保留獨立檔，修正在 `svc_census.py` 第 17 行） | 565 站；路徑類 62；全部 `svc` 後接 errno 判斷樣式；7 站動態 x8 |
| E3 | PLT 名稱攔截覆蓋率（結構） | `cov.sh` 同時 `strace -f` 計次與 `LD_PRELOAD=cov.so` 計次 | 各工作 1 次（計次為確定性，不需重複） | 不需（無計時） | `cov_results.txt`、`st.*.txt`、`cov.*.txt`、`cov.c`、`cov_v1_missing64.c` | 錯誤版本（漏 `*64` 名稱，git lstat 顯示 0）被保留；python 相容符號案例即「應紅的案例」：名稱攔截計數為 0 而 strace 為 483，證明偵測能抓出缺口 | git／grep 接近完整；python 的 stat 0/483；node 因路徑類 syscall 本就少而無差異 |

**未量**：任何 in-libc stub 的實際耗時（`null`）、`resolve()` 成本（`null`）、Electron（雲端無圖形且未安裝）、arm64 實際執行（無 ARM64）。

---

## 5. 實機任務包草稿（本研究不執行）

**P1｜AVF 可行性（唯讀，約 2 分鐘）**
- 目的：判定 H3 是否一開始就死。
- 指令（Termux 端，經 `f8-adb-port` 探得的 5038 lane；測完 `adb -P 5038 kill-server`）：
  `adb -P 5038 shell getprop | grep -i -E 'hypervisor|virt'`；`adb -P 5038 shell pm list packages | grep -i virtual`；`adb -P 5038 shell ls /apex | grep -i virt`；`adb -P 5038 shell ls -l /dev/kvm`（預期 EACCES／不存在，僅作記錄）。
- 控制變因：不安裝、不授權、不碰 `com.termux.x11`／`:1`。
- 預期：若 `ro.boot.hypervisor.vm.supported=1` 且 `com.android.virt` 存在，H3 存活。
- 失敗條件：無屬性或無 APEX → 淘汰 H3，結論寫入事實表。
- 回退：無（唯讀）。

**P2｜找出讓 glibc 啟動被殺的 syscall（只在實驗前綴）**
- 目的：把 B6(a) 從「未知」變成「已知」。
- 指令：在 Termux（非 PRoot）用 Termux 的 `strace`（若無，改用自寫 20 行 ptrace 追蹤器；二者都只對自己啟動的子程序）：`strace -f -o /data/data/com.termux/files/usr/tmp/f8x-p2/log.txt <ubuntu-rootfs>/usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1 <ubuntu-rootfs>/usr/bin/true`。
- 預期：最後一行是被 SIGSYS 殺前的 syscall 名稱／號。對照 §1.4 `ld.so` 名單縮小候選。
- 失敗條件：strace 被 app seccomp 擋（回報 `INVALID`，不是 FAIL）。
- 回退：刪除 `f8x-p2/`。

**P3｜H1 裝置驗證（需先完成雲端階 1／2；另行授權）**
- 目的：在隔離前綴驗證 patched libc。
- 指令：把 patched `libc.so.6`／`ld.so` 放到 `<實驗前綴>`，以 `ld.so --library-path` 啟動（**不替換現役 rootfs**，不使用 `dpkg-divert`）；跑 `git status`（8.7k 檔 repo）、`node` eslint 載入、`python import`，三方交錯（現役／LD_PRELOAD fast path／patched），n≥5，另以 `SECCOMP_RET_LOG` 或 ptrace 計「站點外」路徑類 syscall。
- 控制變因：平衡電源模式、同一核集合（事實表指出綁核會改變排序，**不要綁核**）、同一 repo、`GIT_OPTIONAL_LOCKS=0`、`core.checkStat=minimal`。
- 預期：漏網＝0（非 static）、相對現役 ≥1.2×，否則 H1 淘汰。
- 失敗條件與回退：同 H1 §8、§10。

---

## 6. 我想挑戰其他領域研究員的問題

- **R01（OS／Runtime）**：你的相容層方案是否有一份「路徑類 syscall 的**完整站點**清單」而不是「函式名稱清單」？§1.3 顯示 python3.13 在舊相容符號下完全繞過名稱攔截；`libf8fp` 是否涵蓋 `__xstat` 系？有沒有人在 aarch64 實測 Ubuntu 24.04 套件中「以舊 ABI 編譯」的二進位比例？
- **R02（編譯器）**：H1 的瓶頸是 `resolve()`（`O_PATH`＋readlink 證明沒跨 symlink）。能否預計算（唯讀 rootfs 層為不可變，可離線算出 dentry 表／negative cache）把 `c_xlat` 壓到 <0.3 µs？這會直接決定 H1 值不值得做。
- **R03（微架構）**：事實表說綁核會改變機制排序。請量「程序內 stub（無 syscall）」與「SIGSYS」在 big／prime 核之間的差異；`resolve()` 的 2 次 syscall 在 big 核上到底是多少 ns？
- **R04（GPU）**：若走 AVF（H3），GPU 只有 virtio-gpu，**GPU 路徑是否仍有任何價值**？XFCE-NOTEL-01 已顯示 2D GPU 無淨收益，這是否讓「VM＋軟光柵」變成不吃虧？
- **R05（AI Agent）**：你的工作負載清單中，有多少是 C 類（靜態／Go／musl）？因為 H1 對它們無益；Codex 官方 musl 靜態檔、Bun 編譯檔是否真的在實際日用清單？
- 另對所有人：請不要把 USER_NOTIF 當作新方案；我的雲端 E1 與裝置數字都顯示它與 ptrace 同量級（前輪 NO-GO 站得住）。

---

## 7. 誠實界限

- **沒有任何 aarch64 實際執行**。§1.4 的站點數是靜態反組譯；我沒有證明「把 `svc` 換成 `b stub` 的 stub 在所有站點都能安全回到 site+4」（尤其是 `clone`／`vfork`／`rt_sigreturn`／`_Fork` 這類特殊站點，我未逐一檢視；`__clone` 與 `_Fork` 在函式清單內，必須**例外處理**，這會是實作難點）。
- 我的「路徑類站點 62 個」依賴「回溯 12 條指令內的 `mov x8/w8, #imm`」啟發式；7 站動態 x8 未分類；**可能有漏算或誤判**（例如號碼透過 `mov` 的暫存器間接設定）。
- `c_stub≈33 ns` 來自 ASC-Hook 論文自述，我沒量、沒複現。
- H1 在 `c_xlat` 悲觀時**比現役慢**（§3 H1.5）；我並未證明它更快，只證明了覆蓋面與消除剩餘 stop 的可能。
- E1 只有一次執行；`NOTIF_RECV` 警告的原因未查清，unotify 數字僅供旁證。
- AVF 搜尋結果沒有任何一筆證明「非 Pixel 的 Qualcomm 機種可用」；H3 完全取決於 P1。HyperOS 是否內建 `com.android.virt`：`null`。
- 未查證的先前技術：SaBRe／syscall_intercept 的 aarch64 支援（WebSearch 只在論文中提及）；libc 原始碼層攔截的現成專案。**不宣稱首創。**
- 未做：Ubuntu 全 rootfs 的 ELF 分類統計（H2 的最小原型）、Electron 穩態成本分解、遠端卸載任何數據。
- 沒碰 Stable `:1`、沒改 `/home/user/GPU`、沒改現役部署；所有檔案都在 `$F8X/work/R06/`。
