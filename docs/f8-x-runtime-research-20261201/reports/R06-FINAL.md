# R06 最終報告｜CA-5（攔截覆蓋演進）、CA-6（逃生口評估）、CA-4 挑戰

標記：`既有技術`／`原創組合`／`原創實作`／`未驗證假說`；雲端＝`CLOUD-x86_64-VM`。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`（下略為 `$F8X`）。原始資料：`$F8X/work/R06/`（第一輪）、`r2/`、`r3/`。

## 1. 摘要（最終立場）

1. **CA-5：做，但只做便宜的前兩階。** 階段 0（`libf8fp` 補 `__xstat` 系轉發，約十行）＋階段 1（唯讀覆蓋稽核工具）值得做；階段 2（Tier Router）與階段 3（libc 站點分派）**預設不做**，只有稽核資料與 `sigsys-probe` 結果觸發時才開。我第一輪對 libc 站點分派的「更快」主張**已撤回**（見 §5）。
2. **缺口的真實範圍比我第一輪說的小**：R01 查到 Ubuntu 套件（python3.12、node、git、find、rg）0 個 `__xstat`；只有廠商預編二進位（Claude Code 原生檔、Chromium）引用。現役 P1 只服務 git，所以**對現役零影響**；缺口只在 P2／P3 延伸到 Electron／Claude 時出現。我自己核對 `core-src/f8-proot-fast/fastpath/libf8fp.c`：`grep -c "__xstat\|__lxstat\|__fxstat"` 結果 0（與 Opus 一致）。
3. **CA-6：兩條逃生口都先查、都不建。** 它們的價值是「選項」，只有證據出現才開；我給出凍結的開／永久關閉條件（§3）。其中一條實機探針（`sigsys-probe`＋Termux `glibc-runner` 對照）成本極低、資訊量最高。
4. **AVF 路線的最大風險是記憶體而非權限**：閒置 MemAvailable 2.7–3.2 GiB、派工紀律要求 ≥1.5 GiB，留給 VM 的上限約 1.2–1.7 GiB，剛好只夠 Bionic 之外的小型 CLI guest，**不夠 Electron guest**；VM 內也沒有 MIT-SHM／KGSL。
5. **對 CA-4 的立場**：同核配置是 Tier-3（ptrace 後備）專用的條件式優化，P1 後邊際只有 2.5–19%；Opus O8（手機本身是 Gunyah VM）不需要先證明「為什麼」，直接量 `pipe ping-pong` 同核／跨核差即可；**我反對在 DP 結果前把 O8 當作外推依據**。
6. **總排序**（價值／風險／成本綜合，細項見 `matrix.json`）：CA-1 ＞ CA-3 ＞ CA-5(階段 0–1) ＞ CA-2 ＞ CA-6 探針 ＞ CA-8 ＞ CA-7 ＞ CA-4。

---

## 2. CA-5 完整規格：攔截覆蓋演進

### 2.0 現況事實
- `libf8fp.c` 無 `__xstat／__lxstat／__fxstat／__fxstatat` 系（我與 Opus 各自 grep：0 筆）。
- 雲端 x86_64 映像掃描（`r2/elfscan.py`、`r2/elfscan_amd64.txt`，掃 `/usr/bin /usr/sbin /usr/lib /usr/local /opt`）：動態執行檔 959 個中 14 個、共享庫 2,721 個中 28 個引用 `__xstat` 類相容符號，含 `/opt/claude-code/bin/claude`、`chrome-headless-shell.real`、`python3.13`；靜態 11、靜態 Go 33；解析失敗 277（原因未查，`null`）。**這是 x86_64 映像，不是裝置 arm64 rootfs。**
- R01：Ubuntu 套件 0 個相容符號（我未複核其原始輸出，引用 `work/R01/round2.md`）。
- aarch64 `libc.so.6` 匯出 `__lxstat@@GLIBC_2.17`、`__fxstatat@@GLIBC_2.17`（`r1` 反組譯符號清單，`arm64/libc.so.6.dis`），所以 arm64 版預編二進位同樣可能引用。
- **新（第三輪）雲端功能證據**：`r3/cov_base.c`（無相容符號）vs `r3/cov_v3.c`（補 `__xstat/__lxstat/__fxstat/__fxstatat` 與 `*64`）。對同一個 `python3.13 -c "import asyncio,ssl,json"`：基線攔到 0 次 stat 類、補丁後攔到 `__xstat=157 __lxstat=2 __fxstat=60`（`r3/cov_compat.txt`）。**紅色對照＝基線，它在已知有漏的案例上確實是 0。** 對 `claude --version` 兩者都沒有任何計數：它啟動只有 ld.so 內部的 `openat/fstat`（17／12 次，LD_PRELOAD 本就攔不到載入器內部呼叫），且可能以 `_exit` 結束使我的 `atexit` 計數器不輸出；**Claude 原生檔在實際工作負載下是否真的呼叫相容 stat：`null`**（它只是「引用」符號）。

### 2.1 十項內容
**1. 盲點與問題定義**：現役 fast path 以「名稱列舉」攔截，對廠商預編（舊 glibc 基線編譯）二進位的 stat 類呼叫可能整批繞過，掉回 ptrace 且**不報錯**（只是慢）；沒有工具能回答「某個程式有多少路徑類 syscall 沒走快路徑」。

**2. 根因**：攔截單位是 API 名稱而非特權指令站點；Termux 與 Ubuntu 24.04 套件都用新符號，所以開發期對照組沒暴露。

**3. 可反駁假說（分階段）**
- H5-0：補 `__xstat` 系轉發後，在裝置上對 P2／P3 目標程式（Claude 原生檔、Electron 類）的「漏網路徑類 stop 數」降到 ≤ 補前的 10%。**反駁**：補前漏網 stop 本就 <總 stop 的 5%（缺口不重要），或補後漏網未降（缺口另有來源，例如靜態連結或 libc 內部直呼）。
- H5-1：以稽核工具量到，在目標工作負載中「站點外路徑類 syscall」占全部路徑類的比例 ≥10%（需要階段 2/3）。**反駁**：<10% → 階段 2/3 永久不開。
- H5-3（libc 站點分派）：見 §2.3，條件式。

**4. 技術性質**
- 補 `__xstat` 轉發：`既有技術`（符號相容層，glibc 自己的 `compat` 檔就是這個轉發）；在本專案是工程修補，不是研究新意。
- 覆蓋稽核（ELF 分類＋執行期漏網計數）：`既有技術`的組合（ELF 解析、seccomp RET_LOG／ptrace 計數）；用於本專案的 fast path 治理屬`原創組合`，未做完整先前技術查證，不宣稱首創。
- libc 站點分派：二進位改寫 syscall 站點是`既有技術`（zpoline、lazypoline；AArch64：ASC-Hook arXiv 2412.05784，其作者自述每次 hook ≈33 ns，**我未複現**）；套用到 Ubuntu aarch64 glibc 路徑類站點與 PRoot 後備分級：`未驗證假說`。

**5. 理論上限與成本模型**
`T = T_cpu + Σ N_i·(c_native + c_mech(tier_i) + c_xlat)`；階段 0 只改 `tier_i`（漏網項從 Tier-3 搬到 Tier-1）。收益 = `N_leak × (c_stop − c_fast)`。以第二輪量到的下限：`c_stop≈30 µs`（裝置）、`c_fast = c_native + c_xlat`，其中 `c_xlat ≥ 1.15 µs`（R03 驗證，`resolve()` 不能放寬 TOCTOU），所以 `c_fast ≈ 4 µs`（裝置推導）。因此**階段 0 的收益上限＝漏網 stop 數 × 約 26 µs**；若 Claude 原生檔一次任務有 1k 次漏網 stat，上限約 26 ms／任務（`N_leak` 實測前為 `null`，此數字僅示意量級）。階段 3 的上限不是機制成本，而是 `c_xlat`（見上），所以**不可能超過階段 0 加既有 `resolve()` 所能給的上限太多**；階段 3 的獨有價值只有兩項：覆蓋 libc 內部直呼，與清掉 `brk／get*id` 殘餘 stop（事實表 C：node 剩餘上限 290/757 ms，其中 `.l2s`、pnpm 連結不在 libc 站點上）。

**6. 最小原型**
- 階段 0：在 `libf8fp.c` 為 `__xstat(int,const char*,struct stat*)`、`__lxstat`、`__fxstat`、`__fxstatat` 與 `*64` 版加轉發（轉成現有 `stat/lstat/fstat/fstatat` 內部實作，丟棄 `ver` 參數）。**這是修改現役元件相鄰的工程任務，需另行授權；我沒有改。**
- 階段 1：唯讀稽核腳本：(a) `elfscan.py` 的 arm64 版（解包 arm64 deb／rootfs 後離線跑，不執行任何東西），輸出每個 ELF 的分類（動態／靜態／Go／引用相容符號）；(b) 執行期漏網計數：在**隔離前綴**以 `strace -f -c`（或 ptrace 計數器）對目標工作負載計「路徑類 syscall 總數」與「經 fast path 放行的 trampoline IP」的差。
- 階段 2：`execve` 時依 ELF 分類路由（既有 `autoshard` 已有 Electron／終端機分類，擴充即可）。
- 階段 3：見 §2.3。

**7. 正向／負向／差異測試**
- 正向：補丁後輸出與無補丁一致（SHA 比對）；對 python/git 套件程式（無相容符號）零回歸。
- 負向（必須紅）：基線（無補丁）在引用相容符號的案例上漏網計數必須 >0——**我已在 python3.13 示範**（基線 0 攔截 vs 補丁 219）；靜態 busybox／Go 檔在 Tier-1 下必須被稽核標為「須走 Tier-3」，若稽核放過即工具失敗。
- 差異：補丁前後同一工作負載 ABBA（現役 vs 補丁），n≥5，不綁核。

**8. 相容性與失敗條件**：轉發需保證語意與新符號完全一致（`ver` 參數丟棄；`__fxstatat` 的 flags）；若 `libf8fp` 內部對 `struct stat` 版本假設不同（x86 vs aarch64 `struct stat` 佈局、`stat64` 別名）則回歸；稽核工具對 `dlopen` 載入的庫可能漏看（只看啟動時 `DT_NEEDED`）。

**9. 可重現實驗**：雲端：`$F8X/work/R06/r3/cov_base.c`、`cov_v3.c`、`cov_compat.txt`（指令見檔頭；`gcc -O1 -shared -fPIC … -ldl`，`COV_OUT=… LD_PRELOAD=… python3 -c …`）；ELF 掃描：`python3 -I r2/elfscan.py <目錄…>`；裝置：任務包 P-C5（§4）。

**10. 回退與淘汰條件（凍結）**
| 階段 | 開啟條件 | 永久淘汰條件 |
|---|---|---|
| 0 | 要把 fast path 延伸到 Claude 原生檔／Electron（P2/P3 授權之後） | 稽核顯示目標程式實際執行 0 次相容 stat（只是引用符號） |
| 1 | 任何時候（唯讀，無風險） | 無 |
| 2 | 階段 1 發現誤路由導致漏網或靜默錯誤 | 全部目標程式分類一致且無誤路由 |
| 3 | 同時滿足：(a) 階段 0 後，目標工作負載漏網 ≥10% 路徑類 stop；(b) 估算剩餘 stop×30 µs ≥ 牆鐘 10%；(c) `sigsys-probe` 顯示被殺 syscall 只有 1–2 個可繞過 | 任一 (a)(b) 不成立，或特殊站點（`__clone／_Fork／rt_sigreturn／vfork`）stub 化破壞行為，或被殺 syscall 是 ld.so 啟動必要且不可繞過 |
回退：階段 0 為單檔改動，回復即還原 `libf8fp.c`；階段 3 若開，只在隔離前綴使用 `ld.so --library-path`，不替換現役 rootfs，不使用 `dpkg-divert`。

### 2.3 階段 3（libc 站點分派）保留的證據
- `$F8X/work/R06/svc_census.out`：Ubuntu 24.04 `libc6_2.39-0ubuntu8.12_arm64` 的 `libc.so.6` 517 個 `svc` 站點（路徑類 52、7 個動態 x8）、`ld.so` 48 站（路徑類 10）；所有 `svc` 之後皆為 `cmn x0,#4095＋b.*` errno 樣式，stub 只需保存 x0 以外暫存器。**這些是靜態反組譯，沒有任何 aarch64 執行驗證；回溯 12 條指令找 `mov x8,#imm` 的啟發式可能漏算。**
- 這份普查也用作 `sigsys-probe` 的比對表：`ld.so` 啟動 syscall 號集合 `{17,25,48,56,57,61,62,63,64,66,67,78,79,80,94,96,98,99,103,134,160,167,172,214,215,221,222,226,293}`。

