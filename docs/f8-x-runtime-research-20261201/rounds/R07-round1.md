# R07 第一輪｜Rust 適用性與原創技術潛力（獨立探索）

標記：`CLOUD-x86_64-VM`＝雲端實測（持 `.bench.lock`，x86_64、glibc 2.39、上游 PRoot `c0b2d09`、rustc 1.97.0、gcc 13.3）；`推導`；`假說`；`作者自報`＝外部專案自己的數字，非 F8 量測；`null`＝未量。原始檔都在 `$F8X/work/R07/`。我沒有改 `/home/user/GPU`、`$F8X/lab/`、任何現役元件。

## 0. 一句話立場

在 F8 上，**「語言」與「架構」是兩個要分開的變數，而且絕大多數可觀測的效能差，來自架構與函式庫選擇，不是語言本身**。語言真正獨立起作用的地方只有三處：(a) 短命程序的啟動稅（Python 對編譯語言差一個數量級；Rust／C／C++ 之間只差約 1 ms 內）；(b) 常駐 daemon 的駐留記憶體（Python 約 13.6 MB、C／Rust 約 1.3–2 MB）；(c) 處理不可信輸入時的記憶體安全。**沒有任何一項實驗支持「Rust 一律優於 C」**；有兩項反而顯示 C／C++ 函式庫（simdjson）比 Rust 的 serde_json 快 2–5 倍。

## 1. 技術模型：語言選擇的成本從哪來

```
T_call(lang) = T_exec_stops + T_runtime_init + T_work + (常駐時) T_wake + T_mem
T_exec_stops = N_startup_stops × c_rdv        // PRoot 下每個被攔 syscall；裝置每 stop 約 30–46 µs（FACT B）
T_runtime_init = 動態連結 + libc init + 語言 runtime（Python import、Rust std 的 /proc/self/maps 讀取…）
T_work  = 真正的計算（解析、比對）；由「函式庫與演算法」主導，語言次之
```

五個語言的成本軸（本輪量到的）：

| 軸 | C | C++ | Rust | Python | Shell |
|---|---|---|---|---|---|
| 啟動 syscall（最小程式，含 execve） | 動態 30／靜態 15 | 動態 63／靜態 16 | glibc 動態 63／glibc 靜態 35／**musl 靜態 17** | 442（`-I -S`：316） | bash 119／dash 49 |
| 路徑類 syscall（PRoot 下最貴的一類） | 3（access＋2 openat） | 5 | glibc：5，其中含 **`/proc/self/maps`**（主執行緒 guard page 偵測）；musl：**0** | 多（import 搜尋路徑） | 多 |
| 駐留記憶體（200 B 請求 JSON daemon，idle RSS） | 1.3 MB（jansson） | 3.3 MB | 1.96 MB（serde_json） | **13.6 MB** | — |
| 二進位 | 靜態 0.79 MB | 靜態 2.3 MB | strip 後 0.34–0.45 MB（未 strip 4.3 MB，含 debuginfo） | 直譯器＋stdlib | — |
| 建置 | gcc 0.1 s／29 MB | g++＋nlohmann 4.1 s／288 MB | f8-redline（4,135 行、LTO）9.8 s／**220 MB** | 無 | 無 |

**關鍵機制發現（雲端實測＋原始碼定位）**：
1. **Rust 預設 glibc 目標在 `main` 前會 `openat("/proc/self/maps")`**（`strace` 實證）；靜態 glibc 目標也有；**musl 目標沒有**。在 PRoot 下這是一次路徑翻譯 stop＋讀取，且 PRoot 內 `/proc` 的語意是特例（F8-MACHINE-LIMITS：PRoot 內 `/proc/stat` 不可信）。這是「Rust 在 PRoot 下比 C 多付」的唯一我找到的結構性原因，約 +7 個 stop（`wait4` 計 29 vs 22）。
2. **靜態 glibc C 在 PRoot 下不比動態 C 快**（wait4 28 vs 22；牆鐘 5.62 vs 5.51 ms）。「靜態＝少 stop」的直覺對 glibc 不成立；真正少 stop 的是**無 libc 初始化的靜態 musl**（15 stop、4.43 ms）。這修正 R01 CA-1「client 做成靜態」的預設理由——靜態有其他好處（不依賴 guest 的 `ld.so`、不被 `LD_PRELOAD` 干擾），但**不是為了少 stop**。
3. **Rust 標準庫 1.97 仍無穩定的 SCM_RIGHTS**（`std::os::unix::net::SocketAncillary` 編譯得 E0658 unstable）。CA-1 的核心（傳 stdout／stderr fd）在 Rust 要嘛引 `libc`／`nix`／`rustix` 相依，要嘛手寫 `unsafe` FFI（我寫了 38 行 no-dep 版，已與 C daemon 互通，rc 一致，red 對照 rc=125）。手寫 `msghdr`／`cmsghdr` 佈局在 glibc／musl／Bionic 間不保證相同——這是 unsafe 的實際落點。

## 2. 盲點（先前研究沒有系統看過的）

