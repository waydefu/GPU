# R04｜GPU 與即時圖形系統研究員 — 第一輪報告（2026-12-01）

> 標記規則：【既有證據】＝倉庫內已發布紀錄；【推導】＝由既有紀錄計算；【雲端實測】＝`CLOUD-x86_64-VM`、持 `flock` 量測鎖；【原始碼】＝讀公開 source（termux-x11 HEAD `72b1c6b`、Mesa main）；【假說】＝未驗證。雲端結果不得當手機數字。
> 注意：我讀的 termux-x11 是**上游 HEAD**，不是實驗 fork（`f592241` 等）；凡涉及 lorie 行為的結論都標「上游 HEAD，fork 未對照」。

---

## 1. 研究範圍與技術模型

**核心問題**：能否重新設計部分圖形工作流程，使桌面與 GPU 工作負載取得架構級提升？

**我的答案（第一輪）**：「2D／present 的 GPU 化」這個問題設錯了層。既有證據顯示顯示路徑（X3＋Activity）只佔應用 CPU 的 5–8%，而真正的像素成本在**客戶端的呈現器（Chromium Viz compositor thread 的合成＋PutImage）**與**應用本身**。架構級機會若存在，最像是「傳輸格式（SysV shm 缺席 → 核心 PutImage）」與「量測儀器／frame clock 失真」，不是 GPU 2D。

### 1.1 從凍結證據重算的成本分解【推導，讀自 `electron-bench-01-rep01/02` 的 `r0*.json`，不改任何檔】

每個 phase 的核數 = ticks/100/秒數；`disp%` = (X3＋Activity)／Cursor session。

| 輪（rep-run-arm） | 階段 | session 核 | X3 核 | Activity 核 | disp% | rAF fps / p50 / p95 |
|---|---|---|---|---|---|---|
| r01-1 V0 | idle | 0.327 | 0.011 | 0.007 | 5.5 | — |
| r01-1 V0 | scroll | 0.958 | 0.028 | 0.026 | 5.6 | 101／8.3／25 |
| r01-1 V0 | type | 1.326 | 0.035 | 0.065 | 7.6 | 96／8.4／25 |
| r01-2 V2(GPU) | scroll | 0.900 | 0.022 | 0.037 | 6.5 | 104／8.3／25 |
| r01-2 V2 | type | 1.326 | 0.031 | 0.068 | 7.4 | **57／16.7／33.3** |
| r02-1/r02-3 V2 | type | 1.333／1.221 | 0.031／0.029 | 0.067／0.064 | 7.4／7.6 | 56／58／16.7／33.3 |

12 個 phase 的 disp% 範圍 5.3–7.6%。結論：

1. **Amdahl 上限**：就算顯示路徑（X3＋Activity）成本降為 0，整個 Cursor session 最多省 5.3–7.6%。實測 GPU 合成只省 3.5%（0.963）與此一致；「GPU 2D 沒用」不是 GPU 太爛，是**目標占比本來就≤8%**。
2. **每幀成本**：scroll 0.958 核／101 fps ≈ 9.5 ms CPU/幀，已超過 120 Hz 的幀預算（8.33 ms）→ 應用在 CPU-bound 邊緣，瓶頸在 Cursor 自己（JS／layout／raster／合成），不在 X3。
3. **V0 打字 96 fps 不合理**：打字只有 600 字／30 s ＝ 20 字/s，正常編輯器只在字元變動＋caret 閃爍時才出幀。96 fps 幾乎等於滿速 → 強烈暗示**rAF 記錄器自己強迫 Chromium 每個 vsync 都跑 BeginMainFrame**（見 §2 盲點 4）。
4. **V2 打字幀率腰斬卻 CPU 不變**：V0 96 fps／1.326–1.349 核 vs V2 57 fps／1.221–1.333 核。幀少 41% 而 CPU 持平 → 「每幀成本」不是主導項，或 V2 每幀更貴（無法分離）。`FRAMES_NOT_WORSE` 只判 scroll 階段，這個 type 階段 p50 翻倍（8.4→16.7）與 p95 +33% **沒被任何判準看到**。
5. **idle 0.33 核**（兩組相同、與 GPU 無關）是整個日常使用最大的穩態 CPU，顯示路徑只佔其中 0.018 核。

### 1.2 傳輸成本模型【雲端實測】

單一像素從 Chromium（軟體合成，`--disable-gpu`）到 X server，兩種傳輸：MIT-SHM（SysV shmget）或核心 `PutImage`（資料走 socket）。