---

## 3. CA-6 完整規格：逃生口評估

### 3.1 兩條逃生口與它們各自能解的問題
| 逃生口 | 解的問題 | 不能解 |
|---|---|---|
| E1 glibc 原生（不經 PRoot） | 路徑類 syscall 零 ptrace（Step 0 上限 git status 19.3×） | 路徑虛擬化（`/usr`、`/etc`、`/bin/sh`）、fake root、static 程式；啟動即被 app seccomp 殺的根因未知 |
| E2 AVF／Gunyah VM | 需要真 kernel 的 D 類需求（namespace、Docker、cgroup）；路徑翻譯成本 0 | 記憶體、GPU（無 KGSL）、MIT-SHM、與 Termux:X11 的橋接 |

### 3.2 E1：glibc 原生閘門（`sigsys-probe`＋`glibc-runner` 對照）
**盲點**：「Ubuntu ld.so 被 SIGSYS 殺」被當環境事實；Termux 官方 `glibc-runner`（`grun`，glibc 2.44）卻是**為在 Android 上直接執行 glibc 程式而存在**。這兩件事互相矛盾，其中一個前提有問題——只可能是（a）Ubuntu 2.39 的啟動路徑多用了某個被擋 syscall，或（b）grun 的 glibc 自帶 patch／不同的 tunables。repo 只做過 grun 的**文件評估**（`evidence/session/gl/GLIBC-RUNNER-EVAL-01.md`，「只查資料、沒安裝」），從未執行過 grun 本身。
**可反駁假說**：被殺 syscall 集合 K（`si_syscall`）滿足 |K| ≤ 2，且 K 不屬 ld.so 啟動必要的核心 syscall。**反駁**：K 含 `set_tid_address／set_robust_list／brk／mmap／openat／read` 類必要呼叫，或 `grun` 同樣被殺。
**根因探針（雲端已備，R01 H3）**：`$F8X/work/R01/sigsys-probe*` 的雲端版已跑出紅色對照；裝置版是「在 Termux（非 PRoot）以 ptrace／`strace` 啟動 Ubuntu `ld.so /bin/true`，取 SIGSYS 的 `si_syscall`」。
**成本模型**：若 K 小且可繞，E1 的上限＝Step 0（git status 19.3×／git grep 10.8×，Bionic 程式對照）減去路徑翻譯成本（需 H1 階段 3 或 fakechroot 類補）；但 Ubuntu glibc 程式在 fast path 已達 49.6 ms vs 原生 26.8 ms（事實表 C 推導），**E1 相對 P1 後的現役，邊際上限只剩約 1.85×（git status），而且要付出路徑、fake root、與 PRoot 完全分離維護的成本**。