1. **「語言啟動稅」從未被當成 PRoot 成本模型的一項**。事實表 B 節只量 syscall；FACT 把 Python 啟動成本散落在各處（`python import 2.2×`、冷啟 1125 ms）但沒有「同一個動作用 C／Rust／Python 寫，各付幾個 stop」的對照。
2. **「Hybrid 2.0 四路並行 0.608× ＝ 單一 GIL」是推測且我的數據削弱它**（見 §4 E3）：Python daemon 單請求 CPU 約 60 µs、飽和約 1.9 萬 req/s；agent 的 MCP／工具請求率遠低於 100 req/s，不可能撞到 GIL 上限。0.608× 較可能來自事實表 D 已承認的混淆：Termux Python 3.14 無 PGO／LTO／computed goto、行程模型改變、PRoot vs 原生。**「改寫成 Rust」會被誤當成對症下藥**，而若成因是直譯器建置品質，修法是換 PGO 直譯器（R19 同版 CPython 對照），不是換語言。
3. **Rust 的語義對等成本被低估**：`f8-redline-rs` 把 778 行 Python 變成 **4,135 行 Rust（5.3×）**，因為要手工重現 Python 的 `re`、`json`、`shlex`、`str()` 與字元類別表；字元表由 CPython 3.12.3 產生，`test.sh` 在 python3 版本不同時**拒絕執行**（雲端 3.13 → 測試腳本不可用，這是 INVALID，不是 FAIL）。維護成本不在「寫一次」，而在「永遠與參考實作保持逐位元組一致」。
4. **「兩個變數混在一起」**：外部 `proot-next`（Rust）與 PRoot（C）的差異同時改了語言、攔截機制（USER_NOTIF＋執行緒池 vs ptrace 雙 stop）與範圍（只攔路徑類），其作者自報的 1.1–2.8× 無法歸因於 Rust。F8 內部同樣：fast path 的收益來自「不陷入」不是 C。
5. **供應鏈與可審查面**：f8-redline-rs 零相依（已是良好實踐）；我的 JSON daemon 範例只引 serde_json 就 7 個 crate；`proot-next` 只引 `libc`，但 **20,265 行 Rust 中有 308 處 `unsafe`**（grep 計，含 shim 與測試）。Rust 不是「沒有 unsafe」，是「把 unsafe 圈起來」。
6. **函式庫選擇的影響大於語言**（§4 E3：同為 C 系，simdjson 比 jansson 在多鍵 payload 快 9×）。

## 3. 候選假說（依章程十項；全部標明性質）

### LR-1　啟動 stop 預算：裝置熱路徑上的短命程式用「少 stop 的建置形式」，並把預算列為驗收項
1. 盲點：語言／建置形式決定了每次呼叫的固定 stop 數（15–29 vs Python 121–250），而這項固定成本與工作量無關。
2. 根因：glibc 動態連結＋libc init＋語言 runtime（Rust glibc 的 `/proc/self/maps`、Python 的 import 搜尋）都經路徑類 syscall。
3. **假說 H-LR1**：guest 內每次呼叫的 client／hook，用 musl 靜態（Rust 或 C）建置，相對 glibc 動態 C 少 ≥25% 的 `wait4`，且裝置端牆鐘 ≤ 動態 C 的 90%。**推翻條件**：裝置（fast9+09c，不是上游 PRoot）上差 <5%（現役補丁讓非路徑 syscall 不陷入，差距可能消失）；或 musl 靜態在 Ubuntu guest 內因 `LD_PRELOAD`（libf8fp）失效而造成語意差異（`libf8fp` 只對 glibc 動態程式生效，musl 靜態程式**不被攔**——這既是優點也是風險：它因此看到真實路徑／真 uid，與 PRoot 的 fake_id0 視角不同）。
4. 性質：既有技術；「把 stop 預算當驗收門檻」為**未驗證假說**（不宣稱首創）。
5. 上限：每次呼叫省 `Δstops × c_rdv`；雲端 Δ=7–14 stop → 約 0.3–1.0 ms；裝置 `×30–46 µs` 推導 0.2–0.6 ms。**對 CA-1 v2（雲端 16.8 ms）的最大影響 ≤6%**，Amdahl 下很小。
6. 原型：已做（E1、E2）。
7. 正負：正—各形式輸出、rc 一致；紅—`F8C_SOCK` 指向不存在的 socket 必須 rc=125（C、Rust 皆通過）。
8. 相容與失敗：musl 靜態 Rust 在 Termux（Bionic）側不適用；Bionic 側必須用 `aarch64-linux-android`＋NDK（`null`）。
9. 方法：`e1/`、`e2/`（指令見 §4）。
10. 回退：直接用 glibc 動態 C，損失 <1 ms。**淘汰：若裝置差 <5%，此項降級為「不必選」。**