- Chrome 158 for Testing 用 **SysV `shmget(IPC_PRIVATE, 6174000, …)`**（`strace -e shmget` 實證，`exp/out/chrome_shm_strace.txt`）；Mesa WSI 的 `x11_xcb_display_supports_xshm()` 也先 `shmget`/`shmat`，失敗即 `has_mit_shm=false`（Mesa main `src/x11/x11_display.c:59-128`【原始碼】）。
- **兩者都不用 MIT-SHM 1.2 的 fd 傳遞（`xcb_shm_create_segment`）**。
- 裝置上 PRoot 內的 glibc client 呼叫 kernel 的 `shmget`；Android app seccomp 與 PRoot 是否放行**倉庫內無證據**（事實表也列為無證據）。已知旁證：`GL-PRESENT-01-RESULT.md` 記錄 `vk-l-sw` 走 CORE_PUT，「X3 雖有 MIT-SHM，WSI `x11_xcb_display_supports_xshm` 沒有成立（原因還沒查）」——**這個「還沒查」很可能就是 shmget 被擋**。【假說】

A/B：Xvfb 1200×1000×24，Chrome 滾動 60 fps（整窗重畫，約 288 MB/s 像素），15 s 窗，ABBA 式交錯 n=3＋3，全部持鎖。

| 組 | Xvfb 核 | Chrome GPU(Viz) 程序核 | renderer 核 | 總核（不含 aux） |
|---|---|---|---|---|
| SHM 開（A）×3 | 0.049／0.049／0.049 | 0.158／0.161／0.153 | 0.089／0.088／0.085 | 0.303／0.306／0.293（均 0.301） |
| SHM 關＝強迫核心 PutImage（B）×3 | 0.099／0.099／0.101 | 0.486／0.478／0.490 | 0.084／0.082／0.089 | 0.677／0.668／0.687（均 0.677） |

- 同樣 60 fps，**B／A = 2.25×**；多出來的 0.376 核中，0.33 核在 Chromium 自己的 Viz compositor thread（客戶端），0.05 核在 X server。
- 單位成本：0.376 核／288 MB/s ≈ **1.3 ns/byte ≈ 5.2 ns/pixel（BGRA）**；對照 GL-PRESENT-03 的 X3 Present 複製約 0.6 ns/px（X3 端、DRI3/dma-buf）。即：PutImage 路徑每像素約貴 8–9×，而且成本落在**客戶端程序**，在 Electron bench 中被算進「Cursor session」，**X3 的核數看不到它**。
- 紅色對照：SHM 關閉時 Chrome 確實改走 PutImage（GPU thread CPU 3×、Xvfb 2×，方向與機制一致）；若 SHM 開關對 CPU 無影響，則此假說應被推翻——它有影響。
- 原始檔：`exp/out/shm{0,1}_{a,b,c}.json`（`cores_by_proc_type`、`cores_by_thread`、`client_report`）。

**這個模型的限制**：Xeon 2.1 GHz VM，memcpy／socket 單位成本與 Oryon 不同，絕對數字不可搬到手機；Chrome 版本（158）≠ 裝置 Chromium/Electron（144–153）；Cursor 的實際 damage 比整窗小很多（X3 只 0.028 核＋scroll 約 10 次整頁翻動/秒，我估實際 PutImage 流量約 30 MB/s 量級【推導，未驗】→ 該負載下這個機制約 0.04 核，不是主因）。**它主要在大面積持續更新（影片、WebGL canvas、動畫）時才變成主導項**。

---

## 2. 盲點清單

