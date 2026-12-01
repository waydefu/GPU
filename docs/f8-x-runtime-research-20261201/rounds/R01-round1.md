# R01 第一輪報告｜作業系統與 Runtime（Sonnet 5.5）

標記：`CLOUD-x86_64-VM` = 雲端實測（只回答機制與相對排序）；`推導` = 由既有紀錄計算；`假說` = 未驗證。所有雲端原始檔在 `$F8X/work/R01/`。

## 1. 研究範圍與技術模型

**核心問題**：哪些 Runtime 成本能從架構上消除，而不是局部加速？

**成本模型**（裝置數字取自事實表 B/C，雲端數字只作相對）：

```
T_proot ≈ T_native + N_stop × c_stop + T_queue(共用 tracer)
c_stop ≈ 30–38 µs（裝置，與 handler 工作量無關）；N_stop = 被 seccomp filter 抓進 tracer 的 syscall 數
```

三種消除路徑，層次不同：
- **L0 消除「呼叫者」**：讓上層程式不再發出該 syscall（改 config／選項）。成本 0，不碰 PRoot。
- **L1 消除「模擬需求」**：PRoot 為老舊環境保留的 workaround，在 kernel 6.12 已不需要，可整個從 filter 移除。
- **L2 消除「攔截機制」**：libf8fp／fast path（已在做）。

我的主張：現役文件把剩餘 stop 當成「PRoot 內要優化的熱點」，但 **L0、L1 兩層根本沒被系統性盤點**。

**雲端實測：stop 清單**（`proot -v 5` 計 `sysenter start`，上游 `c0b2d09`，無 stat-at-enter，因此 stat 全數陷入；檔：`stops-*.txt`）：

| 工作負載 | sysenter stop 總數 | 主要構成 |
|---|---|---|
| `/bin/true` | 11 | prctl 3、openat 2、open 2、execve 1、brk 1 |
| `node -e require('fs')` | 67 | openat 16、**brk 16（24%）**、prlimit64 8、clone3 6、pipe2 4 |
| python import json/re/asyncio | 617 | stat 396、openat 131、getcwd 44、**brk 27** |
| `git status`（8.7k 檔 repo） | 10373 | newfstatat 9409、openat 842、**brk 51**、access 21、getcwd 5 |

觀察：fast9+09c 把 stat 族移出後，**brk 與 getcwd 變成「與工作量無關、與進程數成正比」的固定成本**，對 node／python 這類短命進程占比最高（node 啟動 24%）。與事實表 C「剩餘 stop：brk/mremap」吻合。

## 2. 盲點清單

**B1 PRoot 的 heap 模擬是 2015 年為 RHEL5 / Ubuntu12.04 寫的 workaround，在 kernel 6.12 無理由存在**
- 證據：`src/syscall/heap.c:35-46` 註解直接說明動機（舊 kernel 把 mapping 放在 loader BSS 之後，heap 長不大，Bash 會 abort）。現代 kernel ASLR 下不成立。`tracee->heap->disabled` 旗標早已存在（`execve/enter.c:672` 僅在 skip loader 時設）。事實表 F 列 Pons `PROOT_NO_HEAP`（brk stop 1101→0）「未移植」。
- 為何沒看到：把 brk 當成「要加速的 stop」而不是「不該存在的 stop」；也沒有人問過這個功能的歷史前提是否仍成立。
- 雲端驗證見 §4（4 種負載輸出完全一致，stop 約 −5~−26%）。**影響 mremap／brk 兩條，同時省 sysexit 一次來回。**

**B2 `.l2s`（link2symlink）大量來自 git 預設的 `core.createObject=link`，不是使用者要的硬連結**
- 證據（雲端）：在 `proot -l` 下 `git add . && git commit`（200 檔），預設模式產生 **404 個 `.l2s*` 檔＋404 個 symlink（每個 object 兩個）**；`core.createObject=rename` 為 **0**。git 以 `link(tmp, final); unlink(tmp)` 建立 loose object（strace 實證，113 次 link/unlink 對 50 檔）。
- 計時（500 檔 add+commit，持 `.bench.lock`，各 6 次交錯）：`proot -l` link 模式 1058–1207 ms（中位約 1.12 s）vs rename 模式 664–702 ms（中位約 0.69 s），**約 1.6×**。**紅色對照**：同一腳本不經 PRoot（原生），link 118–166 ms vs rename 114–141 ms，**無差異**——證明效應是 PRoot-l2s 專屬，不是 git 本身。
- 附帶：l2s 把 git object（唯讀、內容定址的核心資料）變成 symlink，使 `.git` 在「宿主側原生工具」（`f8-git`、Hybrid 2.0 原生分流）眼中是一堆 symlink 鏈，與原生分流的前提（兩側看同一份真檔）有潛在衝突——**假說**，需實機確認 f8-git 讀到的 object 是否被解成 symlink。
- 為何沒看到：把 `.l2s` 當成 PRoot 的內部成本，沒有追問「是誰在呼叫 link()」。事實表只記 pnpm（498/385 次），pnpm 的 store→node_modules 硬連結同理（pnpm `package-import-method=copy|clone-or-copy` 為既有設定，**本輪未在雲端驗證**，雲端 pnpm 可裝但沒時間跑）。