### LR-2　把 Python 熱路徑短命工具依「呼叫頻率×直譯器稅」排序，逐個編譯化（f8-redline 是第一個成功案例）
1. 盲點：每個 Python 腳本在 PRoot 下固定付 45–50 ms（雲端）；`CLAUDE_CODE_SHELL_PREFIX` 讓 hook／MCP 每次都被包。
2. 根因：Python 啟動 121–250 個 stop＋import；與工作量無關。
3. **假說 H-LR2**：任何「每個工具呼叫都會執行一次」的 Python 腳本，編譯化後 PRoot 下單次成本降 ≥10×；整體收益 ≤ 該腳本頻率 × 差值。**推翻條件**：裝置端 Python 與 Rust 差 <5×；或移植的語義偏差無法由差分測試壓到 0；或維護成本（行數比）超過節省的總時間價值。
4. 性質：既有技術；f8-redline-rs 已在倉庫，**本項只新增「量化排序規則」**（不宣稱首創）。
5. 成本模型：`省時 = 呼叫次數 × (T_py − T_native)`；`移植成本 ≈ 5.3 × 原行數`（以 redline 為唯一樣本，**n=1**，不可外推）。
6. 原型：直接用倉庫既有 `f8-redline-rs`，雲端重建（9.4 s）。
7. 測試：244 個 case 的 Rust vs `python3 -I -S` 輸出 **0 位元組差**（雲端 Python 3.13，非其產生表的 3.12.3；**這不是測試腳本的通過，是我自己的比對；官方 `test.sh` 因版本護欄拒跑**）。紅對照：「`killall foo`」兩者皆 deny。
8. 失敗條件：字元類／JSON 邊界行為隨 CPython 版本漂移。
9. 方法：`e4/`。
10. 回退：既有 drift guard 自動交回 Python。**淘汰：該腳本呼叫頻率 <1 次／分鐘時不值得（成本回收期）。**

### LR-3　常駐 daemon 的語言決策規則（不預設 Rust）
1. 盲點：CA-1 `f8d`（C）、R02 `fsmd.py`（Python 13.9 MB／repo）、R05 `f8watchd.c`（C）、Hybrid2 daemon（Python）各自選語言，沒有共同判準。
2. 根因：沒有把「請求率、駐留記憶體、輸入可信度、與 libc 互動」四項分開。
3. **假說 H-LR3（決策規則）**：
   - 請求率 ≲100 req/s 且在 PRoot 外（Termux 原生）→ **語言對延遲無差**（§4 E3 推導），選維護成本低者；
   - 駐留記憶體敏感（多 repo 各一 daemon）→ C／Rust（1.3–2 MB）優於 Python（13.6 MB）；差 ≈11.6 MB／daemon，**只有 daemon 數 ≥5 時**才佔 MemAvailable 的可感比例（FACT A：閒置 MemAvailable 2.7–3.2 GiB，1500 MB 門檻）；
   - 解析**不可信輸入**（repo 內容、MCP 請求、`/proc/<pid>/environ`）→ 記憶體安全語言或「C＋fuzz＋sanitizer」二選一，**不是 Rust 專屬**；
   - 需要 async-signal-safe、`LD_PRELOAD`、trampoline → **C**。
   **推翻條件**：裝置上 Hybrid2 daemon 的請求率實測 >5,000 req/s（現狀預期遠低）；或 Python daemon 的尾延遲 p99 在 4 路並行下影響互動（雲端 p99 855 µs vs Rust 44 µs，但絕對值皆遠低於 tool 本身的毫秒級）。
4. 性質：決策規則為組合整理；**未驗證假說**。
5. 上限：見 E3（200 B）：server CPU 每請求 Python 59 µs、Rust 5.8 µs、simdjson 4.4 µs。
6. 原型：5 個語言版 JSON-RPC echo daemon＋C 負載產生器（`e3/`），輸出逐位元一致的語義（紅對照：壞 method 與損毀 JSON 皆無回應，5 者皆通過）。
7–10：回退=保持現狀；淘汰=若實機請求率證實 ≤100 req/s，則本項只剩記憶體與安全兩理由，不再談效能。

### LR-4　Hybrid 2.0 慢化的歸因分離（成因不是語言就不該靠改寫語言解決）
1. 盲點：JSON 0.669×、四路 0.608× 的「GIL」歸因未驗證。
2. 根因（假說）：Termux Python 3.14 建置（無 PGO／LTO）、PRoot vs 原生行程模型、工具版本三者混在一起。
3. **假說 H-LR4**：同一份 `f8_hybrid2_*.py` 在 Ubuntu rootfs 的 PGO CPython（3.12）與 Termux CPython 3.14 下，JSON 與四路並行的比值差距 ≥70% 由「直譯器建置」解釋，而非 GIL。**推翻條件**：兩個直譯器對同一 JSON 微測差 <10%（則 0.669× 是別的原因）；或四路並行的 CPU 剖面顯示 daemon 行程單核飽和（才是 GIL/單執行緒問題）。
4. 性質：未驗證假說；與 Haiku H1-2、事實表 D 的保留一致。
5. 成本模型：`T_parallel ≥ max(T_tool)/k + T_daemon_serial`；雲端 E3 顯示 Python daemon 序列化成本 ≈60 µs/req ⇒ 在 tool 執行 ms 級時 `T_daemon_serial` <5%。
6–9：**需要實機任務包 P-R07-2**（見 §5）；雲端只能給機制。
10. 回退：無（只量）。淘汰：若 PGO 直譯器解釋 ≥70%，則「Rust 重寫 Hybrid2」候選關閉，改「換直譯器」。