| # | 盲點 | 證據 | 為何既有工作沒看到 |
|---|---|---|---|
| 1 | **顯示路徑占應用 CPU 僅 5–8%，GPU 2D／present 優化的 Amdahl 上限就在這裡** | §1.1 表；12 個 phase 重算 | 既有判準只看「V2/V0 倍數 ≤0.80」，沒先問「目標占總成本多少」；盤點文件只比較 X3 內部的 0.05–0.11 核，沒對比 session 總量 |
| 2 | **客戶端呈現器（Chromium Viz thread＋PutImage／SHM）的成本被算進「Cursor session」，不在 X3 也不在 GPU 開關的比較範圍內** | §1.2 雲端：同負載 SHM 開關差 0.376 核，其中 0.33 核在 Viz thread | 所有 GL-PRESENT 判準都以 X3 核數為量尺；Electron-bench 把整個 session 當黑盒 |
| 3 | **PRoot glibc client 可能根本沒有 SysV shm → 所有軟體合成呈現都走核心 PutImage**（未驗證） | Chrome／Mesa 都只用 SysV `shmget`；`GL-PRESENT-01` 「`x11_xcb_display_supports_xshm` 沒有成立（原因還沒查）」；Termux:X11 server 另有 libandroid-shmem 模擬（`-force-sysvshm`，`InitOutput.c:293,335`）但那是 server／Bionic 端 | 沒人問過「client 為什麼不用 SHM」；PGA/EXA 系列只關心 server 側 |
| 4 | **rAF 記錄器是侵入式儀器**：永遠在跑的 rAF loop 強迫每個 vsync 出 BeginMainFrame；打字 20 字/s 卻 96 fps | §1.1 第 3、4 點；雲端：無操作 rAF loop 比無 loop 多 0.03–0.06 核（見 §4 實驗 B） | 凍結文件已承認「p95 固定 25.0 ms，指標不敏感」，但把它當成雜訊而非儀器效應；A/A 雜訊 5.1% 與儀器效應同量級 |
| 5 | **p95=25.0 ms 其實是 3 個 120 Hz vsync（3×8.33），不是「卡在 40 Hz」**；幀時間被 vsync 量化，p95 無法分辨 V0/V2；p50 8.3 表示 Chromium 在 120 Hz 出幀，**但同批 `display-refresh.txt` 顯示面板在 60 Hz 模式（`modeId 3`、`mActiveRenderFrameRate=60.000004`）** | rep01/02 `display-refresh.txt`；rAF p50 8.3（scroll）、V2 type p50 16.7 | 凍結文件寫的是「rAF 被固定節奏卡住」；沒有人把 rAF 頻率對照面板實際刷新率。若面板 60 Hz 而 Chromium 以 120 Hz 出幀，約 40% 的幀沒有人看得到 |
| 6 | **input-to-photon 完全沒量**；「點擊 RTT p95 68–95 ms」是 Playwright→DOM 的 CDP 往返，**不含**合成、X、呈現、面板（Stage 5 `click_p50/p95`：33.96／85.67 ms） | 事實表 E 節、`STAGE5-PHASE3-…:26,37`；`F8-WORKSTATION-ARCHITECTURE-REVIEW:105` R34 HOLD（因無 photon 量測） | 沒有可用的量法；R34 把它擱置等「可重現的 input-to-photon 瓶頸」，形成循環（沒量→沒瓶頸證據→不量） |
| 7 | **日常 idle 0.33 核是應用層，不是 Chromium 基線也不是顯示** | 雲端：空白 Chrome idle 0.002–0.02 核（`raf_b.json` none 臂 0.000–0.016）；strace 計數 idle 約 200 syscall/s（`st_shm1.strace.idle.txt`，1615 次／8 s）→ 即使全部被 PRoot 攔截以 62.8 µs 計也只有 0.013 核 | 前人懷疑「extension host 或 PRoot 追蹤器」但未查；我的雲端基線說明至少不是 Chromium 本體與其 syscall 量 |
| 8 | **GPU 路徑對 Electron 的阻礙是 EGL kopper 不上屏＋`/dev/dri` EACCES，而不是 2D 加速**；ELECTRON_GPU 結果（V1/V2）是 ANGLE→Vulkan 直接走 Turnip，繞過了 X 的 Present，所以「GPU 開」的比較其實沒測到 Chromium 的 X 呈現路徑 | `ELECTRON-GPU-PROBE-RESULT.md`：V2 `gpu_compositing=enabled`；`GL-PRESENT-03`：EGL `PATH_NOT_PRESENTED` | 兩條支線（Electron 與 GL-PRESENT）分開做，沒有人問 Electron V2 的畫面是怎麼到 X3 的（猜測：ANGLE-Vulkan WSI→DRI3 present 或 readback→PutImage，**未查**） |

---

## 3. 候選假說

### H1｜SysV-shm 缺席造成的核心 PutImage 稅（傳輸格式修復）