**B3 glibc 啟動被 app seccomp 殺的「確切 syscall」是可以直接觀察的，不需要推論**
- 證據：雲端 `strace` 顯示 `ld-linux ... /bin/true` 全部 syscall 僅 `mmap/openat/mprotect/read/pread64/fstat/set_tid_address/set_robust_list/rseq/prlimit64/access/brk/munmap/close/arch_prctl(x86)`；bash 另加 `getrandom/uname/getpgrp/rt_sigaction…`。事實表已證 `glibc.pthread.rseq=0` 無效，且這些 syscall 在 PRoot 下（同一個 app filter 之上）全能運行。
- 推論（**假說，未驗證**）：既然同一組 syscall 號在 PRoot 下能跑，原生被殺的原因更可能是 (a) PRoot 在 enter 時改寫／ENOSYS 掉的 syscall（`faccessat2`、`openat2`、`statx`、memfd 類，PRoot 的 filter 表有 `faccessat2`、`statx`），或 (b) `execve` 的直接 loader 路徑差異（PRoot 用自己的 loader 而不是 kernel 載入 `ld.so` 當 interpreter）。不是 rseq。
- 關鍵：**SIGSYS 的 `siginfo.si_syscall` 直接給出被殺的號碼**。雲端已實作 `sigsys-probe.c`（ptrace 取 SIGSYS 的 signal-delivery-stop，印 `si_syscall`／`si_call_addr`），紅色對照成功（封鎖 rseq→印 334，封鎖 prlimit64→印 302，無 filter→exit 0）。若 Android filter 是 `SECCOMP_RET_TRAP`（SIGSYS 可追蹤，事實表 rc −31 與此一致）則實機一次就得到答案；若是 `KILL_PROCESS`，tracer 拿不到 si_syscall（雲端同樣驗證：KILL 版只回報被 signal 31 殺）——這本身也是判別資訊。見 §5 任務包。
- 為何沒看到：前人把它當成「環境事實」接受，改用繞道（PRoot）而不是量出根因。若根因只是一兩個 syscall，**原生 glibc 路線 R14／B 的可行性就從「不可能」變成「可以用 LD_PRELOAD／補丁 ld.so 繞過一個 syscall」**，這是 X04 的決定性資訊。

**B4 getcwd 與 get*id 是「PRoot 要維持虛擬根的語意」造成的，不是 kernel 問題**
- getcwd：在 `-r /` 的雲端也被陷入（python import 44 次）。PRoot 自己維護 `tracee->fs->cwd`，getcwd 的答案本可由 tracee 端 cache 決定。現有 fast path 的補丁 11（cwd-sync）已走這個方向。
- 結論：這兩項屬 L2（libf8fp 層）可解，不需動 PRoot 核心；不是我的新發現，只是確認根因歸屬。

**B5 prctl/prlimit64 在 `true` 就有 5 次（11 次中占近半）**
- 這是 PRoot 對 `prctl(PR_SET_NAME 等)`／`prlimit64`（stack-size 相關）的 filter 項目（雲端見 `stops-true.txt`）。每個新進程固定成本，**對 spawn 密集負載（git、Claude Code Bash 工具）是 per-spawn 常數**。未查證它們是否可以安全從 filter 移除（需看 PRoot 對 `prlimit64` 的 handler 是為了 RLIMIT_STACK 與 loader）。標 `未驗證`。

## 3. 候選假說