### LR-5　語言×架構雙因子：Rust 原生 Runtime（proot-next）與 F8 現役 C PRoot＋fast path 的分離比較
1. 盲點：外部 `selkies-project/proot-next`（Rust，20,265 行，唯一相依 `libc`，edition 2024，v0.3.9）用 **seccomp USER_NOTIF＋leader/followers 執行緒池** 處理路徑類 syscall，只有 `execve／execveat／chdir／chroot／connect／bind` 留在 ptrace；其他 syscall 不陷入。作者自報路徑查找 1.1–1.6×、`readlink/getcwd` 1.7–2.8×、16 執行緒 `stat` 約 2×（x86／Docker 預設 seccomp，`作者自報`）。**README 與 ARCHITECTURE.md 都沒有提到 Android／Termux**（grep 0 筆）。
2. 它與 F8 的結構差異：F8 現役是 C 的 ptrace＋BPF 白名單＋`libf8fp` 預載（用戶態不陷入）；proot-next 是「核心通知＋多執行緒 supervisor」。
3. **假說 H-LR5**：(a) proot-next 相對 PRoot 的收益**來自架構**（少 stop＋多 supervisor 執行緒），與 Rust 無關——可由「同一架構的 C 實作（pons／neoproot 類）表現相近」驗證；(b) 在 Android 上，USER_NOTIF 單 notify 往返成本（F8 已量：原生 35.7 µs）加上跨核喚醒，使**即使多執行緒池也無法勝過 `libf8fp` 的「完全不陷入」**；(c) 它的 TOCTOU 說明（「tracee 自己執行的少數 syscall 仍走主機路徑，競態可能落到 symlink 指向處」）與 F8 的 F14／F15 `O_PATH＋readlink /proc/self/fd` 驗證相比較弱。**推翻條件**：裝置上 proot-next（aarch64 靜態 Rust）在 app seccomp 下能啟動，且 `git status` 8.7k 檔相對 fast9+09c ≤0.8×（則架構上值得借鏡，雖不必整個採用）。
4. 性質：既有外部技術；**不宣稱任何首創**；F8 側的新增只有「語言與機制分離比較」的實驗設計。
5. 成本模型：`T_stat ≈ c_notify_roundtrip(≈35.7 µs 裝置)/pool並行度 + c_hdl`，對**單執行緒 tracee**（git status 近似）並行度不降低每次往返，只提升多 tracee 吞吐——與事實表 B 的「共用 tracer 競爭」問題**同向**，而與 `libf8fp` 的「0 次往返」不同。**因此假說：對 F8 的瓶頸（單 tracee 大量 stat）proot-next 架構上限不超過 notify 往返，約等於未優化 ptrace**。F8-X 雲端量到單執行緒 USER_NOTIF ≈ ptrace；**執行緒池是未量變數**。
6. 原型：本輪**未建置、未執行 proot-next**（見 §7 限制：我嘗試在雲端建置第三方原始碼，被權限分類器拒絕，我沒有繞過；改為只讀原始碼與文件）。已改做 C 側等價：mechbench 的 USER_NOTIF 單執行緒對 ptrace 數字由 Opus 提供；**池化版量測列入實機／雲端任務包 P-R07-4**。
7–10：正向—輸出與 `proot` 一致；紅—不加 `--kill-on-exit` 類似的孤兒案例（O10 的 EXITKILL 問題在 proot-next 是否存在：未查）；失敗—Android app seccomp 擋 `seccomp(SET_MODE_FILTER, NEW_LISTENER)` 疊層或 `process_vm_readv` Yama（事實表 A：F8 已知這些可用）；回退—不替換現役；淘汰—實機啟動失敗或無 ≥1.25× 優勢。

**外部同機制 C／其他實作（均為 `作者自報`，非 F8 量測；用來分離語言變數）**：`tedin7/pons`（C，預載呼叫帶標記、seccomp 放行，stat 161→2.1 µs）、`neoproot`（C，`libstatfast.so` 288.7→8.1 µs；notify 96.6 µs vs ptrace 288.7 µs）、`sylirre/fake-chroot-ng`（AArch64，`RET_TRAP→SIGSYS`，無 ptrace）。三者皆為 C，數字量級（2–8 µs）與 F8 `sigsys` 雲端探針 1.92 µs、`libf8fp` 路線同族。**把它們與 Rust 的 proot-next 放在同一張表**：最快的是「不陷入」（C 預載／SIGSYS），最慢的仍是「每次往返」（ptrace 或 notify，不論哪種語言）。**證據顯示「機制」排序主導語言排序**。
**DroidDeck 同 SoC（SM8850）數據（`作者自報`，ADB shell、不在 app seccomp 下）**：同核綁定 `stat` 25.8→14.0 µs、ptrace 未綁 15.5 vs 同核 6.2 µs——與 F8 CA-4／H-O1 的「同核減半」一致方向，但**不在 app seccomp 下**，不能直接代入 F8。

## 4. 雲端實驗紀錄（全部 `CLOUD-x86_64-VM`）