1. **盲點／問題**：PRoot glibc client（Chromium、Electron、Mesa WSI）可能無法使用 MIT-SHM，每個軟體呈現的 frame 都走 socket 內核複製（客戶端＋server 各一次）。
2. **根因**：Chromium／Mesa 只實作 SysV 版 MIT-SHM；Android app seccomp 把 SysV IPC 擋掉（待證）；PRoot 內 glibc 沒有 Bionic 的 libandroid-shmem 模擬。Termux 原生 client 有（Termux 生態標準做法），PRoot client 沒有。
3. **可反駁假說**：（a）裝置上 PRoot 內 `shmget(IPC_PRIVATE,4096,IPC_CREAT|0600)` 成功，且 Chromium 實際用 ShmPutImage（X3 request 直方圖有 MIT-SHM/3，PutImage（core 72）占比低）→ **推翻**；（b）X3 在日常負載的 PutImage 流量 <10 MB/s → 假說成立但不值得做（理論收益 <0.015 核）；（c）修好後 Cursor type/scroll 的 session CPU 變化 <5%（A/A 雜訊 5.1%）。
4. **分類**：「把 libandroid-shmem 建成 glibc 版以 LD_PRELOAD 給 PRoot client」＝**既有技術搬移**（libandroid-shmem 為 Termux 既有，pelya/android-shmem 衍生）；若改寫成「攔截 SysV shm → memfd＋改寫 xcb ShmAttach 為 ShmAttachFd（MIT-SHM 1.2）」＝**原創組合／未驗證假說**。**先前技術查證：未查證**（我沒有查到有人把它用在 PRoot glibc client；不得宣稱首創）。
5. **理論上限與成本模型**：節省 ≈ 損傷位元組流量 B(MB/s) × ~1.3 ns/B（雲端單位成本，僅供相對）。B=30 MB/s → 0.04 核；B=288 MB/s（60 fps 整窗，影片/大動畫）→ 0.37 核。**Amdahl**：只對 B 大的負載有意義；Cursor 文字編輯負載上限估 ≤0.04 核（≈3–4% session），**單獨不構成架構級提升**。
6. **最小原型**：（i）裝置探針：PRoot 內小 C 程式 `shmget`＋`shmat`，記錄 errno／是否 SIGSYS；（ii）若失敗，glibc aarch64 建 libandroid-shmem，`LD_PRELOAD` 後跑 Chromium；（iii）server 端 `-force-sysvshm`（僅 `:3` 實驗版）。雲端可先驗「client 端攔截＋改寫」可行性（Xvfb 支援 MIT-SHM 1.2？未測）。
7. **正向／負向（應紅）／差異**：正向：同一 Chromium 頁面全窗滾動 60 fps，session CPU 降。負向（應紅）：不 preload（對照）CPU 不變；把 shim 的 memfd 改成錯誤 id，畫面應出錯／X 回 BadAccess。差異：Mesa `vk-l-sw` CORE_PUT→SHM 路徑，client CPU 由 2.14 ms/幀 降（`GL-PRESENT-01-RESULT.md`）。
8. **相容性與失敗條件**：fd 傳遞需要 server MIT-SHM 1.2 的 `ShmAttachFd`；X3 是否編入未知；SIGSYS 若發生在 `shmget` 會殺程序（需先用 `SECCOMP_RET`…不可試，只能在隔離前綴一次性探針）；Electron sandbox 內 shmget 可能被 Chromium 自己的 seccomp 擋。
9. **可重現方法**：見 §5 任務包 T1。
10. **回退／淘汰**：探針顯示 shmget 可用，或日常 PutImage 流量 <10 MB/s，即淘汰；shim 造成任何畫面錯誤即移除（只放在實驗前綴）。

### H2｜以「事件驅動」儀器重新量 Electron GPU／frame 結論（量測有效性，非加速）

1. **問題**：ELECTRON-BENCH-01 的 `CPU_BETTER` 判準與 FRAMES 判準都建立在永遠運行的 rAF 記錄器上；該儀器強迫滿速出幀、其成本與 V0/V2 差距同量級，且 V0/V2 的幀率被「記錄器＋vsync 來源」決定。
2. **根因**：選了 rAF 當幀時間探針（簡單、普遍）；沒有對照「無儀器」CPU。
3. **可反駁**：用 `PerformanceObserver`（`event` timing／`long-animation-frame`）＋`/proc` 取樣（零 rAF loop）重量，若 V2/V0 CPU 比仍 0.96±0.05 且 type 階段幀行為相同 → 舊結論**不變**，本假說被推翻。
4. **分類**：既有技術組合（Long Animation Frames API、event timing），**未驗證假說**。
5. **成本模型**：儀器成本（雲端 x86）= 0.03–0.06 核 at 15–60 fps；裝置 120 Hz 預期更大。若儀器占 session 3–6%，等同整個 GPU 效應（3.5%），結論可能被誤導或遮蔽（方向未知）。
6. **最小原型**：新開 `evidence/session/<open dir>/`，沿用既有 fixture，只換記錄器，A/A＋ABBA。**這不是重跑凍結 cell**（新判準、新目錄），但要使用者另外授權。
7. **差異測試**：同機三臂：無儀器／rAF 記錄／事件觀察者；紅色對照：故意加一個 2 ms/幀 的假 rAF 工作，確認儀器能偵測。
8–10. 失敗條件：觀察者本身改變渲染行為；淘汰：三臂差異 <A/A 雜訊。
- 邊界：這**不**重開 Gate A／GL 閘門，只質疑 Electron GPU 判決的適用範圍；若結論翻轉才可依「顯示重開條件」的「成本模型改變」欄提案。

