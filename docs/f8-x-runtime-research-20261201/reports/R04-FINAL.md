# R04 最終報告（第三輪）｜GPU 與即時圖形／CA-7 顯示：MIT-SHM 實際路徑判定與互動延遲分解

標記：【既有證據】倉庫已發布紀錄；【推導】由既有紀錄計算；【雲端實測】`CLOUD-x86_64-VM`（計時皆持 `flock $F8X/lab/.bench.lock`）；【原始碼】；【假說】。`null ≠ 0`。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`；原始檔與腳本在 `$F8X/work/R04/exp/`（輸出 `exp/out/`）、`$F8X/work/R04/{tx11,mesa,xs}/`（原始碼副本）。

## 1. 摘要（最終立場）

1. **GPU／顯示不是架構級機會。** 由既有凍結 JSON 重算（`evidence/session/gl/electron-bench-01-rep01|rep02/r0*-v*.json`，唯讀）：顯示路徑（X3＋Activity）占 Cursor session CPU 僅 5.3–7.6%（12 個 phase），Amdahl 上限就是這個數。我沒有找到任何能達到「顯示重開條件」（p95 frame time −10% 或顯示路徑 CPU −15%）的證據，維持 PAUSED。
2. **MIT-SHM 疑點：從「很可能壞了」降為「設計上通、實測無資料」。** 現役 `proot-fast8` 以 `PROOT_WITH_LIBANDROID_SHMEM=true` 建置；`--sysvipc` 時 `shmget` 轉給 libandroid-shmem，Termux:X11 預設也用同一套模擬，id 空間共用【原始碼】。但 Mesa WSI 在裝置上 `has_mit_shm` 曾判定失敗（`GL-PRESENT-01-RESULT.md`，原因未查），Chromium／Electron 實際走 ShmPutImage 還是 PutImage **從未被量**。
3. **就算 MIT-SHM 壞了，對日常文字負載收益也近乎零。** 雲端新增（本輪，§2.6 實驗 H）：小面積更新（300×40，60 fps）SHM 開／關總 CPU 都是 0.111–0.126 核、無法分辨；只有整窗高幀率才出現 2.25×（0.301→0.677 核）。收益**與損傷位元組成正比**，Cursor 文字負載估 ≲0.04 核（≲4%，在 A/A 雜訊 5.1% 之內）。
4. **input-to-photon 是真正的未量變數**，與 GPU 加速無關；它需要的只是一個零風險、無相機的時戳分解（任務包 T3）。
5. **CA-7 定位：低優先、先量再說。** 只做零成本的唯讀探針 T1′（SHM 是否通）與 T3（延遲分解），並預先凍結門檻；達不到門檻就整條淘汰。任何對 X3／lorie／Mesa 的修改不在本候選授權範圍。
6. 協作結論：CA-4（同核）**不得涵蓋 GUI shard**（§3.1，雲端：載荷≈1 核時單核綁定開始掉幀）；CA-6 的 AVF **只適合 headless**（§3.2，VM 內顯示退化為核心 PutImage）。

---

## 2. CA-7 完整規格（章程十項）

### 2.1 技術盲點與問題定義
- 日常 GUI（Electron／Chromium）的像素與 CPU 成本真正花在哪、用戶「感覺」的延遲有多少，兩者都沒有數字。前人把問題設成「2D 要不要 GPU 化」，量尺是 X3 核數或 V2/V0 倍數；沒人問 (i) 客戶端呈現器的傳輸格式、(ii) 儀器本身的擾動、(iii) input-to-photon。
- 具體疑問：(Q1) PRoot client→X3 的 MIT-SHM 實際通不通？(Q2) 日常 PutImage 流量多大？(Q3) 端到端互動延遲各段多長？

### 2.2 現有架構產生問題的根本原因
1. 量測焦點偏：GL-PRESENT／Gate A 系列以 X3 核數與單一 op 延遲為尺，Electron 的呈現成本在 client 的 Viz compositor thread（雲端：同負載 SHM 關閉時該 thread 0.158→0.486 核，X3/Xvfb 只 0.049→0.099），被算進「Cursor session」黑箱。
2. 儀器擾動：ELECTRON-BENCH-01 的 rAF 記錄器永遠運行；V0 打字 96 fps（實際只有 20 字/s）、V2 打字 57 fps，p95 被 vsync 量化（25.0 ms ＝ 120 Hz 的 3 個 vsync）而不是「卡在 40 Hz」。
3. 無延遲量法；R34（unbuffered dispatch）因此一直 HOLD；「點擊 RTT p95 68–95 ms」是 Playwright→DOM 的 CDP 往返，不含合成／X／呈現／面板。
4. SHM 是否通跨三個元件（PRoot sysvipc 模式、libandroid-shmem、X3），各自文件都沒寫「端到端驗證過」。

### 2.3 可反駁假說（先凍結）
- **H7-A（SHM 狀態）**：現役 PRoot 內的 Chromium／Electron 在 `:3` 上，整窗持續更新 20 s，X3 request 統計中 MIT-SHM/3（ShmPutImage）位元組 ≥ 核心 PutImage（major 72）位元組的 90%。**反駁**：PutImage 位元組 ≥ 10%（SHM 沒通或部分失敗）。（兩個結果都有用：成立→CA-7 結案；反駁→才進 H7-B。）
- **H7-B（值不值得修）**：日常負載（Cursor scroll／type）的 PutImage 流量 B 滿足 `B × 1.3 ns/B` 換算後的 session CPU 占比 ≥ 15% 的「顯示路徑 CPU」或 ≥ 0.1 核。**反駁**：B < 77 MB/s（0.1 核對應的位元組率，雲端單位成本；裝置須另校準，見 T2）。
- **H7-C（延遲）**：120 Hz 模式下 input-to-photon p50 ≤ 55 ms；60 Hz 模式 ≤ 90 ms（我的估計模型，非量測）。**反駁**：實測 p50 超出上限 20% 以上，才說明顯示管線有可挖的尾巴，才把「X→renderer 只在 Choreographer tick 才交接」等設計列入調查；否則不立案。
- 淘汰：H7-A 成立 或 H7-B 反駁 → 修復路線（CA-7 的原型階段）關閉；H7-C 不超標 → 延遲路線關閉。

### 2.4 技術性質標記
- 唯讀探針（T1′）、X3 request 直方圖與 `/proc` 取樣：`既有技術`。
- 把 PRoot 啟動旗標、libandroid 模式、X3 request 型別、Chromium 的 SysV 映射四項交叉成一個判定：`原創組合`（先前技術未查證，不宣稱首創）。
- input-to-photon 無相機分解（`getevent -t`＋X3 request 時戳＋`dumpsys SurfaceFlinger --latency`）：`原創組合／未驗證假說`（先前技術未查證）。
- 若需要 fd 路徑 shim（`shmget` 改 memfd＋改寫 `ShmAttach` 為 `ShmAttachFd`）：`原創實作／未驗證假說`；**僅在 H7-A 反駁且 H7-B 成立時才開**。
- 事實：lorie 上游 HEAD 編入 MIT-SHM 1.2（`dix-config.h.in:101` `XTRANS_SEND_FDS`→`SHM_FD_PASSING`；`:69` `HAVE_MEMFD_CREATE`），雲端 Xvfb 功能驗證 `xcb_shm_create_segment`／`xcb_shm_attach_fd` 皆成功（`exp/shmfd.c`，輸出見 round2.md §5 實驗 G）；Chromium（`ui/base/x/x11_shm_image_pool.cc`）與 Mesa（`src/x11/x11_display.c`）**只有 SysV**，無 fd 路徑【原始碼】。fork `f592241` 未對照 → `null`。

### 2.5 理論上限與成本模型
- 單位成本（雲端，相對值）：核心 PutImage 比 SHM 多 ≈1.3 ns/B（客戶端 ≈1.1 ns/B、server ≈0.17 ns/B）≈ 5.2 ns/px；X3 DRI3 present 複製約 0.6 ns/px（GL-PRESENT-03，【既有證據】）。**手機絕對值 `null`**。
- 節省 ΔCPU ≈ B × 1.3 ns/B，B 為 PutImage 位元組率。
- 情境表（推導，B 為估計）：

| 情境 | B（MB/s） | ΔCPU 上限（核） | 判讀 |
|---|---|---|---|
| Cursor type | <5 | <0.007 | 無意義 |
| Cursor scroll（≈10 次整頁/s） | ≈30（未驗） | ≈0.04（≲4%） | 與 A/A 雜訊 5.1% 不可分 |
| 1080p30 在 1000×560 視窗 | ≈67 | ≈0.09 | 相對視訊解碼成本小 |
| 全窗 60 fps | 288 | ≈0.38 | 唯一大項，罕見 |
| 由 X3 scroll 0.028 核反推的絕對上界 | ≤165 | ≤0.21 | 僅上界，實際遠小（X3 還含 GL 上傳等） |

- Amdahl：不論 B 多大，顯示相關 CPU 在 Cursor session 中本來就只占 5.3–7.6%（X3＋Activity）；客戶端 PutImage 成本在 session 內，上限由 B 決定而不是 5–8%。
- 互動延遲模型（估計，非量測）：L ≈ 觸控採樣＋dispatch（4–10 ms）＋client 處理（Cursor scroll 約 9.5 ms CPU/幀）＋等 lorie 下一個 Choreographer tick（平均 0.5×8.3＝4.2 ms @120 Hz；8.3 ms @60 Hz；`lorieRedraw` 只在 callback 內把 damage 交給 renderer，`InitOutput.c:568-600`）＋renderer 上傳＋swap（1–2 ms）＋SurfaceFlinger latch 1–2 vsync（8–17 ms）＋面板 → 120 Hz 約 35–55 ms，60 Hz 約 55–90 ms。

### 2.6 最小原型與雲端實驗
**最小原型＝無（只有探針）**：T1′（唯讀判定 SHM 路徑）與 T3（延遲分解）。不改任何元件。

**雲端實驗（全部 `CLOUD-x86_64-VM`）**：共同設定見 round1.md §4；腳本 `exp/run.sh`、`exp/run2.sh`、`exp/srv.py`、`exp/srv2.py`、頁面 `exp/page*.html`；每個臂皆在 `flock` 下單獨執行，量測窗 15 s。

| 實驗 | 目的 | 樣本 | 結果（總核） | 原始檔 |
|---|---|---|---|---|
| A（整窗滾動 60 fps） | SHM 開 vs 關 | 3＋3，交錯 | 0.301（0.293–0.306）vs 0.677（0.668–0.687）＝2.25× | `out/shm1_{a,b,c}.json`、`out/shm0_{a,b,c}.json` |
| **H（本輪）小面積更新** 300×40、60 fps、約 0.7 MB/s | 損傷位元組小時 SHM 有無差 | 3＋3，交錯（1,0,0,1,1,0） | SHM 開 0.126／0.112／0.111；關 0.124／0.111／0.119 → **無可分辨差異**（Viz thread 0.030–0.035 vs 0.037） | `out/small_*_shm{0,1}.json`、`exp/page4.html`、`exp/ex7.sh` |
| B（無操作 rAF loop） | 儀器擾動 | 2 批（6＋8 階段） | none 臂 0.000–0.018；noop 臂 0.030–0.061（含節流）；NOISY 風險：階段短、Xvfb 無視窗管理員 | `out/raf_a.json`、`out/raf_b.json` |
| C（`-fakescreenfps` 30/120） | RandR 刷新率是否決定 Chromium frame clock | 3 | 皆 60 fps，**雲端無法重現**（`null`） | `out/fps*.json` |
| F（綁核） | 見 §3.1 | 6＋6 | 見 §3.1 | `out/pin_*.json`、`out/pinB_*.json` |
| G（功能） | MIT-SHM 1.2 fd 路徑 | 1 | `create_segment`／`attach_fd` OK | `exp/shmfd.c`（無計時，未持鎖） |

紅色對照：實驗 A 的「SHM 關」本身；實驗 H 預期在小面積下**不**變貴，結果確實不變（符合「收益與損傷成正比」模型，若小面積也差 2× 則模型被推翻——沒有）。限制：Xeon 2.1 GHz VM、Chrome 158、無 PRoot。

### 2.7 正向／負向（應紅）／差異測試
- 正向：T1′ 在已知 SHM 通的情況（X3 以外的對照，例如 Termux 原生 client＋libandroid-shmem）觀察到 MIT-SHM/3 與位元組為主 → 證明探針能看見「通」。
- 負向（應紅）：對同一 Chromium 帶 `--disable-features=` 以外無法關 SHM；改以不帶 `--sysvipc` 的對照 tracer 啟動（僅在實驗前綴）→ 探針應顯示 shmget 失敗且 PutImage 為主；若兩個對照看起來一樣，探針無效（INVALID）。
- 差異：同一頁（整窗動畫 vs 小面積）→ PutImage 位元組率應差 ≥100×；T3 的 120 Hz vs 60 Hz 對照。

### 2.8 相容性與失敗條件
- 探針只讀；唯一接觸面是 `:3` request 直方圖 shim（GL-PRESENT 已使用過）與 `/proc`。
- 失敗（INVALID，不是 FAIL）：X3 shim 讀不到、時鐘源不同（`CLOCK_MONOTONIC` vs `CLOCK_BOOTTIME`）無法對齊、觸控有人為輸入（沿用 GL-BENCH 的「有觸控即 INVALID」）。
- 風險：若某 PRoot 內小程式 `shmget` 觸發 SIGSYS 殺程序——以 fork 子程序隔離。

### 2.9 可重現實驗方法
見 §3（任務包）與 `exp/` 的指令；雲端複現：`cd $F8X/work/R04/exp; flock $F8X/lab/.bench.lock ./run.sh <tag> <display> <shm 1|0> 0`（SHM 關＝Xvfb `-extension MIT-SHM`）。

### 2.10 回退與淘汰條件
- 回退：全部唯讀，無需回退；若殘留程序，以確切 pid 結束（不使用 broad `pkill`）。
- **永久關閉 CA-7 的條件**：(a) T1′ 顯示 MIT-SHM/3 占主導（H7-A 成立）→ 傳輸修復路線關閉；(b) T2 顯示日常 B < 77 MB/s → 即使 SHM 壞也不值得；(c) T3 顯示 input-to-photon p50 在模型上限內 → 延遲路線關閉。三條全成立則 CA-7 完整結案，GPU／顯示維持 PAUSED。
- **只有在**出現新的使用情境（例如「指定應用長時間全窗高幀率」）且 T2 的 B ≥ 77 MB/s 時，才依「顯示重開條件」提案，並需另行授權；Stable `:1` 與凍結 cell 不作驗證目標。

---

## 3. 實機任務包

授權等級：T1′、T2、T3 皆為 **唯讀＋`:3` 實驗版 request 直方圖**（一般實驗授權，需遵守 `f8-adb-port` 探測與 `adb -P 5038 kill-server` 收尾）；任何修改 PRoot 旗標、X3／lorie、Mesa 的工作**需另行書面授權**，本包不含。Stable `com.termux.x11`／`:1` 絕對不碰。

### T1′｜PRoot client 的 MIT-SHM 實際路徑判定（先做，約 10 分鐘）
- 目的：回答 Q1／判定 H7-A。
- 指令（草案）：(1) 讀現役 tracer：`tr '\0' ' ' < /proc/<tracer pid>/cmdline`（是否含 `--sysvipc`）與 `tr '\0' '\n' < /proc/<tracer pid>/environ | grep -E '^PROOT_'`（是否有 `PROOT_DONT_SHARE_LIBANDROID_SHMEM`）；(2) PRoot 內小 C 程式 `shmget(IPC_PRIVATE,4096,IPC_CREAT|0600)`→`shmat`→`shmctl(IPC_RMID)`→`shmdt`，**在 fork 子程序內執行**，記 errno 與 `waitpid` 狀態（SIGSYS 判讀）；(3) `:3` 上以既有 Chromium 空白頁＋整窗動畫頁（固定 1000×800）20 s，記 X3 request 直方圖中 MIT-SHM/3、core 72 的**次數與位元組**；(4) 對 Chromium 程序記 `/proc/<renderer|gpu pid>/maps` 是否含 `SYSV`／ashmem 映射。
- 控制變因：同頁、同視窗大小、`libnopci.so`、`--disable-gpu`、面板模式固定（先 120 Hz，再 60 Hz 各一次）、無觸控、`thermal=0`、亮屏無鎖屏。
- **凍結判準**：H7-A 成立＝MIT-SHM/3 位元組 ≥ 90%；反駁＝PutImage 位元組 ≥ 10%；兩者之間＝`MIXED`（記錄比例，不判定）；觸控>0、shim 讀不到、時鐘不一致＝INVALID。
- 預期：我估 60% SHM 通（設計上通）、25% 部分失敗（IPC_RMID 先於 attach 互動）、15% 不通。
- 失敗條件：INVALID 見上。
- 回退：唯讀；測完 `adb -P 5038 kill-server`。

### T2｜日常 PutImage 流量（T1′ 之後，僅當 T1′ 反駁 H7-A）
- 目的：H7-B。
- 指令：沿用 ELECTRON-BENCH-01 的 fixture（**新開 evidence 目錄**，不碰凍結 cell；需新授權），以事件驅動儀器（`PerformanceObserver`／long-animation-frame，**不掛永遠運行的 rAF loop**）；同時記 X3 PutImage 位元組率與 session／X3／Activity 的 `/proc` ticks；另加兩個對照負載：1080p30 影片頁、全窗 WebGL canvas。
- **凍結判準**：B ≥ 77 MB/s（以裝置單位成本校準後的 0.1 核等價）且 session CPU 占比 ≥ 預估 5% → 才進原型討論；否則淘汰。校準：同一程序量一次「PutImage vs SHM」單位成本（用 Termux 原生 client＋libandroid-shmem 作對照）。
- 回退：新目錄、可丟棄。

### T3｜input-to-photon 無相機分解（獨立於 T1′/T2）
- 目的：H7-C，並解除 R34 的循環論證（沒量→沒瓶頸證據→不量）。
- 指令草案：t0 `adb shell getevent -lt`（觸控）；t1 `:3` XI2 raw 事件時戳（`xinput test-xi2 --root`）；t2 X3 request shim 記錄 client 回應的第一個 PutImage／ShmPutImage／Present 時戳；t3 `dumpsys SurfaceFlinger --latency <layer>` 的實際 present 時戳；一次性以 240 fps 外接相機校準 t3→光子偏差。觸控用錄製重放（`input tap`／sendevent）避免人手。
- 控制變因：面板模式（60／120 Hz 各跑）、固定亮度、無鎖屏、同一 fixture、同一 shard 配置；若 CA-4 啟用，另跑「綁核前後」對照。
- **凍結判準**：各段時戳和與相機差 ≤ 8.3 ms 才算量法有效（否則 INVALID）；H7-C 以 §2.3 的 p50 上限判定；CA-4 回歸門檻＝p95 退化 ≤ 5%。
- 失敗條件：時鐘無法對齊、`dumpsys` 該 layer 無資料。
- 回退：只讀。

### T4（H4 附帶，只讀）：同一秒取 `dumpsys display | grep -E "renderFrameRate|mActiveRenderFrameRate|vsync"`、`DISPLAY=:3 xrandr --verbose`、頁面 rAF p50。解決 `display-refresh.txt`（60 Hz 模式）與 rAF p50 8.3 ms 的矛盾。

---

## 3.1 協作 CA-4：GUI 不綁核的界線（雲端證據）

- X server 與 renderer 在 Android app 程序內（PRoot 外），**沒有 ptrace stop**，同核策略對其零作用；能被影響的只有 PRoot 內的 client。
- 雲端實驗 F【`CLOUD-x86_64-VM`，持鎖，n=2/臂，交錯】：Chromium＋Xvfb，每幀固定 busy-wait＋整窗滾動；`free`／`taskset -c 2`（1 核）／`taskset -c 2,3`（2 核）。
  - 輕載（busy=8 ms，總載 0.60–0.78 核）：三臂幀時間完全相同（p50 16.7、p95 16.7–16.8、fps 59.7–60.0）。
  - 重載（busy=13 ms，free 總載 1.03–1.06 核）：free fps 59.8–59.9、p99 16.8；pin1 fps **59.1／59.4**、p99 **33.3／16.8**（總載被壓到 0.94＝飽和）；pin2 fps 59.4–59.9、p99 16.8。
  - 解讀：載荷 <0.8 核時綁單核無影響；≈1 核時單核開始掉幀、尾端翻倍；綁 2 核等同未綁。Cursor 實測 scroll 0.96、type 1.33 核【推導，rep01/02 JSON】，單核綁定必然飽和（1.33 核的情境**雲端未測**，標外推）。
  - 原始檔：`out/pin_*.json`（`ex5.sh`）、`out/pinB_*.json`（`ex6.sh`）。
- **我建議的界線（CA-4 規格內加三條）**：(1) 綁核只用於 CLI shard（單執行緒為主、載荷 <0.7 核）；(2) autoshard 出的 Electron／終端機 shard 一律不綁，或限於 ≥2 核集合；(3) 被綁核不得與 lorie Activity 當前所在核重疊（`/proc/<activity pid>/task/*/stat` 的 processor 欄），回歸判準＝T3 的 input-to-photon p95 退化 ≤5%。
- 搶核風險（Activity／renderer 與被綁 tracee 同核）為【假說】，需手機（T3 的綁核對照）。

## 3.2 協作 CA-6：AVF 只適合 headless（顯示後果）

- VM guest 與 lorie 無法共享 SysV／fd shm、dma-buf、AHardwareBuffer（`buffer.c:365` 以 unix socket 傳 AHB handle，跨 VM 無效）→ guest 的 GUI client 只能走核心 PutImage（經 vsock／TCP），無 DRI3；Turnip 亦不可用。
- 成本（雲端相對）：整窗 60 fps +0.38 核（2.25×）；Cursor 類小面積 ≈0（實驗 H）→ **文字類 GUI 在 VM 內「顯示稅」其實可接受**，真正的限制是 R06 已列的記憶體預留（閒置 MemAvailable 2.7–3.2 GiB）與 vCPU 調度對互動 p99 的影響（【假說】，T3 可量）。
- 修正我第二輪的說法：第二輪我寫「AVF 不適合承載桌面 GUI」，本輪實驗 H 顯示**顯示稅對文字類 GUI 不是決定因素**；決定因素是記憶體與可行性（R06 的 P1 探針）。因此我的最終立場：**CA-6 開閘條件由 R06 的 P1／`sigsys-probe` 決定；顯示不構成否決，但全窗高幀率 GUI 在 VM 內不可行**。

---

## 4. 對其他候選的評分（詳見 `matrix.json`）與最不同意的一點

總排序（價值／風險／成本綜合）：**CA-3 ＞ CA-1 ＞ CA-2 ＞ CA-5（階段 0–1）＞ CA-6（僅探針）＞ CA-4 ＞ CA-8 ＞ CA-7**。

- CA-3：證據最乾淨、風險最低、F14／F15 保留；扣分在 pnpm 未驗與既有 repo 遷移不可逆。
- CA-1：P1 之後固定派送成本是主導項（200 ms），輪詢與檔案中轉可事件驅動化；但裝置端 200 ms 的分解仍是 `null`，先量。
- CA-2：天花板最高（約 22×，雲端上界），但 refresher 寫 `.git/index` 與 P1 唯讀承諾衝突、常駐 daemon 電量未量。
- CA-5：階段 0（補 `__xstat` 約十行）＋稽核工具便宜；對現役 P1 無影響，所以不急。
- CA-4：機制成立但邊際小、依賴 H-O8；**我最不同意的一點**：在 DP-IPI 未判之前，不得以雲端同核倍率（1.58–1.70×）外推手機，也不得把「P1 後仍省 2.5–19%」當作預期收益——其下界 2.5% 在 A/A 雜訊（5.1%）以內。
- CA-8、CA-7：治理規則與量測工具，非效能；CA-7 是我自己主筆但自評最低。
- 最不同意（跨候選）：R03 同核策略原始表述（全面綁核）與 Opus O1 的「GUI 受益」暗示；以及任何以「GPU 顯示加速」為前提的架構提案——證據不支持。

## 5. 三輪中我被推翻或自己撤回的主張（淘汰紀錄）

1. 撤回（第二輪）：「PRoot glibc client 沒有 SysV shm，所以走 PutImage」——被原始碼推翻設計層面（`sysvipc.c:164-169`、`build8.sh:11`、`InitOutput.c:293,335`）；僅保留「Mesa 實測失敗原因未知」。
2. 修正（第一輪→第二輪）：「p95 固定 25.0 ms＝rAF 被卡在 40 Hz」應為「3 個 120 Hz vsync 的量化」，且指標無法分辨 V0/V2。
3. 修正（本輪）：第二輪「AVF 不適合承載桌面 GUI」→ 顯示稅非決定因素（§3.2）。
4. 推翻（雲端）：H4「frame clock 由 RandR 決定」在 Xvfb 無法重現（實驗 C，`null`）。
5. 弱化：「rAF 記錄器造成 V0 打字 96 fps」維持【推導】，雲端儀器成本實驗 NOISY，不作證據。
6. 撤回：EGL kopper 立案——沒有新功能需求，維持條件式 TODO（H5）。
7. 降級：H6（Choreographer 無條件重掛）僅 ≤0.018 核，不立案。

## 6. 誠實界限

- 沒有任何手機數字。§2.3 的 H7-C 上限是我的估計模型，非量測；H7-A 的機率分布是主觀判斷。
- termux-x11 讀的是上游 HEAD（`72b1c6b`），不是實驗 fork `f592241`；`SHM_FD_PASSING`、libandroid-shmem 預設行為在 fork 上未對照（`null`）。
- Mesa WSI 在裝置上 SHM 失敗的**根因仍未知**；我給的三個候選（旗標／X3 attach／ashmem）都未驗證。
- 綁核實驗只回答單核容量，樣本 n=2，p99 倍增只出現 1 次；沒有 PRoot、沒有 WALT；1.33 核載荷未測。
- 實驗 H（小面積）只涵蓋一個尺寸；PutImage 與 SHM 的 per-frame 固定成本 `null`。
- 先前技術查證：**未做網路搜尋**，所有「原創組合」皆標未查證；不主張首創。
- Chrome 158 for Testing（雲端）≠ 裝置 Chromium／Electron（144–153）；Xeon 2.1 GHz VM ≠ Oryon。