### E1　最小程式的啟動成本（`e1/`；`min.c`、`min.cc`、`min.rs`；strace、`wait4` 計 PRoot tracer 的 stop、hyperfine 持鎖）
指令：`strace -f` 計 syscall；`strace -e trace=wait4 $PROOT ./prog`（只追 proot 本身；`wait4` 次數是 stop 數的**代理**，含 proot 自己的 exec 處理）；`hyperfine -N --warmup 5 -r 200`（原生）、`--warmup 3 -r 60`（PRoot）。持 `.bench.lock`。原始檔：`e1/native1.json`、`e1/proot1.json`、`e1/*.txt`。

| 程式 | 原生 syscall | PRoot `wait4` | 原生中位 ms | PRoot 中位 ms |
|---|---|---|---|---|
| C glibc 動態 | 30 | 22 | 1.10 | 5.51 |
| C glibc 靜態 | 15 | 28 | 0.97 | 5.62 |
| C++ 動態（std::string） | 63 | 29 | 1.76 | 6.02 |
| C++ 靜態 | 16 | 28 | 1.15 | 5.64 |
| Rust glibc 動態（strip） | 63 | 29 | 1.39 | 6.34 |
| Rust glibc 靜態 | 35 | 30 | 1.03 | 6.19 |
| **Rust musl 靜態** | 17 | **15** | **0.24** | **4.43** |
| `python3 -I -S -c pass` | 316 | 121 | 9.88 | 19.40 |
| `python3 -c pass` | 442 | 182 | 14.00 | 27.68 |
| `bash -c true` | 119 | 63 | 1.79 | 7.37 |
| `dash -c true` | 49 | 28 | 1.25 | 6.03 |

讀法：(1) PRoot 自己的啟動約 4.4 ms 是所有項的下限（musl 靜態 4.43）；**C、C++、Rust glibc 彼此差在 0.5–0.8 ms**（n=60，σ 0.5–1.2 ms，差距接近雜訊）；(2) **Python 對編譯語言差 14–23 ms**；(3) bash 比 dash 多 35 個 stop、慢 1.3 ms——`f8-offload` 類 shell 膠水的 exec 數 ≈24，若其中有 bash 子殼，換 dash 是零風險微調（`推導`，未驗證 f8-offload 實際用到幾個 bash）。
紅對照：不是性能紅對照；功能紅對照在 E2（無 daemon 必須 rc=125）。**限制**：x86、上游 PRoot、不是 fast9+09c；裝置值 `null`。

### E2　CA-1 client 等價物（`e2/`；C 靜態／動態、C++、Rust glibc／musl、Python，皆實作 `socket → sendmsg(SCM_RIGHTS fd 1,2)→ 讀 rc`；對 mini daemon `echod.c`）
功能：六個實作對 echod 皆 rc=0；`F8C_SOCK` 指向不存在 → C、Rust 皆 rc=125（紅對照通過）。
計時（持鎖；hyperfine 原生 n=200、PRoot n=60）：

| client | 原生 ms | PRoot ms | PRoot `wait4` | strip 後大小 |
|---|---|---|---|---|
| C 動態 | 1.20 | 5.84 | 27 | — |
| C 靜態 | 1.07 | 5.34 | 33 | 794 KB |
| C++ 動態 | 1.90 | 6.22 | 34 | — |
| Rust glibc | 1.57 | 6.42 | 35 | 349 KB |
| **Rust musl 靜態** | **0.64** | **4.78** | **25** | 451 KB |
| Python 3.13 | 23.02 | 39.88 | 249 | — |

結論：語言對 CA-1 v2 的 16.8 ms 影響 **≤1 ms（≤6%）**，Python client 則會讓 CA-1 的 8.6× 優勢消失（雲端 +35 ms）。Rust 的唯一額外成本是 §1 的 `/proc/self/maps` 與 SCM_RIGHTS 的 `unsafe`。aarch64 交叉建置確認可行：C 靜態（`aarch64-linux-gnu-gcc -static`）與 Rust（`--target aarch64-unknown-linux-gnu`）皆可編譯（**未執行**；沒有 qemu）。

### E3　常駐 JSON-RPC daemon：Python／C(jansson)／C++(nlohmann)／C++(simdjson)／Rust(serde_json)（`e3/`）
設計：Unix socket、逐行 JSON、每連線一執行緒（與 Hybrid2 相同模型）；`tools/call`，驗 method、回 id 與參數鍵數。負載產生器 `lg.c`（C、4 執行緒、每執行緒 15,000 次請求＋500 暖機）；兩種 payload：200 B 單長字串，與 300 個小鍵值（約 8 KB）。3 次交錯重複，持鎖。伺服器 CPU＝`/proc/pid/stat` utime+stime 差。**這不是 Hybrid2 的真實負載**（沒有 tool 執行、沒有 PRoot），只量「解析＋回應」這一層。
紅對照：壞 method、損毀 JSON，5 個 daemon 皆 0 位元組回應；好請求皆回 52–60 位元組。（首版 Python 紅對照使連線懸掛——**我的 daemon 缺陷**，已修並重跑，首次紅對照結果作廢。）

中位數（3 次的中位數，K=4）：