### H3｜input-to-photon 無相機分解（量測工具，開啟 R34 HOLD 的前置）

1. **問題**：使用者最能感知的延遲無數字；R34（unbuffered dispatch）以此為前提 HOLD。
2. **根因**：沒有廉價可信的量法。
3. **可反駁**：若各段時間戳的和與外接高速相機（單次校準）差 >1 個 vsync（8.3 ms），此分解法無效。
4. **分類**：既有工具原創組合（`getevent -t`／`dumpsys SurfaceFlinger --latency`／X3 request shim／XI2 raw 事件時戳），**未驗證假說**；先前技術未查證。
5. **成本模型（估計，非量測）**：L = 觸控採樣＋Android input dispatch（約 4–10）＋X event 與 client 喚醒（<1）＋client 處理（Cursor scroll 約 9.5 ms CPU/幀，§1.1）＋等下一個 lorie Choreographer tick（平均 0.5×8.3＝4.2，120 Hz；60 Hz 模式 8.3）＋renderer 上傳＋`eglSwapBuffers`（1–2）＋SurfaceFlinger latch 1–2 vsync（8–17）＋面板掃描。120 Hz 約 35–55 ms，60 Hz 模式約 55–90 ms。**各項為文獻／原始碼推算**，上游 HEAD `lorieRedraw` 只在 Choreographer callback 內才把 damage 交給 renderer（`InitOutput.c:568-600`），所以 server→renderer 一段被量化到 vsync。
6. **最小原型**：任務包 T3。
7–10. 負向對照：關閉面板觸控（無輸入）時不應有 present 事件；回退：只讀量測，不改任何程式。

### H4｜Chromium frame clock 對齊面板實際刷新率（量到才談）

1. **問題**：rAF p50 8.3 ms（120 Hz 節奏）對 `display-refresh.txt` 的 60 Hz 模式；若成立，軟體 Chromium 以 2× 速率出幀，一半沒人看見。
2. **根因**：上游 `lorieCvt` 以 Activity 回報的 `framerate`（預設 30，`InitOutput.c:97,841`）產生 RandR mode；Chromium 取 RandR／display frequency 當 BeginFrame 間隔；Activity 回報值與 Android 當下實際 render rate（可變）可能不同步。
3. **可反駁**：`xrandr --verbose` 於 `:3` 顯示的 mode 刷新率＝面板實際 render rate，且 rAF p50 與其一致（8.3 ms ↔ 120 Hz 的面板）→ 推翻（那麼 `display-refresh.txt` 只是快照時點不同）。
4. **分類**：既有機制，未驗證假說。
5. **成本模型**：若 per-frame 成本占比為 f，capping 到面板速率省 ≈ f×(1−60/120)；§1.1 第 4 點顯示 f 可能很小（V2 幀少 41% 而 CPU 不變）→ 預期收益小，**主要價值是修正量測**而非省 CPU。
6. **最小原型**：裝置只讀探針（`xrandr`、`dumpsys display`、rAF 取樣）同一時刻；雲端：我試過 `Xvfb -fakescreenfps 30/120`，Chrome 仍 60 fps（見 §4 實驗 C，**雲端無法重現 RandR 驅動的 frame clock**，`null`）。
7–10. 失敗：RandR 與面板一致即淘汰。

### H5（條件式，功能缺口）｜EGL kopper 不上屏的定位