**凍結的決策表**
| 觀察到 | 動作 |
|---|---|
| `grun` 執行 `true`／`git --version` 成功，且 Ubuntu `ld.so` 失敗 | 根因在 Ubuntu 2.39 的特定路徑；開 E1「借用 termux glibc 的 `ld.so`＋Ubuntu 2.39 函式庫」的**單一應用試驗**（R14 CONDITIONAL GO 的範圍），不改現役 |
| 兩者都被殺，K（|K|≤2）可定位且非必要 | 開階段 3（ld.so／libc 站點補丁）的**雲端階 1 建置**，之後才談裝置 |
| 兩者都被殺，K 含啟動必要核心 syscall | **永久關閉 E1**，直到 Android seccomp 政策變更（需新版本證據才重開） |
| 探針被 app seccomp 擋住（ptrace 無法觀察） | 結果記 `INVALID`（不是 FAIL），改以 `SECCOMP_RET_LOG` 路線或放棄 |

### 3.3 E2：AVF／Gunyah VM
**盲點**：repo 全無 AVF 評估（`grep -i "AVF|pKVM|virtualization|/dev/kvm"` 於 `*.md` 0 筆）；公開資料顯示第三方 app 以 `adb shell pm grant … android.permission.MANAGE_VIRTUAL_MACHINE` 取得建 VM 權限（Podroid、koiTerminal 做法），並要求裝置宣告支援；Qualcomm 稱以 Gunyah 取代 pKVM 支援 AVF（2024-01 文章，現況不明）。**沒有任何來源證實非 Pixel 的 Qualcomm 機種今天可用。**
**可反駁假說**：POCO F8 Ultra 可由 ADB 授權的第三方 app 建立 Linux VM，且 VM 預留記憶體後仍保有 MemAvailable ≥1.5 GiB。**反駁（任一）**：屬性缺失、`com.android.virt` APEX 缺失、`pm grant` 被拒、VM 最小可用 RAM > 1.2–1.7 GiB。
**與 Opus O8 的合併**：`getprop | grep -i -E 'hypervisor|gunyah|virt'`、`ls -l /dev/gunyah /sys/hypervisor` 同一批唯讀指令同時回答兩件事：AVF 是否存在，以及 Android 是否在 Gunyah 下執行。
**成本模型**：VM 內 syscall＝原生（≈0.5–3 µs），路徑翻譯 0；新稅：(i) 記憶體 `M_vm`；(ii) 顯示：VM 內的 X client 不能與 Termux:X11 共享 MIT-SHM／SysV shm（不同 kernel），PutImage 走 socket。R04 雲端量到 PutImage 單位成本約 1.3 ns/B（Xeon VM，Chrome 158，**手機可能差 >3×**，只作相對排序）；全螢幕 1200×2464×4 B≈11.8 MB，全幀約 15 ms（x86 推導），所以**只能依 damage 區域更新**，而 R04 估計顯示路徑只占 Cursor session CPU 5.3–7.6%，所以對顯示的整體影響可能小，但 input-to-photon 未量（`null`）；(iii) GPU：無 KGSL 直通，預期 virtio-gpu／軟光柵（未驗證）。
**記憶體判準（凍結）**：`M_vm ≤ MemAvailable_idle − 1.5 GiB`。以閒置 2.7–3.2 GiB 計，`M_vm ≤ 1.2–1.7 GiB`。Electron guest 不可能；Claude Code／node／git CLI guest 約 0.5–1.0 GiB（node 約 500 MB 為事實表 D 的 Hermes／Serena 量級類比，**非本案實測**）勉強可行。
**凍結的決策表**
| 觀察到 | 動作 |
|---|---|
| 無 `ro.boot.hypervisor.vm.supported`，或無 `com.android.virt` | **永久關閉 E2**（直到 HyperOS 更新；需新證據） |
| 屬性與 APEX 都在 | 開 P-C6b（需另行授權）：僅在實驗 package 嘗試 `pm grant`＋啟動最小 guest，量啟動 RSS、guest 內 git status、vsock／virtiofs 檔案共享延遲 |
| `M_vm` 實測 > `MemAvailable_idle − 1.5 GiB` | **關閉 E2 作為日用路徑**，只保留「按需啟動、長任務前確認可用記憶體」的小眾用途 |
| 需求只有 D 類（Docker／namespace）且記憶體夠 | E2 作為「按需 Tier-V」，不取代現役 |