| daemon | payload | p50 µs | p99 µs | 吞吐 req/s | server CPU µs/req | idle RSS KB | HWM KB |
|---|---|---|---|---|---|---|---|
| Python json | 200 B | 151 | 855 | 19,356 | 58.9 | 13,628 | 14,232 |
| C jansson | 200 B | 12.2 | 43.9 | 176,484 | 9.7 | 1,348 | 2,268 |
| C++ nlohmann | 200 B | 12.7 | 60.9 | 146,521 | 11.3 | 3,296 | 3,988 |
| C++ simdjson | 200 B | 6.5 | 44.1 | 199,107 | 4.4 | 3,352 | 4,144 |
| Rust serde_json | 200 B | 8.8 | 43.6 | 184,940 | 5.8 | 1,960 | 2,300 |
| Python json | 300 鍵 | 365 | 1,386 | 8,933 | 119.7 | 13,616 | 14,588 |
| C jansson | 300 鍵 | 128 | 438 | 19,347 | 130.3 | 1,344 | 2,300 |
| C++ nlohmann | 300 鍵 | 142 | 627 | 17,932 | 140.0 | 3,304 | 4,248 |
| **C++ simdjson** | 300 鍵 | **14.2** | 58.3 | **146,716** | **9.5** | 3,336 | 4,268 |
| Rust serde_json | 300 鍵 | 65 | 248 | 36,068 | 65.8 | 1,968 | 2,548 |

讀法：
- **Python 在 4 路並行下 p50 約為 Rust 的 17 倍、server CPU 約 10 倍**（200 B）——與 GIL／直譯器成本一致；但單連線（K=1，一次試跑、非重複）p50 差只有 47 vs 34 µs，**GIL 只在並行時才現形**。
- **Rust 並不比 C 快**：200 B 時 Rust 5.8 vs jansson 9.7 vs simdjson 4.4 µs；300 鍵時 Rust 65.8 µs 比 simdjson（C++）慢 **7×**，而與 jansson 相比快 2×。**函式庫決定結果**；C／C++ 的最佳解析器（simdjson，aarch64 有 NEON 後端，未驗證）勝過 Rust 的 serde_json `Value`。Rust 若用 typed 反序列化（`#[derive(Deserialize)]`，需 serde_derive 相依）預期更快，**未量**。
- 即便是最慢的 Python，60–120 µs/req ⇒ 在 agent 請求率 ≤100 req/s 時使用率 <1.2%。因此**對 Hybrid2 的 0.608×，GIL 不太可能是主因**（`推導`；詳 LR-4）。
- 記憶體：Python 13.6 MB vs C 1.3 MB vs Rust 1.96 MB——差 ≈11.6 MB／daemon。

### E4　f8-redline：Python 參考 vs 既有 Rust 移植（`e4/`）
- 重建：9.4–9.8 s（`-j1` LTO，4,135 行零相依），**峰值 RSS 220 MB**（`getrusage`）；對照 gcc 編譯 jansson daemon 29 MB、g++＋nlohmann 288 MB、serde 版 190 MB。
- aarch64 交叉建置（`--target aarch64-unknown-linux-gnu`，`aarch64-linux-gnu-gcc` 作連結器）：10 s、635 KB（strip 前 4.3 MB 級是 debuginfo，release profile 已 strip），ELF aarch64；**未執行**。
- 正確性（我自己的比對，非官方 `test.sh`）：244 個 case，Rust vs `python3 -I -S f8-redline.py`，**位元組與 rc 全相同（0 差）**。官方 `test.sh` 因 `python3` 為 3.13（表由 3.12.3 產生）拒絕執行。
- 計時（輸入 `ls -la /tmp`，hyperfine 持鎖；原生 n=150、PRoot n=50）：

| 實作 | 原生 ms | PRoot ms | PRoot `wait4` |
|---|---|---|---|
| Rust | 1.62 | 6.06 | 40 |
| `python3 -I -S f8-redline.py` | 34.58 | 51.05 | 250 |
| `python3 f8-redline.py` | 36.68 | 58.55 | 320 |

扣掉 PRoot 啟動基線約 4.4 ms：Rust 約 1.6 ms、Python 約 47 ms（≈29×）。與 README 的裝置自報（Rust ≈15 ms vs Python ≈70–100 ms，含 `sh` 包裝）方向一致、比例（4.7–6.7×）較小，因為裝置數字含固定成本。**這是 F8 內「Rust 勝過 Python」最強的證據，但它勝的是「Python 啟動」而非「Rust 對 C」——C 版（若有）預期與 Rust 同量級（`推導`，未做 C 版：要手寫 re/json/shlex 語義，成本更高）。**

## 5. 實機任務包草稿（不執行；手機數字目前全部 `null`）

共通：只在隔離前綴；ABBA 交錯；平衡電源模式；先記錄 `low_power`／`speed_mode`；不動 `out8/`、`shard2/`、`f8-shard`、`f8-offload`、`f8-git`；ADB 用 `f8-adb-port`＋`-P 5038`；不碰 `com.termux.x11`／`:1`。