- 已知：EGL 在 `:3` 不送 Present（X 端 0 行見證），GPU 在畫（706–776 fps）。Mesa 原始碼側線索【原始碼】：`platform_x11.c` 中 kopper 的 `dri2_x11_kopper_swap_buffers` 註解「swrast path unsupported for now」；kopper 最大 swap interval 被固定為 1（`dri2_x11_setup_swap_interval`）；`dri2_initialize_x11_kopper` 在 Zink 無 multibuffers 時直接 `EGL_FALSE`（需 `LIBGL_KOPPER_DRI2` 覆寫）。VK 路徑能 DRI3 present，所以 WSI 本身可行，EGL 特有的差異在 `dri3_x11_connect`／swapchain 建立時機。**未能判定根因**。
- 重開門檻：依「顯示重開條件」第一列，需要一個「指定應用在外接模式必須呈現 EGL 首幀」的**新功能需求**＋stock F8 的黑屏重現；沒有就維持暫停。我**不**主張立案，只列辨別實驗（任務包 T4，只讀＋記錄，不改 Mesa）。

### H6（微小，僅列）｜Choreographer 無條件自我重掛

- 上游 `lorieChoreographerFrameCallback` 每個 vsync 都重新 `postFrameCallback` 並 `eventfd` 喚醒 X server（`InitOutput.c:789-796`），不論有沒有 damage。實測閒置 X3 0.011＋Activity 0.007 ≈ 0.018 核（§1.1），能量代價（120 次喚醒/秒）**未量**。改成需求驅動最多省 ≤0.018 核；fork 版本是否相同**未對照**。優先級低，不立案。

---

## 4. 雲端實驗紀錄（全部 `CLOUD-x86_64-VM`；原始資料在 `exp/out/`）

共同設定：Xvfb 1200×1000×24；`google-chrome` 158.0.8127.36 Chrome for Testing，`--no-sandbox --disable-gpu`，視窗 1200×1000；工作負載頁 `exp/page.html`（3 萬行文字，每個 rAF `scrollBy(0,40)`）；CPU 用 `/proc/<pid>/task/*/stat` utime+stime 於階段起迄差值，涵蓋 Chrome 全部程序與 Xvfb；指令入口 `exp/run.sh`、`exp/run2.sh`、`exp/srv.py`、`exp/srv2.py`。**計時實驗每次都在 `flock $F8X/lab/.bench.lock` 下單獨執行**（每次持鎖約 90 s，<5 min）。

- **實驗 A：SHM 開／關（傳輸稅）**。指令：`flock $F8X/lab/.bench.lock ./run.sh <tag> <display> <shm 1|0> 0`；SHM 關＝Xvfb 加 `-extension MIT-SHM`。樣本：SHM 開×3（shm1_a/b/c），關×3（shm0_a/b/c），執行順序 1a,0a,0b,1b,1c,0c（交錯）。持鎖：是。結果見 §1.2 表；兩組 fps 皆 60；`shm1_*.json`／`shm0_*.json`。紅色對照＝SHM 關閉本身（預期應變貴，確實 2.25×）；若無差異則假說不成立。限制：n=3、單一視窗尺寸、雲端 CPU。
- **實驗 B：無操作 rAF 迴圈的儀器成本**。`PAGE=page2.html SEQ=none,noop,none,noop,… DUR=9000 ./run2.sh raf_a 91 1 0`（6 階段）與 `raf_b`（none/noop 交替 4 對、每段 8 s）。持鎖：是。結果（總核）：none 臂 0.0011、0.0178、0.0000、0.0024、0.0161、0.0000、0.0049；noop 臂 0.0522、0.0299、0.0386、0.0437、0.0362、0.0611（含一段頁面 15 fps 被節流）。→ **有 rAF loop 比沒有多約 0.03–0.06 核**，即使在 15 fps。**NOISY 風險**：階段短、首段含啟動；Chrome 在無視窗管理員的 Xvfb 會節流 rAF（frames 421→121 的 p50 66.7 ms），所以不能外推到裝置 120 Hz 的幅度，只能說「儀器效應存在且可量」。`raf_a.json`、`raf_b.json`。
- **實驗 C：Xvfb `-fakescreenfps` 是否改變 Chrome frame clock**。`XOPTS="-fakescreenfps 120|30" PAGE=page.html ./run2.sh fps120 95 1 0`（及 fps30、fps120_b），持鎖。結果：三次 scroll 均為 60 fps（p50 16.7），總核 0.301／0.303／0.302 → **Chrome 不隨 `-fakescreenfps` 改變**；因此雲端**無法**重現「RandR 刷新率決定 Chromium frame clock」，H4 的機制在雲端 `null`。
- **實驗 D：strace 計數（NOISY，只看計數不看時間）**。`./run2.sh st_shm1 93 1 1`（`strace -c -f -p` 附掛 browser／renderer／gpu 8 s）：scroll 窗 4725 次 syscall（≈590/s）、idle 窗 1615 次（≈200/s）；主要為 futex／epoll_wait／recvmsg／poll／read／write，**路徑類 syscall（stat／openat／readlink）幾乎為零**（openat 2、stat 3／8 s）。限制：strace 附掛可能未涵蓋全部執行緒，且 strace 本身拖慢；SHM 關的組（st_shm0）syscall 數幾乎一樣（4733），**因此 PutImage 的成本在 memcpy／socket 而非 syscall 次數**，PRoot 攔截不是這條路徑的主因。
- **實驗 E：Chrome 是否使用 fd 版 MIT-SHM**。`strace -f -e trace=shmget,shmat,memfd_create`：`shmget(IPC_PRIVATE,6174000,IPC_CREAT|0606)` 出現 2 次；呈現路徑無 `xcb_shm_create_segment`。（`chrome_shm_strace.txt`）
- 錯誤留痕：我第一版 `run2.sh` 的 `sed` 中途有一次對 `/dev/null` 的無效編輯（無影響）；`run.sh` 結尾以 `pkill -P <chrome pid>` 收尾（限定父 pid，非廣泛 pkill）；`strace` 實驗的計時欄位一律作廢。