### 3.4 CA-6 的相容性、回退與淘汰
- 相容性：兩條都不修改現役；E1 試驗只在隔離前綴；E2 的 `pm grant` 是**新增權限面**，屬需另行授權的變更，不得視為唯讀。
- 回退：E1 刪除前綴；E2 `pm revoke`＋移除 app。
- 淘汰：上表「永久關閉」條件。

---

## 4. 實機任務包

**P-C6a（唯讀，約 2 分鐘；授權類別：ADB 唯讀，不裝不改）**
- 目的：AVF 是否存在；Android 是否在 Gunyah 下；同時餵 CA-4 的 O8 判定。
- 指令（Termux 端，`$PREFIX/bin/f8-adb-port` 探得的 lane 5038）：`adb -P 5038 shell getprop | grep -i -E 'hypervisor|gunyah|virt'`；`adb -P 5038 shell pm list packages | grep -i virtual`；`adb -P 5038 shell ls /apex | grep -i virt`；`adb -P 5038 shell ls -l /dev/gunyah /sys/hypervisor`；測完 `adb -P 5038 kill-server`。
- 凍結判準：見 §3.3 決策表第 1–2 列。
- 失敗條件：`INVALID`（指令因權限不能讀）≠ FAIL，記 `null`。回退：無（唯讀）。