**P-R07-1　啟動 stop 預算（驗 LR-1）**
- 建置（由使用者授權的 Termux 側或雲端交叉）：`min.c` 動態／靜態（aarch64 glibc）、`min.rs` glibc 動態、`panic=abort`、`aarch64-unknown-linux-musl` 靜態（若連結器可用；否則標 `null`）、CA-1 client 的 C／Rust 兩版、`python3 -I -S -c pass`、`bash -c true`、`dash -c true`。
- 指令：在 `proot-fast8`（現役 fast9+09c 的副本前綴）下 hyperfine 風格 ABBA，n=50×3 輪；以現役 PRoot 的 stop 計數（若無，使用牆鐘）。
- **先凍結判準**：musl 靜態對 glibc 動態 C 牆鐘 ≤0.9× → LR-1 成立；差 <5% → 淘汰 LR-1；Python 對最慢編譯形式 <5× → 淘汰 LR-2 在裝置的動機。缺任一形式的有效資料 → INVALID（不是 FAIL）。
- 回退：刪前綴。

**P-R07-2　Hybrid2 慢化歸因（驗 LR-4）**
- 同一份 `scripts/f8_hybrid2_*.py` 與同一組 JSON／四路負載，分別在 (a) Termux Python 3.14（現行）、(b) PRoot Ubuntu Python 3.12／PGO（`R19` 同版對照）執行；加 `/proc/<pid>/stat` utime／stime 取樣判斷 daemon 是否單核飽和。
- 先凍結：若 (b) 相對 (a) 的 JSON 比值改善 ≥1.4× → 歸因直譯器建置；若四路並行 daemon CPU <60% 單核 → GIL 假說不成立；兩者皆不成立 → 標 `ROOT CAUSE NOT PROVEN`。
- 授權：隔離前綴、不改部署的 Hybrid 2.0。

**P-R07-3　daemon 實機語言對照（驗 LR-3）**
- 把 `e3/` 的 `lg.c`、`srv_c.c`（jansson 需 Termux `pkg` 版本；或改用無相依手寫掃描）以 Termux clang 建；Rust 版需 `aarch64-linux-android` 目標與 NDK 連結器（**Termux 上是否有 `rust` 套件與其版本：未驗證**；若無法建，標 `null`，不當作 0）。
- 量 p50／p99、server CPU／req、HWM；記憶體 watchdog `ulimit -v 1500000`（建置也要，rustc LTO 峰值雲端 220 MB，ARM 上 `null`）。
- 凍結：Python 相對 C 的 server CPU 比 ≥5× 且 idle RSS 差 ≥8 MB 才算「語言有差」；否則 LR-3 的效能理由淘汰。

**P-R07-4　USER_NOTIF 執行緒池 vs 單執行緒 vs ptrace（驗 LR-5，分離語言與架構）**
- 以 C 寫（或擴充 `f8x-mechbench`）supervisor：N=1、2、4 執行緒的 notify 池；tracee 取 1、4 個並行；操作 `newfstatat` 深度 6。對照：ptrace-secc、`sigsys`、native。在雲端先做（mechanism），再在裝置的 app seccomp 下做（先確認 `SECCOMP_FILTER_FLAG_NEW_LISTENER` 疊在 Android app filter 之上可用；事實表 A 已有單執行緒 35.7 µs）。
- 凍結：若 N=4 池對 4 並行 tracee 的每次呼叫成本 ≥0.8× 單執行緒（≈無改善）→ 池化不是槓桿；若 tracee=1 時池化無改善（預期）→ 與 F8 瓶頸（單 tracee）無關。
- 若使用者願意授權：另在隔離前綴放 `proot-next` aarch64 靜態檔（外部二進位**未驗證供應鏈**：先審 `Cargo.lock` 與 release 簽章），僅做 `stat`／`git status` 比較；啟動失敗即記 `INVALID`，不重試。

## 6. 我想挑戰的研究員（點名）

