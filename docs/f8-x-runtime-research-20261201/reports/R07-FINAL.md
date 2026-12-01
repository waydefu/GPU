# R07 最終報告（第三輪）｜Rust 適用性與語言政策（Rust／C／C++／Python／Shell）

標記：`CLOUD-x86_64-VM`＝雲端實測（持 `$F8X/lab/.bench.lock`；x86_64、glibc 2.39、上游 PRoot `c0b2d09`、rustc 1.97.0、gcc 13.3、Python 3.13）；`推導`；`假說`；`作者自報`；`null`＝未量。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`，原始檔在 `$F8X/work/R07/`（`e1`～`e6`、`round1.md`、`round2.md`）。全程沒有碰手機、沒有改 `/home/user/GPU`、`$F8X/lab/` 或任何現役元件。

---

## 1. 摘要（最終立場）

1. **語言與架構是兩個變數，F8 上可觀測的差距幾乎都來自架構或函式庫，不是語言。** 本研究沒有任何一項證據支持「Rust 一律優於 C」；有兩項反例（simdjson〔C++〕比 serde_json〔Rust〕快約 7 倍；glibc 上 C 與 Rust 的啟動成本在負對照雜訊內不可分辨）。
2. **語言真正獨立起作用的只有四處**：(a) 短命程序的直譯器稅（Python 對編譯語言：實際工具扣基線約 19–29×）；(b) 常駐 daemon 的固定駐留（Python 約 13.6 MB，C／Rust 約 1.3–2 MB；但多 repo 共用單一 daemon 後差距只剩約 10 MB）；(c) 解析不可信輸入時的記憶體安全（Rust 可整類消除堆積溢位，但**不能**防 confused deputy、邏輯錯誤與 `unsafe` FFI）；(d) 與 glibc 內部／信號／`LD_PRELOAD` 互動的程式**必須是 C**。
3. **推薦語言政策（可被反駁，見 §4）**：CA-1 daemon 維持 **C＋sanitizer fuzz 閘＋`SO_PEERCRED` 身分閘＋每連線 fork**；`libf8fp`／PRoot 補丁維持 C；Hybrid2 的慢化先做**四因子歸因**（直譯器建置、分配器、版本、GIL／執行緒模型），歸因前不重寫；per-call 的 fail-closed 短命工具依 **LR-2 v3** 的實際工具判準決定是否編譯化（f8-redline 已是成功案例，n=1）；GPU 資源管理**無** Rust 適用面。
4. **我不提獨立的 Rust 候選（無 CA-9）**；提三個語言政策條目 LP-1（LR-2 v3）、LP-2（daemon 準入閘）、LP-3（Hybrid2 四因子歸因，只量不改），皆不改現役。
5. **proot-next（Rust 的 PRoot 重寫）**：其倍率（作者自報 1.1–2.8×）來自架構（每 syscall 一次往返＋只攔路徑類＋多 supervisor 執行緒），不是 Rust（R06 雲端池實驗：單 tracee 約 25 µs≈一次 ptrace stop，池大小無益，多 tracee 聚合 2.2–2.5×）；對已是單一 stop 的 fast9+09c 無預期優勢。**我未建置也未執行它**（原因見 §8）。
6. 手機數字目前**全部 `null`**。雲端只回答機制與相對排序。

---

## 2. 五語言 × 八面向比較表

證據等級：**A**＝本研究雲端實測且有負對照；**B**＝雲端實測無負對照、或推導；**C**＝他人實測／原始碼閱讀；**D**＝作者自報／假說。每格「效能上限／相容性／維護成本」；最後一欄為手機待驗項。

| 面向 | C | C++ | Rust | Python | Shell | 證據 | 手機待驗項 |
|---|---|---|---|---|---|---|---|
| **1. Runtime／短命程序啟動** | 上限最低成本：動態 22 wait4／5.5 ms（PRoot）；glibc 靜態**不**較少 stop（28）。相容性最佳（`libf8fp` 預載、fake_id0 語意）。維護低 | 動態 29／6.0 ms，多載 libstdc++；與 C 差在雜訊內。維護中 | glibc 動態 29／5.8 ms（與 C 差 +0.34 ms，**負對照漂 0.22 ms，不可分辨**）；**musl 靜態 15／4.1 ms（−1.34 ms，可辨）**，但不被 `libf8fp` 攔、看真 uid | 空程式 121–182 wait4／19–28 ms；**實際工具（f8-redline）硬化＋pyc 仍 43.9 ms vs Rust 6.5 ms** | bash 63 wait4／7.4 ms；dash 28／6.0 ms | A（E1、E1b、E4b） | fast9+09c 上 musl vs glibc 差；實際工具硬化 Python vs 編譯（P-R07-1′） |
| **2. 原生 daemon（Termux 側常駐）** | 上限高；idle RSS 1.3 MB；需手寫邊界檢查（R01：原版 899／1074 筆 ASan 報告）；維護中（須 fuzz 閘） | 3.3 MB；STL 方便；simdjson 解析最快 | idle 2.0 MB；堆積溢位整類消除；SCM_RIGHTS 需 `unsafe` 或 `libc` 相依；LTO 建置 220 MB 峰值 | idle 13.6 MB；4 路 p50 約 Rust 的 17×、server CPU 約 10× | 不適用（無常駐能力） | A（E3、E6）＋C（R01） | `aarch64-linux-android`＋NDK 連結器是否可建（`null`）；Bionic scudo 行為 |
| **3. 事件驅動 IPC（SCM_RIGHTS、epoll、inotify）** | 一等公民；R01 f8d/f8c 約 90＋45 行 | 同 C | **std 1.97 仍無穩定 SCM_RIGHTS**（`SocketAncillary` E0658）；自寫 38 行 FFI 可互通，`msghdr` 佈局跨 libc 不保證 | `socket.send_fds` 可用，但客戶端啟動 23–40 ms 抵銷 CA-1 優勢 | 無法傳 fd（需外部工具）；現行 f8-offload 約 24 次 exec＋輪詢＝問題本身 | A（E2）＋C | Bionic `cmsghdr`；Termux 側 daemon 被殺率 |
| **4. 記憶體管理／記憶體安全** | 手動；ASan／UBSan 可抓邊界錯（解析層邏輯與平台無關，雲端 x86 可 fuzz） | RAII 較好但未消除邊界錯 | 堆積寫入溢位不可能；讀取溢位→`None`／panic；**panic＝DoS**（直譯 C 寫法 110–146 次／2000 則） | 安全但 13 MB 固定稅 | 不適用 | A（E6）＋C（R01） | ASan 在 Termux clang 是否可用（`null`）；scudo 對堆積溢位的偵測 |
| **5. 共享索引（NCL、fsmonitor、影子 index）** | 若需自製：C（`f8watchd` 2.1→3.7 MB） | — | O9：**git 2.55 內建 fsmonitor daemon 讓自製 daemon 退場**；git 2.43 回 not supported | R02 `fsmd.py` 13.9 MB（單行程可多 repo，watch 約 0.21 kB／個） | shadow-index 同步膠水（非熱路徑，語言無關） | B＋C（R02、Opus O9） | PRoot 內 git ≥2.55 的套件決策；內建 daemon 的 cookie 寫入是否違反唯讀承諾 |
| **6. 多 Agent 調度（Hybrid2、f8-offload、並行）** | 可勝任；先決定並行模型 | 同 C | 可勝任；非必要 | **單行程多執行緒＋syscall 重度工作＝GIL convoy 6–19×**（R05；Hybrid2 `repo_tree_scan` 是 worker 執行緒內的 `os.walk`，`f8_hybrid2_tools.py:505,616`）；4 行程只慢 1.4–2.1× | 現役膠水；24 exec／539 stops | B＋C（R05、R01） | 裝置上 Hybrid2 四因子歸因（P-R07-2′） |
| **7. GPU 資源管理** | `LD_PRELOAD` SysV→memfd shim（條件式，不立案）必須是 C | — | **無適用面**（R04：無仲裁 daemon 的位置；`/dev/kgsl-3d0` 由 Turnip 在各行程內直接開） | — | — | C（R04 同意） | 無 |
| **8. Android ARM64 原生化／建置** | `aarch64-linux-gnu-gcc -static` 可編；Termux clang 為現成 | 同 C | `--target aarch64-unknown-linux-gnu` 可交叉建置（f8-redline 10 s、635 KB，未執行）；**Bionic 目標與 NDK 未測**；LTO 峰值 220 MB 在手機上需 `ulimit -v 1500000` 守門 | Termux Python 3.14 無 PGO／LTO；分配器與 glibc 不同 | 原生 | A（交叉編譯）＋`null`（Bionic） | Termux 套件 rust／clang／jansson／simdjson 版本與可用性（未查證） |

**證據不足聲明**：表中每個「手機待驗項」都是 `null`，不是 0。

---

## 3. 重要量測彙整（全部 `CLOUD-x86_64-VM`，持鎖）

| 實驗 | 方法與樣本 | 關鍵結果 | 檔案 |
|---|---|---|---|
| E1 最小程式 | `strace -f`、`strace -e trace=wait4 $PROOT`（tracer 側，**代理**，含 proot 自己的 execve 處理）、hyperfine（原生 n=200、PRoot n=60） | wait4：C 動態 22、靜態 28、C++ 29、Rust glibc 29／靜態 30／musl 15、`python -I -S` 121、bash 63、dash 28 | `e1/native1.json`、`proot1.json` |
| E1b LR-1 重量 | PRoot；`--warmup 20 -r 500`×3 輪；含**負對照**（位元組相同副本） | 負對照 −0.22 ms；Rust glibc +0.34；**musl −1.34（唯一可辨）**；C `fopen/fread` 讀 maps +5 wait4；強制 libgcc_s +1 | `e1/r1b_{1,2,3}.json` |
| E2 CA-1 client 等價物 | 六實作對 mini daemon；功能＋紅對照（無 daemon→rc 125） | PRoot：C 動態 5.84／靜態 5.34／C++ 6.22／Rust glibc 6.42／**musl 4.78**／Python 39.88 ms；語言差 ≤1 ms，Python 抵銷 CA-1 優勢 | `e2/` |
| E3 JSON-RPC daemon | 5 實作、K=4、15,000×4 次、3 次交錯；紅對照（壞 method／損毀 JSON 皆無回應） | 200 B：server CPU Python 58.9／jansson 9.7／nlohmann 11.3／simdjson 4.4／serde_json 5.8 µs/req；300 鍵：Python 119.7／jansson 130.3／nlohmann 140.0／**simdjson 9.5**／serde_json 65.8；idle RSS 13.6 MB vs 1.3–3.3 MB | `e3/bench3b.out` |
| E4／E4b f8-redline | 原生 n=150、PRoot n=50；244 case 位元組比對 | Rust 6.06／6.48 ms；`python -I -S` 51.05／52.89；**硬化＋pyc 43.95**；扣基線約 19–29×；wait4 40 vs 250 | `e4/n4*.json`、`p4*.json` |
| E4 建置 | `getrusage` 峰值 RSS | f8-redline LTO 9.8 s／220 MB；serde daemon 190 MB；g++＋nlohmann 288 MB；gcc＋jansson 29 MB | `e4/rss.py` |
| E6 f8d 解析層 Rust 移植＋R01 fuzzer | 3 種子×2002 則 | 慣用 Rust panic 0；直譯 C 寫法 panic 146／110／132；T 自報照樣被接受 | `e6/f8parse.rs`、`fuzz.py` |

---

## 4. 語言政策條目（章程十項；每項皆可反駁）

### LP-1　LR-2 v3：per-call 短命工具的編譯化準入（**採 Opus 裁決的判準**）

**入場判準（Opus 裁決，2026-12-01）**：以「**實際工具、兩邊都套用硬化旗標（Python `-I -S -E`＋pyc；編譯版同樣最佳化）、扣除 PRoot 啟動基線後的端到端比值**」為準。逐個工具決策；**空程式 `-c pass` 比值只作直譯器稅的下限，用於初篩，不作入場依據**。

1. **盲點**：每個 per-call 的 Python 腳本在 PRoot 下固定付數十 ms；`CLAUDE_CODE_SHELL_PREFIX` 讓 hook 與 MCP 每次都被包。
2. **根因**：Python 啟動 121–250 wait4＋匯入（`python -X importtime`：`json` 累計 13 ms、含 `re` 11 ms）；與工具工作量無關。`pass` 本身 18.3 ms，f8-redline 的其餘約 25 ms 是匯入與編譯。
3. **可反駁假說 H-LP1**：對 per-call、fail-closed 的工具，硬化後比值（扣基線）≥10× → 編譯化；<5× → 只做硬化＋pyc；5–10× → 不做，除非呼叫頻率×差值證明值得。**會推翻它**：裝置端實際工具硬化版比值 <5×；移植語義偏差無法由差分測試壓到 0；工具呼叫頻率 <1 次／分鐘。
4. **性質**：既有技術（f8-redline-rs 已在倉庫）；**新增的只有「量化準入規則」與「以實際工具為母體」**，不宣稱首創。
5. **成本模型**：`節省 = 呼叫次數 × (T_py,hardened − T_native)`；`移植成本 ≈ 5.3 × 原行數`（**n=1**，不可外推）＋與 CPython 版本綁定的永續維護。雲端實證：f8-redline 扣基線 Rust 約 2.1 ms、Python-pyc 約 39.5 ms、原版約 48.5 ms；硬化＋pyc 本身即省 17–31%。
6. **最小原型**：已做；`e4/f8-redline-rs`（零相依 4,135 行；9.8 s、220 MB 建置）；pyc 啟動樁 `e4/pyc/`。
7. **正／負／差異測試**：正—244 case Rust 與 `python3 -I -S` 輸出位元組與 rc 全相同（官方 `test.sh` 因 CPython 3.13≠3.12.3 的版本護欄拒跑，屬 `INVALID` 非 `FAIL`）；負（紅）—`killall foo` 兩者皆 deny；差異—drift guard 將不一致交回 Python。
8. **相容性與失敗條件**：字元類、JSON 邊界隨 CPython 版本漂移；musl 靜態會失去 `libf8fp` 的 fake_id0 視角；Bionic 目標未測。
9. **可重現**：`flock $F8X/lab/.bench.lock hyperfine -N --warmup 3 -r 50 --input in2.json "$PROOT <工具>" …`（見 `e4/run4b.sh`）。
10. **回退與淘汰**：既有 drift guard 自動交回 Python；準入判準不達即淘汰。**已知母體**：repo 內 per-call Python 僅 f8-redline（已 Rust 化）；repo 外（`~/.claude/hooks` 等）`null`，需 P-R07-5 清點。

### LP-2　LR-3：常駐 daemon 準入閘（信任邊界→並行模型→共用→語言）

1. **盲點**：CA-1 `f8d`（C）、R02 `fsmd.py`（Python）、R05 `f8watchd.c`（C）、Hybrid2（Python）各自選語言，沒有共同判準，也沒有「從 guest 來的輸入要驗收什麼」。
2. **根因**：把「請求率、並行深度、信任邊界、駐留記憶體、與 libc 互動」混為一談；R01 的 fuzz 證明 C 原型在**非惡意**輸入（>60 個環境變數）即堆積寫入溢位。
3. **可反駁假說 H-LP2（決策順序）**：
   1. **信任邊界**：輸入來自較低信任方（guest）→ 驗收必含 (a) sanitizer 突變 fuzz，**0 報告**（R01 修正版：3 種子×2000 則）；(b) 身分由核心提供者驗證——`SO_PEERCRED` 取 client pid 與 uid、讀其 `TracerPid` 必須等於所稱 T，**不信客戶端自報**；(c) 每連線 fork（崩潰只殺子行程）或等價隔離。**這四項與語言無關**（E6：Rust 移植照樣接受自報 T）。
   2. **並行模型**：最大同時在途重請求數 K 與單請求 CPU＋syscall 量；K≥2 且單請求 ≥1 ms → 不得用單行程多執行緒 Python（R05：6–19×）；改多行程 worker 或 C／Rust 單行程。
   3. **共用**：多 repo／多 agent 優先共用一個 daemon（R02：13.9 MB 為固定稅，watch 僅 ≈0.21 kB／個）。
   4. **語言**：需 async-signal-safe／`LD_PRELOAD`／glibc 內部互動 → **C**；解析複雜且會長期演化的不可信格式 → 記憶體安全語言**或**「C＋fuzz 閘」二選一；其餘看維護成本。
   **會推翻它**：有人在修正後的 C daemon 找到 fuzz 漏掉的記憶體缺陷（黑箱突變≠覆蓋導向）→ 往 Rust 傾斜；或 Hybrid2 的裝置請求率實測 >5,000 req/s。
4. **性質**：既有技術的組合與驗收順序；E6 的「Rust 移植解析層以同一 fuzzer 比對」為**原創實驗設計**（先前技術未查證，不宣稱首創）。
5. **成本模型**：C 路線 = 一份 `fuzz.py`＋ASan 建置＋CI 紀律；Rust 路線 = 移植（解析層約 35 行與 C 同規模）＋ `unsafe` FFI（`recvmsg`／`cmsghdr`）；兩者的差異是「紀律成本 vs 語言保證」。
6. **最小原型**：R01 `ca1/r07/f8d-parserfix.c`＋`fuzz.py`；我的 `e6/f8parse.rs`。
7. **正／負／差異測試**：C 原版 ASan 899／1074 筆（紅對照，應紅）→ 修正版 0；Rust 慣用 0 panic；Rust 直譯 C 110–146 panic（紅對照：證明 harness 能偵測邊界錯）；自報 T 的 confused deputy 在兩種語言皆存在，修法為 `SO_PEERCRED`＋`TracerPid`（R01 已驗：自報 T→`rc 125`）。
8. **相容性與失敗條件**：fuzz 在雲端 x86 只覆蓋解析層邏輯；aarch64／Bionic 的 `cmsghdr` 佈局差異不在覆蓋內；`vec![0; n]` 對攻擊者控制的巨大 n 在 Rust 是 abort（`假說`，未測）。
9. **可重現**：`cd $F8X/work/R07/e6; ./f8parse fz.sock idiom|naive & python3 fuzz.py <seed> 400 2000`（需 `dummy`）；R01 的 ASan 腳本在 `$F8X/work/R01/ca1/r07/`。
10. **回退與淘汰**：不採用即維持現狀；**重開 Rust 的條件**——解析面新增不可信格式（JSON 控制訊息、多欄位協定）、修補後 fuzz 仍持續找出新類缺陷、daemon 需多人長期維護而無 fuzz CI。

### LP-3　LR-4：Hybrid 2.0 慢化的**四因子**歸因（只量不改）

1. **盲點**：JSON 0.669×、四路 0.608× 的「GIL」歸因未驗證（事實表 D、Haiku H1-2、R05 承認「未證」）。
2. **根因（假說，四因子，不互斥）**：(a) 直譯器建置（Termux Python 3.14 無 PGO／LTO／computed goto）；(b) **分配器**（Bionic scudo vs glibc；R02 雲端 `PYTHONMALLOC=malloc` 使 `json.loads` 慢 36–40%）；(c) 版本（3.14 vs 3.12）；(d) **GIL／執行緒模型**（Hybrid2 `repo_tree_scan` 在 worker 執行緒內以 Python `os.walk` 執行；R05 雲端：同行程 4 執行緒 vs 4 行程，tree scan 6.4×、字面搜尋 13.5×、混合 11.7×、純 C JSON 1.9×）。
3. **可反駁假說 H-LP3**：四路 0.608× 與 JSON 0.669× 的成因**不是單一因子**；若 (b) 單獨解釋 ≥30% → 解法是路由到 glibc Python；若 (d) 的多行程 worker 版恢復四路 makespan ≥1.4× → 解法是改並行模型；(a)(b)(d) 任一單獨解釋 ≥70% → 關閉「Rust 重寫 Hybrid2」。**會推翻「GIL 是主因」**：daemon 四路並行期間 CPU <60% 單核，或 `voluntary_ctxt_switches` 無 convoy 跡象。
4. **性質**：未驗證假說；撤回我第一輪「請求率低 ⇒ GIL 不可能」（R05 反駁成立：四路量的是同時送出的 makespan）。
5. **成本模型**：`T_makespan(K) ≈ max(T_tool)/k_eff + T_serial`；Python 執行緒池下 `k_eff` 因 GIL convoy 可低於 1（雲端 tree scan 4 執行緒比單一慢 13×）。雲端穩態 E3 的 60–120 µs/req 只描述「解析＋回應」，**不描述爆發下的 makespan**。
6. **最小原型**：R05 `gil.py`（雲端）；裝置版見 P-R07-2′。
7. **測試**：正—四格因子分別切換；紅對照—在同一直譯器同一建置下兩次相同配置的差距（噪音底）；差異—`PYTHONMALLOC` 切換。
8. **失敗條件**：Termux 無法切換分配器或取得 PGO 直譯器 → 該格 `null`（不是 0）。
9. **可重現**：R02 `r07-bench.sh`；R05 `gil.py`；裝置步驟見 §6。
10. **回退與淘汰**：純量測，無需回退；若四因子皆無法單獨解釋 → `ROOT CAUSE NOT PROVEN`。

### LP-4　記憶體安全閘門（併入 LP-2，獨立成條以便裁決）：sanitizer fuzz＋`SO_PEERCRED`

**適用**：任何接收 guest／同 uid 低信任輸入、且在 PRoot 之外以原生視角執行的常駐元件（CA-1 f8d、CA-1N 的原生 git 路由、任何未來新增者）。

**威脅模型（有條件）**：呼叫者是同 uid guest；PRoot 不是安全邊界；daemon 被劫持＝**PRoot 路徑翻譯之外的原生碼執行**，等於繞過 rootfs 限制與 F14／F15／fake_id0 的保護語意（章程紅線：不得為效能放寬安全限制）。因此價值**非零，也不是防遠端攻擊**；R01 的兩類缺陷是非惡意輸入即可觸發的可靠性缺陷。

**Rust 能防／不能防（E6，與 R01 原版 C 對照）**

| 缺陷類 | 原版 C | 慣用 Rust | 直譯 C 的 Rust | 修法 |
|---|---|---|---|---|
| ① argv 少算 tracer environ 項數（堆積寫入） | 899／1074 筆 | 不可能 | 不可能 | `nt+na+ng+64`；fuzz 驗收 |
| ② 宣告 elen 大於實際長度（讀取溢位） | 有 | `None`／錯誤，0 panic | **panic 110–146／2000** | `memchr`／`.get()` |
| ③ client 自報 T（confused deputy） | 有 | **有** | **有** | `SO_PEERCRED`＋`TracerPid` |
| ④ `exe` 白名單、TOCTOU、環境注入 | 有 | 有 | 有 | 設計與測試 |
| ⑤ `recvmsg`／`fork`／`exec` FFI | C | `unsafe` | `unsafe` | 縮小面積＋fuzz |

**閘門內容（GO 條件）**：(1) 解析層以 ASan＋UBSan 建置的突變 fuzz，≥3 種子×2000 則 **0 報告**，且紅對照（原版或故意移除邊界檢查的版本）能報；(2) T 不由 client 自報（`SO_PEERCRED`＋`/proc/<peer>/status` 的 `TracerPid`），紅對照：偽造 T→`rc 125`；(3) `/proc/<T>/exe` 必須在允許清單內（f8-shard 現有同類限制）；(4) 每連線 fork。**可反駁條件、重開 Rust 的條件、淘汰條件見 LP-2 第 3、10 點。**
**替代成本**：C＋fuzz＝一份 fuzzer＋CI 紀律（R01：數分鐘找到 ①②）；Rust＝移植＋`unsafe` 面。**我不主張把 f8d 換 Rust。**

### LP-5（資訊性，不立案）LR-1 v2：啟動 stop 預算＝設計備註

glibc 動態 C／C++／Rust 在 PRoot 下不可分辨（負對照漂 0.22 ms）；只有 musl 靜態可辨（−1.34 ms，x86 上游 PRoot）。**適用範圍僅**不需 fake_id0／路徑語意的短命 CLI（如 CA-1 client）；GUI／廠商二進位不適用；musl 靜態不被 `libf8fp` 攔。保留靜態的理由皆非效能：免 `ld.so`、免 `LD_PRELOAD` 干擾（R01）。**淘汰條件**：fast9+09c 上 musl 對 glibc 動態 C 的差 ≤負對照漂移 2 倍 → 關閉。

---

## 5. 對其他研究員候選的語言建議與評分（詳 `matrix.json`）

| 候選 | 語言建議 | 理由（一句） |
|---|---|---|
| CA-1 | **C＋fuzz 閘＋`SO_PEERCRED`；client 靜態（優先 musl，若工具鏈可用）** | 語言差 ≤1 ms（E2）；缺陷類①②由 fuzz 抓；自報 T 與語言無關 |
| CA-1N | 沿用 CA-1 daemon（C）；repo 合格閘與拒絕清單屬邏輯而非語言問題 | 安全面的主要風險是 git 子程序環境，不是記憶體 |
| CA-2 | 能用 git ≥2.55 內建 daemon 就不寫；過渡橋接用**單一 per-user daemon**（C），影子 index 同步用 shell | 語言之爭被 O9 消解；13.9 MB 為直譯器固定稅 |
| CA-3 | 無新 daemon；遷移器用 shell＋git | 語言無關 |
| CA-4 | `sched_setaffinity` 一行掛在 CA-1 daemon（C） | 語言無關 |
| CA-5 | **必須 C**（`libf8fp`：async-signal-safe、`LD_PRELOAD`、glibc 內部互動）；SIGSYS 路線 S3'（fake-chroot-ng）屬 C | Rust 無優勢 |
| CA-6 | 語言無關；不採 proot-next | 收益來自架構，且未在 Android 驗證 |
| CA-7 | 若有 shim 必須是 C（`LD_PRELOAD`） | R04 同意 |
| CA-8 | 先定並行模型（多行程 vs 多執行緒），再談語言；`f8watchd` 維持 C | R05：4 行程 Python 只慢 1.4–2.1× |

**總排序（我的語言／實作成本視角，非全局裁決）**：CA-1 > CA-3 > CA-2 > CA-5 > CA-8 > CA-4 > CA-1N > CA-7 > CA-6。**我最不同意的一點**：把「Hybrid2 四路 0.608× ＝ GIL」寫成已證事實（事實表 D 與 STAGE7-3 第 66–67 行「根因已證實」）——我與 R05 一致認為未證，且四因子都可能參與。

---

## 6. 實機任務包（皆**不在本研究執行**；需使用者授權；不碰 Stable `com.termux.x11`／`:1`；不改現役 `out8/`、`shard2/`、`f8-shard`、`f8-offload`、`f8-git`、Hybrid 2.0 部署）

共通：隔離前綴；ABBA 交錯；平衡電源模式並先記錄 `low_power`／`speed_mode`；ADB 用 `f8-adb-port` 與 `-P 5038`，測完 `adb -P 5038 kill-server`；程序比對用 `/proc/*/comm`；記憶體 watchdog `ulimit -v 1500000`；`MemAvailable` ≥1500 MB 才啟動；量不到寫 `null`。

### P-R07-1′　短命 client／工具的啟動成本（驗 LP-1、LP-5）
- **授權類別**：Termux 前綴內建置並執行自編程式（交叉建置在雲端、複製到前綴）。
- **對象**：CA-1 client 的 {glibc 動態 C、musl 靜態 C、musl 靜態 Rust〔若連結器可用，否則 `null`〕}＋**實際 f8-redline：Python 硬化（`-I -S -E`）＋pyc 版 vs Rust 版**；在 **fast9+09c 的副本前綴**下。
- **指令**：hyperfine 風格 ABBA，n≥500、3 輪，含位元組相同的負對照；若可得，同時記 `wait4`（tracer）與 `sysenter`（R01 的 `-v 5`）兩口徑。
- **先凍結判準**：(a) musl 對 glibc 動態 C 的牆鐘差 ≤ 負對照漂移 2 倍 → 關閉 LP-5（LR-1）；(b) 實際工具硬化版 Python 對編譯版比值（**扣除 PRoot 啟動基線**）≥10× → LP-1 成立；<5× → 關閉 LP-1 的裝置動機；5–10× → 視頻率；(c) 缺任一格有效資料 → `INVALID`（不是 `FAIL`）。
- **失敗條件**：任一形式輸出／rc 與參考不同；負對照漂移 >1 ms（量測無效）。**回退**：刪前綴。

### P-R07-2′　Hybrid 2.0 慢化四因子（驗 LP-3）
- **授權類別**：隔離前綴內執行；不改部署的 Hybrid 2.0。
- **指令**：同一份 `scripts/f8_hybrid2_*.py`、同一組 JSON 與四路負載（STAGE7-3 的同款），分格：(a) Termux Python 3.14（現行）；(b) PRoot Ubuntu Python 3.12（PGO）；(c) 在 (a) 或 (b) 上以 `PYTHONMALLOC=malloc` 切換分配器；(d) daemon 改多行程 worker（若不需改部署碼，用外層封裝）。每格 n≥10 對，記 daemon 的 utime＋stime、thread 數、`voluntary_ctxt_switches`。
- **先凍結判準**：(b) 相對 (a) 的 JSON 比值改善 ≥1.4× → 直譯器建置為主；(c) 單獨改善 ≥30% → 分配器為主；(d) 恢復四路 makespan ≥1.4× → 並行模型為主；daemon CPU <60% 單核 → GIL 否證；皆不達 → `ROOT CAUSE NOT PROVEN`。
- **失敗條件**：Termux 無法切換分配器或取得 3.12 → 該格 `null`。

### P-R07-3′　daemon 語言實機對照（條件式：僅當 CA-1 裝置判準通過才做）
- **授權類別**：Termux 前綴自編。先做唯讀煙霧測試：Termux `clang -fsanitize=address` 是否可用、`rust`／`jansson`／`simdjson` 套件版本。
- **凍結**：Python 相對 C 的 server CPU 比 ≥5× 且 idle RSS 差 ≥8 MB 才算「語言有差」；否則效能理由淘汰。Rust 需 `aarch64-linux-android`＋NDK，無法建置 → `null`。

### P-R07-4　notify 池（併入 R06 的 `notifpool.c` 裝置包，不重複）；加 R04 的 GUI 共存 p99 判準。若使用者願意授權：另在隔離前綴放 `proot-next` aarch64 靜態檔（先審 `Cargo.lock` 與發佈簽章），僅做 `stat`／`git status` 比較，啟動失敗記 `INVALID`，不重試。

### P-R07-5　per-call Python 腳本清點（**唯讀**）：列出 `~/.claude/hooks`、MCP shim 中的 Python 檔名、行數、匯入，供 LP-1 母體使用。

### P-R07-6　f8d 的 fuzz 閘 CI（雲端即可，不需手機）：把 R01 的 `fuzz.py` 與 ASan 建置固定成腳本，CA-1 每次修改解析層前後各跑一次；**這不是實機任務，需使用者／Opus 決定是否納入 CA-1 的 GO 條件**。

---

## 7. 三輪中撤回／被推翻的主張（淘汰紀錄）

| # | 主張（輪次） | 結局 | 依據 |
|---|---|---|---|
| 1 | 「靜態連結＝少 stop」（R1，隱含於 CA-1 client 討論） | **撤回** | 靜態 glibc 28 wait4 > 動態 22（E1）；R01 以 sysenter 計 17 vs 18，方向一致 |
| 2 | 「`/proc/self/maps` 是 Rust glibc 多付的**唯一**原因」（R1） | **撤回「唯一」**；改為「maps 讀取＋libgcc_s 足以解釋 +6–7 wait4」 | R03 受控實驗：raw open/read/close 僅 +1；我的 `fopen/fread` 型態 +5、libgcc_s +1（E1b）；牆鐘上不可證 |
| 3 | 「LR-1 啟動 stop 預算可立案」（R1） | **降級為設計備註** | E1b：glibc 類差距在負對照雜訊內；僅 musl 可辨；fast9+09c 上很可能落入淘汰條件（R03） |
| 4 | 「請求率低 ⇒ GIL 不可能是 0.608× 主因」（R1） | **撤回推論**；GIL 改為「有結構性理由、仍未證」 | R05：四路量的是爆發 makespan；執行緒 vs 行程 6.4–13.5×；Hybrid2 的 `os.walk` 在 worker 執行緒內（`f8_hybrid2_tools.py:505,616`） |
| 5 | 「LR-4：≥70% 由直譯器建置解釋」（R1） | **改為四因子設計，不預設主因** | R02：PGO 對 `json` 只 ±20%；分配器單獨 +36–40% |
| 6 | 「daemon 數 ≥5 才使記憶體可感」的前提「每 repo 一個行程」（R1） | **前提撤回** | R02：單行程可服務多 repo，watch 僅 ≈0.21 kB／個 |
| 7 | 「語言決策規則以請求率為第一條」（R1） | **改寫**為信任邊界→並行模型→共用→語言 | R01 fuzz、R05 |
| 8 | 「Rust 的 +7 stop 在 CA-1 上有意義」（R1） | **縮小**：對 CA-1 v2 影響 ≤6% | E2：語言差 ≤1 ms |
| 9 | 「Rust 可能是 daemon 效能首選」（R1 前提） | **推翻** | E3：simdjson（C++）比 serde_json 快 2–7×；serde_json 只比 jansson 快約 2× |
| 10 | 「GPU 資源管理可能有 Rust 適用面」（R1） | **關閉** | R04：無仲裁 daemon 的位置；顯示面主成本是 memcpy |
| 11 | 「LR-5：採用 proot-next／以 Rust 重寫 PRoot」 | **淘汰** | R06：收益來自架構；對 fast9 無預期優勢；其 `unsafe` 308 處（grep）、無 Android 描述；`PTRACE_O_EXITKILL` 之類問題是一行 C 補丁（Opus O10） |
| 12 | 「LR-2 淘汰線 5× 取自 `-c pass`」 | **以 Opus 裁決改為實際工具、兩邊硬化、扣基線** | R02 的 4.2× 是空程式母體；我的 E4b 實際工具約 19×（扣基線） |
| 13 | 「Hybrid2 JSON 慢化用 E3 解析成本證明不是 GIL」 | **撤回** | E3 只量低飽和穩態的「解析＋回應」 |
| 14 | 「單一整合 daemon（CA-1＋CA-2＋工具路由）」 | **淘汰** | 把不同信任等級放進同一爆炸半徑；O9 使 CA-2 daemon 趨近消失 |
| 15 | 工具錯誤：首版 Python daemon 紅對照使連線懸掛（我的缺陷） | **首次紅對照結果作廢，已修並重跑** | `e3` |

---

## 8. 誠實界限

1. **全部雲端 x86_64、上游 PRoot（非 fast9+09c）**。Android app seccomp、Bionic、aarch64 實際執行、WALT／big.prime 排程、熱節流皆未涵蓋；aarch64 僅做**編譯檢查**（`aarch64-linux-gnu-gcc -static`、`--target aarch64-unknown-linux-gnu`，無 qemu，未執行）。裝置數字一律 `null`；文中「裝置推導」僅 `Δstops×30–46 µs` 的乘法，且同 SoC 的 DroidDeck（作者自報）顯示跨核約 34–36 µs、同核約 6 µs，範圍寬約 6×。
2. **proot-next 未建置、未執行**：我在雲端嘗試 `cargo build` 該第三方原始碼，被自動模式的**權限分類器拒絕**；我沒有以其他方式繞過。因此對它的描述全來自其 README／ARCHITECTURE.md 原文（已讀）與作者自報數字，**沒有任何一項由我重現**；「308 處 unsafe」是 `grep -rn unsafe src` 的計數（含註解、shim、測試）。pons、neoproot、fake-chroot-ng、DroidDeck 同樣只是作者自報，按 R06 的六項採信規則一律降為假說。
3. `wait4` 次數是 proot tracer 自己的系統呼叫計數，**不等於**被攔 syscall 數；R01 的 `sysenter` 口徑不同，絕對值不可互換。
4. E1／E2 中 glibc 類程式的牆鐘差距 ≤0.5 ms 接近噪音；**只有 musl（−1.34 ms）與 Python（>14 ms）的差異可宣稱**。
5. E3 只量「解析＋回應」，無 tool 執行、無 PRoot、合成 payload；Rust 版為 `serde_json::Value`（非 typed）；simdjson 在 aarch64 未測；負載產生器與 daemon 同機搶 4 vCPU。**E3 不得用來證明或否證 GIL。**
6. E4／E4b 只有 **f8-redline 一支工具（n=1）**；pyc 啟動方式與實際部署方式的差異未驗；官方 `test.sh` 因版本護欄未能執行（我的 244 case 比對為自行實作）。
7. E6 只移植**解析層**，不含 `recvmsg`／`fork`／`exec`；「慣用／直譯 C」的分法由我設計；R01 的 C 數字（899／1074、修正後 0）為其自報，我讀原文與日誌但**未重跑**；fuzz 為黑箱突變，0 報告≠無缺陷。
8. Termux 上 `rust`、`clang -fsanitize=address`、`jansson`、`simdjson` 的可用性與版本、`aarch64-linux-android` 目標與 NDK 連結器：**未查證**。
9. 我未讀 pons／neoproot／fake-chroot-ng 原始碼；沒有做網路先前技術的系統性查證，因此**本報告沒有任何「首創」主張**（Rust 重寫 PRoot 與同機制 C 實作由 Opus 提供）。
10. 工具錯誤留痕：首版 Python daemon 紅對照懸掛（已修，首次結果作廢）；`rm -rf` 指令曾被安全檢查擋下（沒有執行、本就不必要，改為不刪除重做）；第一次 `bench3` 為探索性、K=1 僅單次，正式表格採 `bench3b`；`/usr/bin/time` 不存在，改用 `getrusage`；rustc 預設產物含 debuginfo（4.3 MB），所有「大小」以 strip 後為準。

## 9. 檔案索引
`$F8X/work/R07/round1.md`、`round2.md`、`final.md`、`matrix.json`；`e1/`（最小程式、`native1.json`、`proot1.json`、`r1b_*.json`）；`e2/`（CA-1 client 六實作、`echod.c`）；`e3/`（`lg.c`、`srv_*`、`rsd/`、`bench3b.out`）；`e4/`（f8-redline 副本、`p4*.json`、`n4*.json`、`pyc/`、`rss.py`）；`e5/proot-next/`（只讀 clone，未建置）；`e6/`（`f8parse.rs`、`fuzz.py`、`dummy.c`）。