### H-R01-1　移除 PRoot heap 模擬（brk/mremap 不再陷入）
1. 盲點：brk／mremap 為與工作量無關的固定 stop，短命進程占比最高。
2. 根因：2015 年為舊 kernel 寫的 workaround（`heap.c:35`）沿用至今。
3. 假說：在 kernel 6.12 + glibc 2.39 + Ubuntu 24.04 rootfs，停用 heap 模擬不改變任何程式輸出，且可移除 brk 的 filter 項。**可反駁**：任一常用負載（bash、python、node、git、Electron、apt、gcc）在停用後輸出不同、崩潰，或 brk 被另一 mapping 擋住（`ENOMEM`）；或實機上 stop 省下的時間 <1% 且低於噪音。
4. 分類：**既有技術**（上游 PRoot 有 `heap->disabled`；Pons 有 `PROOT_NO_HEAP`）。對本專案是「搬移」，不是原創；原創度為零，價值在於**確認可去除並把它變成固定基線**。
5. 上限：每進程省 `N_brk × 2 stops × c_stop`；node 啟動 16 次 brk（上述）→ 約 16×35 µs ≈ 0.6 ms（推導，裝置 c_stop）；git status 51 次 ≈ 1.8 ms/進程。相對 node 757 ms 僅 0.1%——**這是真實但很小的優化**，不是架構級；唯一架構意義是它是 **fast path 剩餘 stop 中最大的「可整類刪除」項目**（Amdahl 上限 290/757 ms 中的一小部分）。
6. 最小原型（已做，雲端）：複製 PRoot 原始碼，brk 從 filter 表刪除、`heap->disabled=true`（`tracee.c:200`、`execve/exit.c:512`）。
7. 測試：正向＝4 負載輸出 md5 相同（已做）；差異＝上游 vs noheap stop 數；**紅色對照＝尚未設計**，建議：故意在 mmap 區緊鄰 brk 處放 MAP_FIXED 欄位，確認 brk 失敗與舊版行為不同（證明測試能抓到真正的差異）。
8. 相容性風險：Android 上 Bionic 程式的 brk 行為、ASLR 與 `personality`；Termux:X11 的 libXlorie 沒用到。未在 ARM64 驗證。
9. 方法：`proot -v 5 … | grep -c "sysenter start"`；hyperfine。
10. 回退：恢復補丁前版本；若實機任一應用異常即淘汰。

### H-R01-2　以 git 設定而非 PRoot 修改消除 l2s 熱點（`core.createObject=rename`）
1. 盲點：B2。
2. 根因：git 預設用 `link()+unlink()` 建 object；PRoot l2s 把 link 變 symlink+`.l2s` 檔，兩個副作用檔／object。
3. 假說：全域設定 `core.createObject=rename`（或 `core.fsyncObjectFiles` 無關）能讓 PRoot 內 git 寫入路徑快約 1.6×（雲端相對值）、使 `.git/objects` 內不再有 symlink；對 git 語意無損（git 官方支援的值）。**可反駁**：實機同樣量測無差異（l2s 在實機已不啟用或開銷不同）、或 rename 模式在 f2fs／fscrypt 下不原子造成損壞、或 git 讀取成本反而升。
4. 分類：**既有技術**（git 官方 config；l2s 為 PRoot 內建）。原創處只在「把 l2s 熱點歸因到呼叫者並以配置消除」這個診斷。**先前技術查證：未查證（未 WebSearch）；不得宣稱首創**。
5. 上限：把 git 寫入類操作的 PRoot 額外開銷降到「rename 版」；雲端 500 檔 add+commit：PRoot 664 ms vs 原生 114 ms（5.8×）——**即使去掉 l2s，PRoot 仍慢 5.8×**，這個數字提醒：這只是拿回其中一塊。
6. 最小原型：`git config --global core.createObject rename`（尚未對現役做任何事，這只是任務包內容）。
7. 測試：已有（link vs rename、PRoot vs 原生）；缺 pnpm、apt／dpkg、npm 的 link 呼叫者清單（**未做**）。
8. 失敗條件：f8-git／原生 git 在宿主側看 `.git` 異常；`git gc` 與 `git fsck` 失敗。
9. 方法：`$W/ct-*/run.sh`（已保存）。
10. 回退：`git config --unset core.createObject`。

