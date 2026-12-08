# CPU 與 GPU 的接點與鏈路（2026-12-08，唯讀探索）

使用者 2026-12-08 的指示：主力是 Claude 桌面版，其次 Chromium 看影片；先把 CPU、GPU 的所有接點與鏈路摸清楚，以唯讀為主；既有結論可以推翻，只要有新的量測依據；機器紅線照守。

本檔是非凍結量測：每個數字是當下的一次取樣，沒有預先凍結的門檻，不作為任何 gate 的判定。全程沒有改動 `:1`、現役 tracer 或任何 Android 設定；唯一的系統變更是 DNS（見最後一節）。

## 一、鏈路：Claude 桌面版的一幀怎麼到螢幕

```
renderer 主執行緒（JS、排版、繪製指令）
  → 光柵執行緒（CPU，Skia）
  → renderer 的 Compositor 執行緒
  → GPU 程序的 VizCompositorThread（因 --disable-gpu，這裡是 CPU 軟體合成）
  → MIT-SHM（ashmem 共享記憶體，只送變動的區域）
  → X server :1（Termux:X11，-legacy-drawing：緩衝是 fd，不走 GPU present）
  → Android Surface → SurfaceFlinger → HDMI 1920×1080 60 Hz
```

以上每個程序都在 PRoot 內，由同一條 tracer（`proot-fast8`，pid 9243）管；X server 是 Termux 原生程序，不經 tracer。

## 二、今天量到的數字

| 項目 | 數字 | 怎麼量 |
|---|---|---|
| 介面各段累計 CPU（當天 10:15 啟動起約 8.6 小時） | renderer 主執行緒 1,696 s；Compositor 1,080 s；光柵執行緒合計約 840 s；Viz 1,602 s | `/proc/<pid>/task/*/stat` |
| 由此推得 | 軟體繪圖三段合計 3,522 s，佔 67%；JS 與排版佔 33% | 同上 |
| 使用中 15 秒取樣 | renderer 7–13% 單核、GPU 程序 3–6%、主程序 4% | `/proc/<pid>/stat` 差值 |
| 介面 tracer（9243） | 3.8–7.7% 單核，nice −10，43 個 tracee | 同上 |
| tracer 上各程序的阻塞次數（每秒） | GPU 程序 198（47%）、renderer 101（24%）、4 個 Claude Code 會話合計 86（21%）、Serena 11 | `voluntary_ctxt_switches` 差值；是 ptrace 攔截次數的上限，不是攔截次數本身 |
| GPU 程序送給 X 的資料量 | 10 秒 5.2 KB、約 65 次寫入／秒 | `/proc/<pid>/io`；像素走共享記憶體，不走 socket |
| X server（`:1`）CPU | 2.2% 單核 | `/proc/<pid>/stat` 差值，10 秒 |
| PulseAudio | 6.2% 單核 | 同上；當時有沒有在播放聲音沒有確認 |
| `[event-loop-stall]` | 現行 `main.log`（483 KB）裡 0 筆 | 文字搜尋 |
| Adreno 使用率 | 一次讀數 7.2%；15 分鐘取樣 14–31% | `/sys/class/kgsl/kgsl-3d0/gpubusy`；數值常停在同一個值，疑為沒有新活動時不更新 |
| 可用記憶體 | 15 分鐘取樣 3,527–5,360 MB；總量 15.4 GB，swap 16 GB 已用 5.9 GB | `/proc/meminfo` |

判讀：穩態下 tracer 不是介面的主要成本。以每次攔截約 40 µs（[`01-FACT-SHEET.md`](../../../docs/f8-x-runtime-research-20261201/01-FACT-SHEET.md) 的量測）估算，tracer 佔用換算成每幀不到 1 ms，而一幀的預算是 16.7 ms。介面的 CPU 主要花在自己的軟體繪圖與 JS。

## 三、CPU 接點