**P-C6b（`sigsys-probe`；授權類別：在 Termux 非 PRoot 前綴執行 ptrace 觀測自己啟動的子程序，不碰 `com.termux.x11`／`:1`）**
- 目的：取得 K（被殺 syscall 的 `si_syscall`）。
- 指令：用 R01 的 `sigsys-probe`（或 Termux `strace -f -o /data/data/com.termux/files/usr/tmp/f8x-p/log.txt <rootfs>/usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1 <rootfs>/usr/bin/true`）。對照：`GLIBC_TUNABLES=glibc.pthread.rseq=0` 版本（已知仍死）。
- 控制變因：同一 rootfs、同一命令、不綁核。
- 判準：K 與 §2.3 的 ld.so 啟動 syscall 號集合比對，按 §3.2 決策表動作。
- 失敗條件：strace 被 app seccomp 擋住 → `INVALID`。回退：刪 `f8x-p/`。

**P-C6c（`glibc-runner` 對照；授權類別：在 Termux 前綴安裝套件，**需另行授權**，因為會下載並安裝約 155 MB）**
- 目的：打破「Ubuntu 2.39 被殺 vs grun 是為此而生」的矛盾。
- 指令（草稿）：安裝 `glibc-repo`＋`glibc-runner`，執行 `grun /usr/bin/true`、`grun <termux-glibc>/bin/…`，**不碰任何現役檔案**。
- 判準：見 §3.2 決策表第 1 列。回退：`pkg uninstall`。