- **R01（CA-1 的 f8d／f8c 用 C）**：你的 C 選擇我**不挑戰**，E2 顯示語言差 ≤1 ms；但請回答：(a) 靜態 glibc client 在 PRoot 下 wait4 比動態還多（33 vs 27）——你選「靜態」的理由是否仍成立（若為免 `ld.so` 與免被 `LD_PRELOAD` 干擾，請明寫）？(b) daemon 解析 `/proc/<T>/environ`、`cmdline`（呼叫者 tracer 的 argv/env，由 repo 內程序可部分控制）是否做了長度與 NUL 邊界的 fuzz？C 的這個面是實際攻擊面，**我不主張換 Rust，但要求 fuzz 或 sanitizer 作為驗收**。(c) `PTRACE_O_EXITKILL` 是一行 C 補丁（Opus O10）——證明「為了安全重寫 PRoot」不必要。
- **R02（`fsmd.py`、`hook.c`）**：Python daemon 13.9 MB／repo；若同時監看 N 個 repo，是 N 個行程還是一個？請給出你的駐留記憶體預算上限。另 O9（git 2.55 內建 fsmonitor）已讓自製 daemon「降為過渡橋接」——**語言之爭在此被消解**：不寫程式就沒有語言問題。
- **R03**：你的 `c_rdv` 模型把喚醒成本當唯一主導項。語言層我只證明 stop 數會變，請確認「stop 數差 7」在你的模型下是 `7×c_rdv`（裝置約 0.2–0.3 ms），而不是更大的 runtime 效應。
- **R04**：顯示路徑已被判為非架構級；我不打算替 Vulkan／KGSL 找 Rust 綁定（`ash` 等）的用途——**若你有任何會常駐、要管理 GPU 資源的 daemon 候選，請告訴我，否則我視 GPU 資源管理為無 Rust 適用面**。
- **R05（`f8watchd.c`、Hybrid2 GIL 歸因、CA-8 記憶體預算）**：(a) 你或 Opus 曾把 Hybrid2 四路 0.608× 歸因於 GIL；我的 E3 顯示 Python daemon 單請求 CPU 約 60–120 µs，在 agent 請求率下使用率 <1.2%，請提供請求率實測或承認該歸因未證；(b) CA-8 的記憶體門檻（MemAvailable ≥1500 MB）下，一個 Python daemon（13.6 MB）與一個 C daemon（1.3 MB）的差，是否曾進入你的並行上限計算？
- **R06（CA-5 libf8fp 保持 C）**：我同意 `libf8fp` 必須留在 C（async-signal-safe、`LD_PRELOAD`、與 glibc 內部互動）。但請就 **LR-5** 回答：你第三輪對 USER_NOTIF 全面取代 ptrace 給 NO-GO，面對 proot-next 的「notify 執行緒池＋ptrace 只留 6 個 syscall」架構，你的 NO-GO 理由是否仍成立？外部 pons／neoproot／fake-chroot-ng 的作者自報數字與 `libf8fp` 路線的差別是什麼？
- **Opus**：O9／O10 的結論都沒有牽涉語言；請在統整時避免把「Rust 在 f8-redline 勝過 Python」外推為「Rust 在 daemon 勝過 C」。

## 7. 誠實界限

1. **全部雲端，全部 x86_64 與上游 PRoot**；Android app seccomp、Bionic、aarch64 實際執行、WALT／big.prime 排程、熱節流皆未涵蓋。裝置絕對值一律 `null`，上面的「裝置推導」只是 `Δstops×30–46 µs` 的乘法，不是量測。
2. `wait4` 次數是 proot tracer 自己的系統呼叫計數，**不等於 tracee 被攔 syscall 數**（含 proot 對 execve 的內部處理），只作相對比較。
3. E1／E2 的每格差距 0.5–0.8 ms 接近 σ（0.5–1.2 ms），n=60；**不能宣稱 C 與 Rust 的差異顯著**，只能宣稱 Python 與編譯語言的差異、以及 musl 靜態最低。
4. E3 只量「解析＋回應」，沒有 tool 執行、沒有 PRoot、請求 payload 為合成；Rust 版用 `serde_json::Value`（非 typed）；C 的 jansson 與 C++ 的 simdjson 不代表「C 的上限」；simdjson 在 aarch64 的表現**未測**；每執行緒一連線模型下的 K=4 吞吐受 4 vCPU 與負載產生器共用的影響（同機）。
5. **未建置、未執行 `proot-next`**：我嘗試在雲端 `cargo build` 它，被自動模式的權限分類器拒絕；我沒有試圖繞過。因此 §3 LR-5 對它的描述全來自其 README／ARCHITECTURE.md 原文（已讀）與作者自報數字，**沒有任何一項是我重現的**。「308 處 unsafe」是 `grep -rn unsafe src` 的計數，含註解與 shim。
6. 我也曾下了一個含 `rm -rf` 的指令被安全檢查擋下（沒有執行，且本來就沒必要）；已改為不刪除重做。
7. Termux 上 `rust`、`clang`、`jansson`、`simdjson` 套件的可用性與版本：**未查證**（雲端無 Termux）；`aarch64-linux-android` 目標與 NDK 連結器：**未測**。這兩項決定 LR-3 在裝置上是否能實際建置。
8. 先前技術：Rust 重寫 PRoot（proot-next）、同機制 C 實作（pons、neoproot、fake-chroot-ng）由 Opus 提供，我只讀了 proot-next 的頁面；**本輪沒有任何「首創」主張**。
9. 工具錯誤留痕：(a) Python daemon 首版紅對照使連線懸掛（我的缺陷），已修，首輪紅對照結果作廢；(b) 第一次 `bench3` 為先行探索（含 K=1），正式表格採 `bench3b`（K=4 的 3 次交錯重複）；K=1 的數字僅 1 次試跑，只作方向；(c) `/usr/bin/time` 不存在，改用 `getrusage` 取峰值 RSS；(d) rustc 預設產物含 debuginfo（4.3 MB），所有「大小」皆以 strip 後為準。

## 附：檔案索引
`e1/`（最小程式、`native1.json`、`proot1.json`）；`e2/`（`echod.c`、`cl_*`、`native2.json`、`proot2.json`）；`e3/`（`lg.c`、`srv_*`、`rsd/`、`bench3b.sh`、`bench3b.out`、`bench3.out`）；`e4/`（`f8-redline-rs` 副本、`rss.py`、`n4.json`、`p4.json`）；`e5/proot-next/`（只讀的 clone，未建置）。