| 接點 | 讀 | 改 | 今天的值 | 判讀 |
|---|---|---|---|---|
| 核心拓撲 | 可 | — | 8 核同型（implementer `0x51` part `0x002`）；cpu0–5 上限 3.63 GHz（capacity 762），cpu6–7 上限 4.61 GHz（capacity 1024）；調頻器 `walt` | SM8850，平台 `canoe` |
| 頻率上限 `scaling_max_freq` | 可 | 不可（非 root） | 一次讀到 cpu0–5 2.36 GHz、cpu6–7 2.23 GHz；之後 15 分鐘取樣有 98–99% 的時間在硬體上限 | 上限會變動，不是常態被壓。2.23 GHz 與 Stage 6.2 記錄的降頻值相同 |
| 溫度 | 可（96 個 zone） | 不可 | CPU 各 zone 52–61 °C；`cpu-hw-trip` 95 °C；資源帳本自 12-05 起最高 96.1 °C，2% 的取樣在 85 °C 以上 | `sconfig=50`、Thermal Status 0、skin 45.7 °C（經 ADB） |
| cooling device 狀態 | 可 | 不可 | `battery` 12／16、`gpu` 8／17、`cpu-cluster0/1` 0、`display-fps` 0／16 | 當時接著電源充電中（AC，電量 64%） |
| cpuset | 經 ADB 可讀 | 不可 | `top-app`、`foreground` 都是 0–7；`background` 0–3 | Termux 是前景服務，落在 `foreground`，8 核都能用 |
| cpu 權重 | 經 ADB 可讀 | 不可 | `top-app` 5120、`foreground` 4096、`background` 1024 | |
| 綁核 `sched_setaffinity` | 可 | 可 | 所有 tracer 都是 0–7；測試程序綁 6–7 成功 | 手機上的同核效益沒有有效量測（DP-01 判 UNDERPOWERED） |
| nice | 可 | 可（rlimit 40，可到負值） | 介面 tracer 與 XFCE tracer 已是 −10 | 已經用了 |
| 排程策略 | 可 | `SCHED_BATCH`、`SCHED_IDLE` 可；`SCHED_FIFO` 不可 | | |
| uclamp | 可 | 不可 | 調高下限、調低上限都回 EPERM | 這條路關閉 |
| timer slack | 可 | 可 | 50 µs | 前景預設值 |
| Game Mode（`cmd game`） | — | 不可 | Termux 與 Termux:X11 都不是 game 類別，指令拒絕 | 這條路關閉 |
| 電源模式 | 經 ADB 可讀 | MIUI 擋 `settings put`（要開「USB 偵錯（安全設定）」） | `POWER_PERFORMANCE_MODE_OPEN=1`、預設 `enhance` | Stage 6.2 的結論是日常用均衡；現在開著效能模式 |
| PSI、zram 統計 | 不可（app 與 adb shell 都被拒） | 不可 | — | 記為 null |
| tracer 分流 | — | `F8_NO_SHARD`、`PROOT_F8_AUTOSHARD`、`f8-shard` | Electron 主程序自動分到獨立 tracer；stdout 是 pipe 的程序不分流，所以 Claude Code 會話留在介面 tracer | |
| 快速通道（`proot-fp`＋預載） | — | `/root/.config/f8fp/enabled` | P1（唯讀 git）運作中；P2（Bash 預載）NO-GO | 對長駐程序沒有評估過 |

## 四、GPU 與顯示接點