---

## 5. 實機任務包草稿（本研究不執行；全部只在 `com.waydefu.x11gpu`／`:3`，Stable `:1` 不碰）

**T1｜PRoot client 的 SysV shm 與 MIT-SHM 實況（最便宜、先做）**
- 目的：回答 H1 的前提。
- 指令：PRoot Ubuntu 內 `cc` 編 `shmget(IPC_PRIVATE,4096,IPC_CREAT|0600)`＋`shmat`＋`shmctl(IPC_RMID)`，印 errno（先以 `prctl`／`fork` 隔離子程序以免 SIGSYS 殺主程序；記錄 si_signo）；同時以現有 X3 request 直方圖 shim 於 `:3` 開 Chromium 空白頁／全窗動畫頁 20 s，記錄 core 72（PutImage）、MIT-SHM/3、byte 流量。
- 控制變因：同一頁、同一視窗大小、`libnopci.so` 與既有 `--disable-gpu`；記溫度、`thermal`。
- 預期：shmget 失敗（ENOSYS／EPERM／SIGSYS），PutImage 流量 >0。
- 失敗條件：shmget 成功且有 MIT-SHM/3 → H1 淘汰。
- 回退：僅讀、無安裝；殘留程序以確切 pid 結束，不用 broad pkill。

**T2｜PutImage 流量量化（需 T1 後）**
- 目的：日常 Cursor／Chromium 負載的 PutImage bytes/s 與 session CPU 占比（決定 H1 值不值得做）。
- 指令：X3 shim 計 PutImage 位元組＋`/proc` 取樣（session、X3、Activity）；負載＝既有 Cursor fixture（scroll／type）＋一個全窗影片／canvas 動畫。
- 預期：Cursor 文字負載 <30 MB/s；動畫 >200 MB/s。
- 門檻（先凍結）：PutImage 預估節省 ≥15% 顯示路徑 CPU 或 ≥0.1 核才值得原型；否則淘汰。

**T3｜input-to-photon 無相機分解（H3）**
- 目的：給出每段延遲的分布（p50/p95），不改任何現役元件。
- 指令草案：（1）`adb shell getevent -lt` 取觸控／按鍵 CLOCK_MONOTONIC 時戳 t0；（2）`:3` 上 XI2 raw 事件時戳（`xinput test-xi2 --root`）t1；（3）client 回應：X3 request shim 記錄第一個 PutImage／Present 時戳 t2；（4）`dumpsys SurfaceFlinger --latency <layer>` 取該 layer 實際 present 時戳 t3；（5）一次性以 240 fps 外接相機校準 t3 到光子的偏差。
- 控制變因：面板模式固定 60 或 120 Hz（分別各跑）、固定亮度、無鎖屏、同一 fixture；`input tap`／錄製觸控重放避免人手。
- 預期：120 Hz 約 35–55 ms；60 Hz 約 55–90 ms（我的估計，非量測）。
- 失敗條件：t0–t3 各段時戳與相機差 >8.3 ms 或時鐘不同源（`CLOCK_MONOTONIC` vs `CLOCK_BOOTTIME`）無法對齊。
- 回退：只讀。