**P-C5（階段 0 裝置驗證；授權類別：修改 fast path 屬現役元件，**需另行授權工程任務**；只在隔離前綴）**
- 目的：量補 `__xstat` 前後的漏網 stop。
- 指令草稿：隔離前綴放補丁版 `libf8fp.so`，對「Claude 原生檔實際任務、Cursor 啟動」各跑 n≥5，`strace -f -c`（或 ptrace 計數器）取路徑類 stop 數，三方交錯（現役／補丁／無 fast path）。
- 凍結判準：H5-0 的「漏網降到 ≤10%」與「缺口 <5% 則淘汰」。
- 失敗條件：輸出不一致即全停。回退：移除前綴。

---

## 5. 對其他候選的評分（細項見 `matrix.json`）與我最不同意的一點

| 候選 | 我的簡評 |
|---|---|
| CA-1 派送重構 | **最高價值**：P1 後固定成本 ~200 ms 是主導項（Opus 整理；R01 雲端純編舞 101.5 vs 4.9 ms，其中輪詢 ≈25 ms）；低風險、可回退。裝置上 200 ms 的分解仍 `null`，要先量 |
| CA-3 源頭消除 | 便宜、可逆、已有雙人雲端佐證；`.l2s` 消除還能簡化 F13 |
| CA-2 NCL v2 | 增益大（約 22×）但「寫 `.git/index`」與唯讀承諾衝突未解；正確性風險最高（racy-git）；我偏好「影子 index（`GIT_INDEX_FILE`）」選項，因為完全不碰使用者 index |
| CA-4 條件式同核 | 機制成立、邊際小；依賴 O8 未證實 |
| CA-5 | 自評：階段 0／1 便宜且證據足；階段 2／3 條件式 |
| CA-6 | 純選項，探針便宜 |
| CA-7 MIT-SHM | 疑點有趣（客戶端 CPU 2.25×），但顯示只占 5–7%，而 PRoot sysvipc 能否到 Termux:X11 是結構性問題；雲端結果不可外推手機 |
| CA-8 Agent 資源治理 | 記憶體是真約束（AVF 判準也依賴它），但多為政策而非機制 |