### H-R01-3　用 ptrace 觀察 SIGSYS 的 `si_syscall` 一次定位原生 glibc 被殺的 syscall（X04 的 gate）
1. 盲點：B3。
2. 根因：被當作環境事實，沒量過。
3. 假說：被殺的 syscall 只有 1–2 個，且是 PRoot 平時 ENOSYS／改寫的那類（非 rseq）。**可反駁**：si_syscall 是 glibc 啟動必須且無法繞過的核心 syscall（如 `set_tid_address`／`clone3`）；或 filter 是 KILL_PROCESS 導致無法觀察（那也是一個明確的負面結果）。
4. 分類：**既有技術**（ptrace 取 SIGSYS siginfo 為標準手法）；用法為**原創診斷組合**（未查證）。
5. 上限：若可繞過，X04 路線 R14（原生 glibc 只對單 app）把 PRoot 每 stop 成本變成 0；由事實表推導 Step 0：git status 19.3×、git grep 10.8× 上限；但要付 B/C 提到的風險（fake id、路徑語意）。
6. 最小原型：`sigsys-probe.c`（已寫完，雲端驗證 3 種情形）。
7. 測試：紅色對照已做（封鎖 rseq／prlimit64 正確報號；無 filter exit 0）。
8. 失敗條件：Android filter 為 KILL 型 → 改用 `adb shell dumpsys`／`/proc/pid/status` 的 `Seccomp_filters`、或 `bpftool`-類無法使用 → 改走二分搜尋（任務包 P2）。
9. 方法：見 §5。10. 回退：無（唯讀、單一探針）。

## 4. 雲端實驗紀錄（皆 `CLOUD-x86_64-VM`）

| # | 內容 | 指令（摘） | 樣本 | 持鎖 | 原始檔 |
|---|---|---|---|---|---|
| E1 | stop 清單 | `proot -v 5 -r / <cmd> 2>&1 | grep "sysenter start"` ×4 負載 | 各 1 次（計數，非計時） | 否（非計時） | `stops-{true,node,pyimport,gitstatus}.txt` |
| E2 | brk 去除功能與 stop | 4 負載 上游 vs noheap：stop 數＋輸出 md5 | 各 1 | 否 | `noheap-stops.txt` |
| E3 | brk 去除時間 | `hyperfine -N -r 60` | 60 | **是** `.bench.lock` | `hf-noheap.json` |
| E4 | createObject link vs rename（PRoot -l） | `run.sh`（500 檔） | 各 6 次交錯 | **是** | `createobject-timing.txt` |
| E5 | 同上 原生（紅色對照） | `runN.sh` | 各 6 | **是** | `createobject-native.txt` |
| E6 | git object 的 link 呼叫者 | `strace -e link,...` git add/commit | 1 | 否 | `git-add-commit.trace` |
| E7 | SIGSYS 探針 | `sigsys-probe -d NR -- ld.so true` | 3 情形 | 否 | `sigsys-probe-cloud.txt` |

**E2 結果**（stop：上游→noheap，輸出 md5 同）：bash 陣列 83→72、python 648→614、node 95→70、`git log --stat` 775→713；4 項輸出皆 `same`。（stop 含 brk 的 enter 與 mremap 副作用；上游 `-r /` 與雲端 rootfs 為宿主本身，並非 Ubuntu 24.04-arm 的 rootfs，結果只當相對值。）

**E3 結果**：node -e 0：51.3±5.0 → 48.7±4.6 ms；python -c pass：46.4±11.9 → 38.6±6.9 ms；原生 node 32.5±6.9 ms。差異在 1σ 附近，**標註為方向性，不是顯著**（hyperfine 自動 3σ 警告輸出僅顯示相對 ratio，標準差大）。

**重要的失誤紀錄**：第一版 noheap 建置我把 filter 表中 brk 項改成 `PR_void`，而 `PR_void` 是表的終止符，會把其後所有 syscall 排出 filter（等於 path syscall 全不攔截）。我在讀 grep 輸出時發現後重建，**E2/E3 用的是修正後版本**（直接刪除該行）。錯誤版本的 binary 已被覆蓋；此失誤留痕於此。

**補丁套用到雲端「現役等效」基準**：**未做**。理由：①時間；②補丁基底是裝置分支，雲端 x86_64 的 AArch64 專屬補丁（07 ioctl BPF 白名單、09c netlink）不適用，其餘需逐一測；本輪不給「現役等效」數字，E1–E5 的基準都是上游 `c0b2d09`，**不得與事實表的 fast9+09c 數字直接比**。

## 5. 實機任務包草稿（本研究不執行）