**T4｜面板模式 vs rAF 頻率快照（H4）與 EGL 辨別（H5）**
- H4：同一秒內取 `dumpsys display | grep -E "renderFrameRate|mActiveRenderFrameRate|vsync"`、`DISPLAY=:3 xrandr --verbose`、頁面 rAF p50。預期：若 xrandr 與 rAF 一致、面板不一致 → 假說成立。
- H5：只在有「新功能需求」立案後做；內容＝`MESA_DEBUG`／`ZINK_DEBUG`、`LIBGL_KOPPER_DRI2` 對照、X3 request 直方圖對照 vk 與 egl。目前**不執行**。

**T5｜事件驅動儀器重量（H2）**——需另行授權並開新 evidence 目錄；不碰凍結 cell。

---

## 6. 我想挑戰其他領域研究員的問題

- **R01（OS／Runtime）**：Android app seccomp 對 `shmget/shmat`、`memfd_create`、`pidfd` 的實際回應？PRoot 能不能在 ptrace 層替 glibc client 模擬 SysV shm（把 shmget 轉成 memfd 並與 libandroid-shmem 協定對接）？這比改 client 乾淨嗎？
- **R02（編譯器／程式分析）**：Cursor idle 0.33 核，而空白 Chromium idle ≈0.01 核（雲端）——有沒有辦法用 `perf`／sampling profiler 之外的方式（例如 Node `--cpu-prof` 於 extension host）在 PRoot 內定位？是不是 Cursor extension host 的 timer／file watcher？
- **R03（ARM 微架構）**：Oryon 上 4.8 MB `sendmsg`＋`recv` 的單位成本（ns/B）與 memcpy 的比值？我雲端量到 PutImage 約 1.3 ns/B，手機上若是 0.3 或 3 結論就不同；也請評估 scroll 的 9.5 ms CPU/幀 有多少是 cache miss／跨簇遷移。
- **R05（AI Agent／異質運算）**：你們的 Agent 工作負載有沒有「持續大面積更新」的 GUI（影片、WebGL 預覽）？沒有的話，H1 的實際用戶面很窄。另外，GPU 空出來能不能給 llama.cpp（OpenCL）——顯示路徑吃掉 GPU 預算的代價（+1.19 ms/幀 GPU）是否影響推理共用？
- **R06（替代架構）**：若走 glibc 原生（grun）跑 Electron 以擺脫 PRoot，SysV shm、`/dev/dri`、PCI 列舉這三個顯示相關阻礙是否一併消失？這是否讓 §1.1 的結論（顯示≤8%）更不重要，因為 PRoot tracer 才是主因？請用數字回答，不要只談路線。

---

## 7. 誠實界限

- **我沒量任何手機數字。** §1.1 是對既有凍結 JSON 的重算（不改檔），§1.2 是 x86 雲端 VM 機制量測。
- 「裝置上 SysV shm 不可用」**未驗證**（T1 才能判）。若 Android 對 app 放行 SysV shm，H1 整個消失。
- PutImage 單位成本 1.3 ns/B 來自 Xeon VM、Chrome 158、整窗 60 fps；與手機差異可能 >3×，只能當相對排序。
- 我讀的是 termux-x11 **上游 HEAD**，不是實驗 fork；`lorieChoreographerFrameCallback`、`loriePresentFlip` 等行為在 `f592241` 上可能不同。
- 「V0 打字 96 fps 是 rAF 記錄器造成」是推導（20 字/s 不足以解釋），**不是直接證據**；雲端的 rAF 儀器成本實驗有節流與短窗口問題。
- `display-refresh.txt` 的 60 Hz 與 rAF p50 8.3 ms 的矛盾**沒解開**：可能是快照時點不同、Android 動態調頻、或 Chromium 不依 RandR 出幀；雲端無法重現。
- EGL kopper 不上屏的根因**未找到**，只有原始碼線索；沒有裝置就沒有進展。
- Electron GPU（V2）的畫面如何到達 X3 的路徑沒有證據（我的猜測不足以寫成結論）。
- 先前技術查證：**未做網路搜尋**（無 WebSearch）；所有「原創組合」皆標「未查證」，不得宣稱首創。
- 沒有找到能支持「架構級（≥2×）顯示提升」的證據；在我看到的所有數字下，顯示管線的**架構級**上限被 Amdahl（≤8%）封死，除非出現新的大面積持續更新使用情境。我的第一輪立場是：GPU 顯示維持暫停；值得花的是 T1（成本接近零）與 T3（把「感知延遲」變成數字）。