| 接點 | 讀 | 寫／用 | 今天的值 | 判讀 |
|---|---|---|---|---|
| `/dev/kgsl-3d0` | 可 | 可（`crw-rw-rw-`） | Adreno 840v2 | Turnip 可用 |
| `/dev/dma_heap/system` | 可 | 可 | 其餘 heap 都拒絕 | |
| `/dev/dri` | 不可 | 不可 | Permission denied | 沒有 DRM；Chromium 145 以上因此退回 SwiftShader |
| `/dev/ashmem`、binder | 可 | 可 | | MIT-SHM 靠 ashmem |
| KGSL sysfs | 只有 `gpu_model`、`gpubusy` | 不可 | 時脈、功率階等都拒絕（app 與 adb shell） | GPU 使用率可以取樣 |
| `/opt/mesa-kgsl` | — | `f8-gpu <程式>` | Mesa 26.0.6：Turnip（Vulkan 1.4.335）＋Zink | 環境變數見 [`f8-gpu`](../../../core-src/f8-tools/usr-local-bin/f8-gpu) |
| Claude 桌面版的啟動旗標 | 可 | `f8-claude-flags` | `--no-sandbox --disable-gpu --disable-dev-shm-usage --ozone-platform=x11`；Electron 45.6.1 | GPU 程序因此帶 `--use-gl=disabled` |
| Claude 桌面版附的繪圖函式庫 | 可 | — | 只有 `libvk_swiftshader.so`、`libvulkan.so.1`；**沒有** `libEGL.so`、`libGLESv2.so` | 官方套件沒附 ANGLE。要走 GPU 得另外補同版本的 ANGLE（Cursor 的套件有附） |
| X server `:1` | 被現行 hook 擋（含唯讀查詢） | 紅線 | `termux-x11 :1 -legacy-drawing` | 延伸功能清單今天沒讀到；[waydefu/GPU#134](https://github.com/waydefu/GPU/pull/134) 部署後可用 `xdpyinfo` 讀 |
| X server `:3`（實驗版） | 可 | 可 | 今天沒有啟動 | 有 DRI3；上屏由 X server 以 CPU 逐像素複製 |
| 顯示器 | 經 ADB 可讀 | — | 內建 1200×2608 120 Hz；HDMI 1920×1080 60 Hz | 大螢幕的幀預算是 16.7 ms |
| Android 硬體解碼器 | 經 ADB 可讀 | 只有 Android 原生程式能用 | `c2.qti` 的 av1、vp9、hevc、avc（各有 low_latency 版） | Linux 端沒有 VA-API 或 V4L2 |

### 既有實測與它們的適用範圍（倉庫內）

| 結論 | 數字 | 量的是什麼 | 能不能套到 Claude 桌面版 |
|---|---|---|---|
| Electron 開 GPU 沒有淨收益（`ELECTRON_GPU_NO_BENEFIT`） | Cursor 捲動加打字，CPU 秒數比值 0.963／0.966（門檻 ≤ 0.80，A/A 雜訊 5.1%）；p95 幀時間兩邊都是 25.0 ms；閒置時 GPU 程序 `--disable-gpu` 0.02 核、Turnip 0.15 核、Zink 0.28 核 | Cursor 單視窗 1000×800，在實驗版 `:3` | 部分。沒測動畫、串流輸出、Stable `:1` |
| 上屏成本在 X server | 1200×1200 60 fps：Vulkan→DRI3 0.91–0.98 核，GLX→DRI3 0.48 核 | 純清畫面的視窗，`:3` | 是結構性的：GPU 路徑每幀整窗上屏，軟體路徑只送變動區域 |
| 零複製不可行 | Android EGL 不收 dma-buf；系統 Vulkan 複製進 AHB 每幀 1.19 ms GPU，只省 0.03–0.11 核 | `:3` | 要零複製得改 Mesa WSI 與 X server，09-26 決定不做 |
| 2D GPU（Gate A）與 CPU 打平 | X server CPU 0.293／0.300／0.300 對 0.294／0.290／0.301 | XFCE 150 秒劇本，`:3` | 不適用：量的是 X 的 2D 操作，不是 Electron 合成 |

## 五、影片

- Chromium（`chromium-f8`，`--disable-gpu`）只能軟體解碼：1080p60 VP9 約 1.2 核（HANDOFF 11-30 的非凍結量測）。
- 硬體解碼器在 Android 端。沒有找到任何把 MediaCodec 橋接給 glibc 或 PRoot 程式的現成方案；Linux 版 Chromium 的 V4L2 解碼是編譯期選項。
- 倉庫已有的 Android 端通道：[`hermes-browser-gpu`](../../../core-src/f8-tools/local-bin/hermes-browser-gpu) 經 CDP 操作 Android Chrome，`f8-app-launcher` 在外接螢幕開 Android App。

## 六、可行性排序

| # | 方案 | 依據 | 預期 | 風險與關卡 | 下一步 |
|---|---|---|---|---|---|
| 1 | 量 Claude 桌面版的逐幀時間 | 沒有任何 Claude 桌面版的幀時間資料；Cursor 的 p95 是 25 ms，已超過 16.7 ms | 知道卡在 JS、光柵、合成還是上屏，後面的方案才排得出優先 | 要用除錯旗標重開一次 Claude（可還原）；除錯埠只開在本機 | 使用者同意後加旗標、錄一段串流輸出 |
| 2 | 影片交給 Android 端硬解 | 硬體解碼器只有 Android 原生程式能用；通道已存在 | 看影片時省約 1.2 核與對應的發熱 | 影片變成另一個 Android 視窗，不在 XFCE 的 Chromium 裡 | 做一個「把這個網址送到 Android 播放」的小工具，量 CPU 與溫度 |
| 3 | 持續記錄頻率上限 | 今天看到一次被壓到 2.23／2.36 GHz，但 15 分鐘取樣 98% 在上限；帳本沒有這個欄位 | 知道降頻多常發生、和充電及效能模式的關係 | 無（資源取樣腳本多讀兩個檔） | 在 `f8-resource-sample.sh` 加欄位 |
| 4 | Claude Code 會話移出介面 tracer | 會話佔介面 tracer 21% 的阻塞次數；冷目錄掃描時 tracer 會自己等磁碟（HANDOFF 11-30） | 只改善尾端卡頓；現行 log 裡沒有卡頓紀錄 | 要動 `f8-offload`／`f8d7` 的用法，屬現役工具，部署前要問 | 先確認 1 的結果有沒有指向 tracer |
| 5 | Claude 桌面版走 GPU 合成 | 路徑在 Cursor 上通過；Claude 的套件缺 ANGLE | 依既有實測，CPU 幾乎不變，閒置反而多 0.13 核以上 | 只能在 `:3` 試；日用的 `:1` 是 legacy drawing，不能改 | 等 1 的結果；合成或光柵是瓶頸才值得在 `:3` 試 |
| 6 | 快速通道用在長駐程序 | 沒有評估過；隔離量測 node 1.33×、python 2.0× | 改善會話內建的搜尋與讀檔，不是介面順暢度 | 現役工具 | 離線量一次 |
| 7 | 綁核 | 手機上沒有有效量測；`walt` 已在排程 | 不明 | 低（可還原） | 不優先 |
| — | uclamp、Game Mode、調頻器、溫控設定 | 權限拒絕或不適用 | — | — | 關閉 |

## 七、今天被推翻或修正的假設

- **「介面和會話擠同一條 tracer 所以卡」**：tracer 只用 3.8–7.7% 單核，介面自己就佔 71% 的阻塞次數，現行 log 沒有卡頓紀錄。平均而言不成立；只剩尾端卡頓的可能。
- **「CPU 被壓在一半頻率」**：第一次讀數如此，但之後 15 分鐘 98–99% 在硬體上限。是間歇現象，頻率要長期記錄才知道。
- **「把合成改到 Adreno 就會順」**：既有實測顯示 CPU 幾乎不變，原因是上屏要整窗複製。Claude 的套件還缺 ANGLE。
- **「模型大量時間花在重複手寫的腳本，做成工具就能省」**：12-05 起 13,577 次 Bash、684 萬字元裡，遮掉數字與字串後沒有任何出現 15 次以上的長指令。最大宗是用行內 Python 改檔（約 20%）、commit 與 PR 文字（約 11%）。可做成工具的只有兩類：會話紀錄分析（約 90 次）與裝置狀態探測（約 5%）。
- **第一次 15 分鐘取樣的 CPU 溫度欄作廢**：取樣腳本把固定值的 `cpu-hw-trip` zone 算進去，整欄都是 95.0。頻率、GPU、記憶體欄不受影響。修正後重取（每 5 秒一筆，取前 41 筆）：頻率上限全程在硬體上限；最熱的 CPU zone 中位數 33.9 °C、最高 79.5 °C。和第一次讀數（52–61 °C、頻率被壓）對照，被壓那一刻機身比較熱，但兩者只有一次對照，不能算出門檻。

## 八、沒量到的

- Claude 桌面版的逐幀時間與掉幀數。
- `:1` 的 X 延伸功能清單（DRI3、Present、MIT-SHM）。
- 每個 tracee 實際的 ptrace 攔截次數（只有阻塞次數這個上限）。
- 頻率上限被壓時的溫度與充電狀態。
- PulseAudio 的 6.2% 是不是閒置成本。
- 看影片時的實際 CPU 與溫度（今天沒有播放）。

## 附：DNS

`/etc/resolv.conf` 加了 `options single-request-reopen timeout:1 attempts:3`（備份 `/etc/resolv.conf.pre-f8-20261208`）。

- 依據：同日稍早預設設定下 8 次查詢有 7 次要 5–20 秒；以 `RES_OPTIONS` 帶同樣選項時 12 次全部 72 ms 以內，`git ls-remote` 5.8 s 降到 0.88 s。
- 套用當下的對照：修改前 20 次查詢最慢 40 ms，修改後 20 次最慢 66 ms。也就是修改前那一刻問題沒有重現，這 20 次不能證明改善，只能證明沒有變壞。問題是間歇性的。