**P1：定位原生 glibc 啟動被 app seccomp 殺的 syscall**
- 目的：得到 `si_syscall`；決定 X04（原生 glibc）是否可行。
- 前置：Termux 側（不碰 Stable）；實驗前綴 `com.waydefu.x11gpu` 的 Termux 環境；ADB lane 5038 以 `f8-adb-port` 重探，非必需（可在 Termux 內直接跑）。
- 指令：用 Termux `clang` 把 `sigsys-probe.c`（aarch64 需改 `-d` 的 syscall 號與 `si_arch`，本程式已用 `si_syscall` 原值）編譯；`./sigsys-probe -- /path/to/rootfs/lib/ld-linux-aarch64.so.1 /path/to/rootfs/usr/bin/true`。
- 控制變因：同 Termux 進程；先跑「會成功」的 Bionic 程式（`./sigsys-probe -- /system/bin/true`）作綠色對照；`rseq=0` 版另跑。
- 預期：印出 `SIGSYS: si_syscall=N`。N 與 aarch64 syscall 表對照。
- 失敗條件：回報 `killed by signal 31` 而無 SIGSYS 行 → filter 為 KILL 類；改走 P2。
- P2（回退方案）：寫 aarch64 小程式 `probe.c`，以 `SIGSYS` handler 逐一試候選 syscall（faccessat2、openat2、statx、clone3、memfd_create、getrandom、rseq…）並用 `fork` 隔離，找出哪個被殺。
- 回退：無狀態改動；若 ptrace 本身被擋（Yama），該結果本身有價值（事實表標「無證據」），一併回報 `/proc/sys/kernel/yama/ptrace_scope`。

**P2：H-R01-1 實機驗證**：同一組工作負載（node、python、git status、git log）上游 `proot-fast8` 與 noheap 版 ABBA（n≥10），量 stop 數（`-v 5`）與牆鐘，並跑 Electron／apt／gcc 做相容性。回退：用現役 binary；不得動 `out8/`，用獨立前綴。

**P3：H-R01-2 實機驗證**：同 §4 `run.sh`（PRoot -l 與否）在裝置上的 link vs rename 對比；並確認現役 rootfs 是否真的啟用 `-l`（`proot` 啟動參數與 `.l2s` 存在性）；`f8-git` 讀取 `.git/objects` 是否見到 symlink。

## 6. 我想挑戰的問題

- **R02**：既然 stop 與進程數成正比，spawn 密集（git、node CLI）的固定成本（prctl×3、prlimit64、brk、execve loader）能否用「預先啟動、fork-server／snapshot 重用」類方式消滅？這是編譯器／runtime 視角能做、PRoot 層做不了的。
- **R03**：c_stop 30–38 µs 中有多少是跨核喚醒（tracer↔tracee）？同核 vs 跨核會不會讓 PRoot 內 ptrace 的 ABBA 排序翻轉（事實表 B 已有「排序不同」的註記）？我的 stop 模型是否漏了這個變數？
- **R04**：Chromium／Electron 在 PRoot 下的 brk、mremap 與 GPU 緩衝區 mmap 有多少？H-R01-1 對 GUI 程式是否真的 0 影響？
- **R05**：Agent 的 shell 工具每條指令 spawn 的 prctl/prlimit64/execve 固定成本，在你的工作負載模型裡占多少？若 tool call 平均 20–50 ms，固定 stop 成本是否已是主導項？
- **R06**：若 B3 證實只有 1 個 syscall 擋住原生 glibc，你的「原生 glibc／替代 Runtime」路線與我的結論有何衝突？fake_id0、`/proc/self/exe`、路徑虛擬化（無 root 的 chroot）該怎麼補？

## 7. 誠實界限

- 所有雲端數字是 x86_64 VM、非 Android、非 ARM64；`c_stop` 的雲端值未量（雲端 ptrace 成本不代表手機）。事實表的 30–38 µs 是引用裝置值。
- E3 差異在噪音範圍，我只主張「stop 數下降、輸出相同」，不主張時間顯著下降。
- 我**沒有**查證先前技術（未 WebSearch）；Pons、tawcroot 的說法僅來自事實表。
- 我沒有量 mremap／getcwd／get*id 的獨立貢獻，只量了 brk；mremap 實驗缺。
- B3 的推論（PRoot 改寫的 syscall）是假說，且我不知道裝置上 Android 實際用的是 `RET_TRAP` 還是 `RET_KILL`。
- 未做「現役等效」補丁基準，未驗證 pnpm、apt／dpkg 等 link 呼叫者。
- noheap 在 glibc 2.39／x86_64 上成立不代表 ARM64／Bionic 子進程成立（尤其 Termux 原生 Bionic 程式在 PRoot 下的行為）。