**我最不同意的一點**：Opus O8 把「手機可能在 Gunyah 下 → 雲端 VM 模型貼近手機」當作外推依據。App UID 既無法直接證明這件事，也沒必要——`pipe ping-pong` 同核／跨核差一次量完即可（R03 的 `r03probe pp`）；在那之前不應調高 CA-4 的證據分。

## 6. 三輪淘汰紀錄（被推翻或自己撤回）
1. **H1「libc 站點分派比現役 fast path 更快」——撤回**。第一輪即自承 `c_xlat` 決定上限；第二輪 R03 量到 `resolve()` 下限 ≈1.15 µs，我預計算 <0.3 µs 的目標不可達（TOCTOU 驗證不能放寬）。降為條件式階段 3。
2. **H-IDLE（手機跨核成本主要是 cpuidle 退出）——VM 上推翻**：`r2/idle_burner.txt` 燒核使 ptrace 26→37 µs；R03 另證跨核成本主要是 IPI 虛擬化。手機上仍 `無法判定`。
3. **「`__xstat` 缺口影響日用程式」——縮限**：R01 證明 Ubuntu 套件 0 個；只剩廠商預編檔，且我未證明 Claude 原生檔在實際工作負載中呼叫它。
4. **C1「透明層 NCL（stat 表）」——撤回為不可行／不值得**：x86 計時 1.04×±0.18 不顯著；失效機制未做；`resolve()` 下限使 `c_tab` 無法低於 1.15 µs（若要保留 TOCTOU 驗證）。
5. **H4 遠端卸載——無證據、不推進**（無任何量測；`k` 皆 `null`）。
6. **對「同核＝只是 OK 繃」的我的第二輪措辭**：修正為「Tier-3 專用的條件式優化」，與 Opus 第二輪接受削弱一致。
7. 工具錯誤留痕：`cov_v1_missing64.c`（漏 `*64`）；`stc.c` 第一版 `fopen` 緩衝重複排出造成 SIGSEGV；`svc_census.py` 第一版只匹配 `w8`；`rg -c main` 無路徑引數卡住。均已在對應檔案或本節留痕。

## 7. 誠實界限
- 沒有任何 aarch64 執行；`svc` 站點普查是靜態反組譯。
- `N_leak`（Claude 原生檔／Electron 的實際漏網數）`null`；階段 0 的收益只有量級推導。
- ELF 統計來自 x86_64 雲端映像（`/opt/claude-code/bin/claude` 是否即裝置所用的檔案未知）。
- E2 的 `M_vm` 下限、Gunyah 是否為 Android 的 hypervisor、HyperOS 是否內建 AVF：全部 `null`。
- `sigsys-probe` 與 grun 的裝置結果尚無；E1 結論全是條件式。
- R01 的「Ubuntu 套件 0 個 `__xstat`」、R04 的 PutImage 數字與 MIT-SHM 結果我只引用未複現。
- 我未讀 `libf8fp.c` 全文，只 grep 了字串；其內部對 `stat64` 別名是否已被攔（例如以不同名稱）我沒有確認。
