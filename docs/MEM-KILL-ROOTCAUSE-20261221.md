# 整個 Termux 被系統殺掉：根因與防護設計（2026-12-21）

範圍：POCO F8 Ultra（Android 17／HyperOS 4，非 root），工作都在 Termux 的 PRoot Ubuntu 裡。
每一條都標明是**事實**（附指令或出處）、**推論**或**未知**。量測日是 2026-12-21，非凍結量測；ADB 只做唯讀查詢（通道 5038），沒有碰 Stable `:1`／`com.termux.x11`。
原始輸出（`dumpsys`、事件紀錄）沒有進倉庫；判讀用到的數字都抄在本檔，重跑方式在第 7 節。

## 0. 結論

1. **原因是記憶體，不是子程序數量上限。** Android 對 12-21 兩次事故記下的原因都是 `LOW_MEMORY`（由 lmkd，Android 的低記憶體殺手，回報）。幽靈行程限制（Android 12 起會殺 App 底下多出來的子程序的機制）在這台手機是關的，而且它殺的是子程序，不會把 Termux 主程序記成 `LOW_MEMORY`。
2. **12-21 是兩次，不是四次**（02:44:30、13:20:01）。排程時說的「另外兩次」是同兩次事故，從另一個會話那一側看到的中斷。12-01 起 21 天共 6 次。
3. **被殺的不是肇事的程序。** lmkd 只能殺 Android 登記過的 App 程序；Termux 底下的 PRoot、Claude、ffmpeg 都沒登記，它們的記憶體只能靠殺掉只有幾十 MB 的 Termux 主程序來收回，而主程序一死，同一個 cgroup 的整棵樹跟著沒了。所以**防護只能從裡面做**：先把會暴衝的工作限住，或在系統動手前自己停掉它。
4. **可用記憶體的水位，兩個方向都不準。** 兩次事故放行時水位 4.6–4.8 GB（門檻 3.0／4.5 GB）；反過來，16 天裡水位低於 2.5 GB 有 66 段、只有 2 段之後被殺，最低到 1498 MB 也沒事。**下降速度**有鑑別力：30 秒內掉 1500 MB 以上共 10 次，有紀錄的 3 次事故全中，另外 7 次沒事。
5. **系統真正用來決定的指標，在 Termux 裡都讀不到**（卡住時間 PSI、換頁統計、水位線、zram）。讀得到的只有 `/proc/meminfo` 和同一使用者的程序用量。被殺前最後 47–94 秒目前完全沒有紀錄。
6. **核心上限（`RLIMIT_DATA`）適用單一程序的工作**（ffmpeg、node、python），不適用整棵瀏覽器（它是每個程序各算各的），也不能套在 `claude` 指令本身（閒置就佔 7.6 GB 的額度）。`RLIMIT_AS` 對瀏覽器完全不能用。

這個 PR 做的是第 5 點缺的那一塊（記錄器）與預留量的分析腳本；要改現役工具的部分只有設計，等使用者決定（第 5、6 節）。

## 1. 三個問題的答案

| 問題 | 答案 | 把握 |
|---|---|---|
| 系統記下的原因 | `reason=3 (LOW_MEMORY)`，6 次都是；幽靈行程限制關閉 | 事實 |
| 被殺前看得到的訊號 | 可用記憶體 12–27 秒內掉 1.9–2.7 GB；從開始下降算起 59–149 秒後被殺。水位本身不能預測。最後 47–94 秒沒有紀錄 | 事實（3 次有紀錄）＋未知 |
| 門檻該看什麼 | 看「放行後還會長多少」，不是當下水位：有上限的工作用上限算，沒有的用實測九成五位數。單一程序的重工作適合套 `RLIMIT_DATA`；瀏覽器要靠樹層級的守門 | 推論，附實驗 |

## 2. 事實

### 2.1 Android 記下的結束原因

`adb -P 5038 shell dumpsys activity exit-info com.termux`（Android 的 `ApplicationExitInfo`，每個套件保留最近 16 筆）：

| 時間 | 原因 | 當時的重要性 | 對應事故 |
|---|---|---|---|
| 2026-12-21 13:20:01 | 3 `LOW_MEMORY`，status 9 | 125（前景服務） | `PITFALLS-LOG.md` C2，ffmpeg 2K |
| 2026-12-21 02:44:30 | 3 `LOW_MEMORY` | 100（前景） | C1，ffmpeg 2K 加其他工作 |
| 2026-12-13 19:04:47 | 10 `USER REQUESTED`（強制停止） | 230 | 不是事故 |
| 2026-12-13 00:24:50 | 3 `LOW_MEMORY` | 125 | 沒有紀錄（當時沒有會話在動） |
| 2026-12-08 10:15:03 | 3 `LOW_MEMORY` | 125 | 56 秒內放行了 7 個 Termux 原生測試工作 |
| 2026-12-05 06:28:59 | 3 `LOW_MEMORY` | 125 | `HANDOFF.md`「12-05 上午整個 Termux 重啟一次」 |
| 2026-12-01 09:40:42 | 3 `LOW_MEMORY` | 125 | `PITFALLS-LOG.md` P10，無頭 Chromium |

更早的 9 筆是手動清除（`SwipeUpClean`）、強制停止、一次 ANR 與兩次 `SIGNALED`，不列。
官方定義：`REASON_LOW_MEMORY` 是「系統因記憶體不足而殺掉」；並非所有裝置都會回報（來源 [1]）。

幽靈行程限制：`getprop persist.sys.fflag.override.settings_enable_monitor_phantom_procs` 是 `false`；`device_config get activity_manager max_phantom_processes` 是 `null`（沒有覆寫）。AOSP 原始碼裡這個機制只在該旗標開著時修剪，殺的是 App 自己 fork 出來的子程序，預設上限 32 個（來源 [5]）。

### 2.2 12-21 是兩次

三個互相獨立的來源一致：

- 上表：12-21 只有兩筆。
- Claude 桌面版 `~/.config/Claude/logs/main.log`：12-20 18:00 之後只有兩個超過 90 秒的空檔，緊接著都是 `Starting app`（02:43:34→02:46:01、13:19:18→13:22:23）。
- 查詢當下（16:48）Termux 主程序已執行 3 小時 26 分，也就是 13:22 啟動後沒再重開。

排程會話的紀錄裡，兩次中斷的時間也是 02:42–02:47 與 13:18–13:22（背景工作被標成「前一個會話結束前沒跑完」）。它把 ffmpeg 的兩次與自己看到的兩次算成四次。

### 2.3 為什麼整棵樹一起死

- 事實：這個會話的 shell、Claude 桌面版、PRoot 都在同一個 cgroup `/apps/uid_10365/pid_<Termux 主程序>`（`cat /proc/self/cgroup`）。
- 事實（AOSP `lmkd.cpp`，main 分支，2026-12-21 讀取，來源 [3]）：lmkd 選受害者只走自己的表 `procadjslot_list`（`find_and_kill_process`），表裡的程序只來自 ActivityManager 的登記（`cmd_procprio`）。Termux 自己 fork 的程序不在表裡。
- 事實：6 次被殺時，系統記下的 Termux 主程序只有 43–54 MB（PSS；RSS 是 38–115 MB）。對照：12-21 下午查詢當下，PRoot 裡看得到的程序合計 4.1–5.6 GB（`/proc/*/statm` 加總）；事故當下的合計沒有紀錄。
- 事實：事故當下 lmkd 先殺別的 App。12-21 13:19:52 到 13:20:01 之間，`com.termux.x11`（Stable 的 Android 端，會自動重啟）被記了 6 次 `LOW_MEMORY`，最後一筆之後 Termux 主程序被殺；02:44 是 X11 先（02:44:23），7 秒後 Termux。
- 事實（同一份原始碼）：`PERCEPTIBLE_APP_ADJ` 是 200；要殺這一級以下（含前景服務與前景）的程序，條件比殺背景 App 嚴：殺過之後仍低於最低水位（註解寫「某個程序吃記憶體的速度比回收快」）、完全卡住（PSI complete stall 超過門檻）、或快取抖動到臨界值。
- 推論：ffmpeg 每秒吃 100–170 MB，lmkd 每殺一個背景 App 只收回約 100 MB，也殺不到 ffmpeg；壓力不退，它一路殺到 Termux。這台手機的 lmkd 是小米改過的（`killinfo` 事件的欄位與 AOSP 定義對不上，另有系統服務用 `umms1_normal_mem_pressure` 的名義殺背景 App），所以「套用的是哪一條條件」是推論，不是事實。

官方文件（來源 [2]）：lmkd 預設用 PSI（`ro.lmk.use_psi` 預設 `true`）；部分卡住門檻 70 ms、完全卡住 700 ms；另看快取抖動比例（`ro.lmk.thrashing_limit`，預設 100）與 swap 剩餘比例。`device_config list lmkd_native` 在這台只有 `thrashing_limit_critical=300`；`getprop` 看不到任何 `ro.lmk.*`。

### 2.4 被殺前的走勢

來源：`/root/.local/share/f8-ledger/resources.jsonl`（Claude Code hook 在事件發生時取樣，不是定時）、`~/.local/state/f8-heavy/queue.tsv`（放行當下）。數字是 `MemAvailable`，MB。

| 事故 | 放行／起點 | 之後 | 最後一筆 | 被殺 | 沒有紀錄的長度 |
|---|---|---|---|---|---|
| 12-21 02:44:30 | 02:42:01 放行 4613（門檻 3000） | 02:42:10 3553、02:42:28 1914、02:42:46 1652 | 02:43:17 2265 | 起點後 149 秒 | 73 秒 |
| 12-21 13:20:01 | 13:19:02 放行 4809（門檻 4500） | 13:19:13 3224 | 13:19:14 2845 | 起點後 59 秒 | 47 秒 |
| 12-08 10:15:03 | 10:13:08 4404 | 10:13:18 3720 | 10:13:29 2456 | 起點後 115 秒 | 94 秒 |
| 12-13、12-05、12-01 | 沒有取樣 | | | | |

下降速度：27 秒 2.7 GB、12 秒 2.0 GB、21 秒 1.9 GB。事故後 2–4 分鐘可用記憶體 5.5–6.9 GB。

險情（X11 的 Android 端被 lmkd 殺、Termux 沒事）：12-17 18:23:53–18:24:09 連續 6 次，12-18 14:26:14、14:40:17 各 1 次。

### 2.5 哪些訊號讀得到

| 訊號 | PRoot 內 | Termux 身分（`run-as`） | ADB shell |
|---|---|---|---|
| `/proc/pressure/memory`（PSI） | 拒絕 | 拒絕 | 拒絕 |
| `/proc/vmstat`（換頁、重新讀回的次數） | 是 proot-distro 綁上去的假檔，全 0 | 拒絕 | 可讀 |
| `/proc/zoneinfo`（水位線） | 拒絕 | 未測 | 可讀：Normal 區 min 13 MB、low 69 MB、high 125 MB |
| `/sys/block/zram0/mm_stat`、`/proc/swaps` | 拒絕 | 未測 | 拒絕 |
| cgroup 的 `memory.*`、`cgroup.procs` | 看不到檔案 | 未測 | 未測 |
| `/proc/meminfo` | 可讀（真的） | | |
| `/proc/<pid>/statm`、`status`（同使用者的程序） | 可讀；掃 147 個程序 47 ms | | |
| `/proc/self/oom_score_adj` | 可讀（這個 shell 是 200，Claude 桌面版是 0） | | |

所以裡面能用的只有 `/proc/meminfo`（`MemAvailable`、`MemFree`、`SwapFree`、檔案快取與匿名頁的大小）、各程序的用量，以及「自己醒來晚了多久」。ADB 讀得到 `vmstat`，但無線偵錯會斷（Termux 重啟、Wi-Fi 換點都會），不能當常駐來源。

### 2.6 水位與下降速度的鑑別力

資料：12-05 18:43 到 12-21 17:00，18,854 個取樣點（hook 取樣加 `f8-heavy` 的放行與執行中最低值）；期間 4 次 `LOW_MEMORY`，其中 12-13 那次前後沒有取樣。

`MemAvailable` 分布：最低 1498、1% 位數 2407、5% 2967、中位數 4268、95% 5472。

| 規則 | 觸發幾段 | 之後 5 分鐘內被殺 | 沒事的 |
|---|---|---|---|
| 低於 3000 | 154 | 3 段（提前 94、122、47 秒） | 151 |
| 低於 2500 | 66 | 2 | 64 |
| 低於 2000 | 22 | 1 | 21 |
| 低於 1500 | 1 | 0 | 1 |
| 30 秒內掉 ≥ 1000 | 32 | 3 | 29 |
| 30 秒內掉 ≥ 1500 | 10 | 3 | 7 |
| 60 秒內掉 ≥ 2000 | 3 | 1 | 2 |

限制：取樣是事件觸發，沒人在動時就沒有點；最後 47–94 秒都沒有點。所以「被殺那一刻水位多少」是未知。

排隊那一頭（`queue.tsv`，12-14 到 12-21）：被記憶體門檻擋下的等待共 246 筆、360 分鐘，放行當下可用記憶體中位數 4.5–4.7 GB。

### 2.7 核心上限的小實驗

每個實驗都經 `f8-heavy`、一次一個；子程序有核心上限（表中所列），外加守門：整棵樹 RSS 超過 1200 MB 或可用記憶體低於 3000 MB 就殺掉整個 session。實際最低可用記憶體 5282 MB。量的是 `/proc/<pid>/status` 的 `VmRSS`（實際佔用）、`VmData`（`RLIMIT_DATA` 計的量）、`VmSize`（`RLIMIT_AS` 計的量），整棵樹加總。node v24.20.0；Chromium 是 Playwright 的 `chrome-headless-shell`（1243 版，預載 `libnopci.so`）。

| 實驗 | 上限 | 結果 | RSS | VmData | VmSize |
|---|---|---|---|---|---|
| node 空轉 | AS 16000 | 正常 | 36 | 306 | 986 |
| node 配 300 MB Buffer | AS 16000 | 正常 | 337 | 607 | 1415 |
| node JS 堆積 282 MB | AS 16000 | 正常 | 469 | 731 | 1537 |
| node 配 800 MB Buffer | DATA 600 | exit 1，`ERR_MEMORY_ALLOCATION_FAILED`（可攔的例外） | 314 | 587 | |
| node JS 堆積 | DATA 500 | SIGABRT，`JavaScript heap out of memory` | 238 | 499 | |
| node 空轉 | AS 1500／AS 700 | 正常／啟動就崩 | | | |
| Chromium 空白頁 | DATA 8000 | 正常，6 個程序 | 390 | 615（單一程序最大 332） | 447,675 |
| Chromium 頁面配 300 MB | DATA 8000 | 正常，7 個程序 | 617 | 1229（最大 484） | 647,981 |
| Chromium 頁面配 300 MB | DATA 400 | **exit 0**，頁面裡是 `RangeError: Array buffer allocation failed` | 696 | 907（最大 362） | |
| Chromium 空白頁 | AS 16000 | 啟動就崩（SIGTRAP） | | | |
| Chromium 空白頁 | AS 64000 | 卡住直到 40 秒逾時（`Oilpan: Out of memory (CagedHeap reservation)`） | | | |
| Chromium 空白頁 | AS 300000 | 正常（上限 300 GB 等於沒有） | 243 | 205 | 197,916 |

現有程序的對照（唯讀掃描）：6 個 `claude`（Claude Code 的指令本體）各有 VmData 7.6 GB、RSS 只有 95–208 MB。

讀法：

- node：`VmData` ≈ 實際佔用 + 約 270 MB，上限算得準，撞到時會出聲（非 0 結束）。
- Chromium：每個程序預留約 50–200 GB 的虛擬位址，`RLIMIT_AS` 不能用。`RLIMIT_DATA` 是**每個程序各自**的上限、會被子程序繼承：限得住單一個分頁，限不住程序數；撞到時瀏覽器本身可能照樣 exit 0。
- `RLIMIT_DATA` 不能當成「所有指令一律套用」的預設：`claude` 這類程式閒置就超過任何有意義的上限。要按類別開。
- ffmpeg 的結果見 waydefu/GPU#284（`VmData` 約為常駐記憶體的 1.2–1.5 倍，撞到時可能 exit 0）。

### 2.8 預留量與實際下降量

`python3 scripts/f8_heavy_usage.py`，資料 12-20 01:40 到 12-21 16:58（1.6 天，615 筆；165 筆、26% 執行期間與另一筆重疊）。「獨占」指放行時另一個名額沒有工作。單位 MB。

| 種類 | 筆數 | 現在的預留 | 獨占筆數 | 中位數 | 九成 | 九成五 | 最高 | 建議預留 |
|---|---|---|---|---|---|---|---|---|
| node 腳本（多數會開瀏覽器） | 288 | 1500／500／900 | 214 | 287 | 577 | 722 | 949 | 800 |
| 其他 shell 腳本 | 63 | 1500 | 48 | 474 | 874 | 953 | 1432 | 1000 |
| 守門測試 | 54 | 1500 | 46 | 239 | 921 | 1102 | 1395 | 1200 |
| cargo | 39 | 1500 | 36 | 159 | 316 | 348 | 464 | 400 |
| pnpm／npm 腳本 | 27 | 900／1500 | 21 | 0 | 9 | 74 | 193 | 300 |
| ffmpeg 與影片輸出腳本 | 23 | 3000／1500 | 21 | 624 | 1319 | 1552 | 1706 | 不採用（見下） |
| python 其他、`claude plugin test`、python 單元測試、tsc／eslint | 各 8–37 | 1500 | 不到 20 | | | | | 資料不足 |

限制（都會讓表偏樂觀或偏雜）：下降量是整台手機的，別的程式同時配的也算在內；每 2 秒取樣一次；**被殺的工作沒有紀錄**，所以 ffmpeg 那一列少了最糟的兩筆（實際至少 2–2.7 GB），這一類要用上限、不用這張表。指令被 `F8_HEAVY_NEED_MB` 指定成 500 的 node 腳本有 6 筆超過預留。「指令裡寫明瀏覽器」那 11 筆是 2.7 節的實驗，不列。

估算：把建議值套回 12-14 到 12-21 的 246 筆記憶體等待（另一個名額的保留量照原紀錄，算保守），其中 110 筆（45%）、210 分鐘（58%）當下就會放行。

## 3. 推論

1. 事故的共同型態是「某個程序在幾十秒內多吃約 2 GB 以上」，不是「東西開太多慢慢滿」。有紀錄的 3 次都在 12–27 秒內掉 1.9–2.7 GB。已知的肇事者：ffmpeg（兩次）、一次放行多個原生測試、無頭瀏覽器整套回歸；更早還有 Python 把 2.2 GB 檔案整份讀進來（2026-09-23，`mem:lmk-kills-termux-stable`）。`PITFALLS-LOG.md` R4 的守門測資指數展開（12-01 晚）是同一型的暴衝，但 exit-info 裡沒有對應的 `LOW_MEMORY`，它有沒有殺到整個 Termux 是未知。
2. 放行時只看水位擋不住這種事：兩次都有 1.6 GB 與 0.3 GB 的餘裕，死因是放行**之後**的成長沒有上限。
3. 水位門檻也擋錯人：被擋的等待時間有 58%（筆數 45%）換成實測預留量後當下就能放行。
4. 被殺前 47 秒以上，裡面看得到異常（下降速度）。如果那時停掉成長最快的工作，記憶體會立刻還回去（事故後 2–4 分鐘水位都回到 5.5 GB 以上），來得及。這一點沒有實測過。
5. lmkd 的實際觸發條件（卡住時間、抖動、最低水位）在裡面量不到，只能用讀得到的數字找替代指標；現在的資料不足以選定。

## 4. 未知

- 被殺那一刻的可用記憶體、`MemFree`、swap 與檔案快取：最後 47–94 秒沒有取樣。
- 12-13 00:24、12-05 06:28 的觸發者：沒有任何取樣；12-13 當時沒有會話在動，可能是手機上別的 App。
- 小米版 lmkd 套用哪一條條件、`killinfo` 事件前六欄的意義。
- 事故當下 `logcat` 的 lmkd 訊息：事件緩衝區只留約 75 分鐘（1 MiB），主緩衝區約 1.5 分鐘，事後查時已被蓋掉。
- 派子代理的數量與被殺有沒有關係：沒有任何一次事故的紀錄指向它。
- 2.6 節的規則在每秒取樣下的表現：現在的統計來自稀疏的事件取樣。

## 5. 防護設計

原則：不加「擋某種指令」的守門規則。每一項寫明要改善的數字、怎麼量、什麼情況撤回、對額度的影響。
狀態用詞：已實作＝程式在這個 PR；已規劃＝只有設計。乙、丙、丁都沒有部署；甲在這份文件合併後由使用者決定常駐，見該項。

### 甲、記錄器 `f8-memwatch`（已實作、已測試；2026-12-21 已安裝並在跑）

每秒把 `/proc/meminfo` 的五個數字與「醒來晚了幾毫秒」寫成一行，每 10 秒加上程序用量總和與最大的三個。每行一次 `write()`，被 SIGKILL 也不會掉已寫的資料。檔案滿了換新檔時，新檔開頭寫一行 `# cont`，表示同一次執行還在繼續，所以連續跑很多天後被殺也認得出來。`report` 印出每次不正常結束前的取樣，`rules` 統計各候選規則在事故前與平常各觸發幾次。

- 要改善的數字：被殺前最後 60 秒每秒都有取樣的事故數。現在 0／6（最接近的一次，最後一筆也在被殺前 47 秒）。
- 怎麼量：下一次事故後 `f8-memwatch report` 有沒有那 60 秒；`rules` 表裡有沒有一條規則「事故前全中、平常每週不到 1 次」。
- 什麼情況撤回：到 2027-01-18，它自己的成本超過單核 1% 或常駐記憶體超過 30 MB；或經過兩次事故，`rules` 表仍沒有比「30 秒掉 1500 MB」更好的規則，就只留 `MemAvailable` 一欄或整個刪掉。
- 對額度的影響：0 token。實測 25 秒用 0.109 秒處理器時間（單核 0.44%，不含 PRoot 的轉譯成本），每 10 秒一次的程序掃描 47 ms。
- 使用者 2026-12-21 決定常駐：已裝成 `~/.local/bin/f8-memwatch`（與主線相同），自動啟動檔 `~/.config/autostart/f8-memwatch.desktop`，當天 17:59 起每秒一行。桌面重開後有沒有自動帶起來：NOT_RUN（下次 Termux 重開後看 `samples.tsv` 有沒有新的 `# start`）。停用：刪掉自動啟動檔並對該程序送 TERM。

### 乙、放行條件改看「還會長多少」（已規劃；要改 `f8-heavy`）

現在：`MemAvailable ≥ 1500 + need + 另一個名額 120 秒內的 need`。問題有兩個：`need` 多半是猜的 1500；另一個名額的保留量 120 秒就過期，而 02:42 那支 ffmpeg 是第 149 秒才把系統壓垮。

改成：`MemAvailable − 各執行中工作還沒用到的額度 − 新工作的額度 ≥ 保留量`。

- 額度：有核心上限的工作用上限；沒有的用 2.8 節的實測九成五位數。
- 還沒用到的額度＝額度減掉該工作到目前為止的下降量（`f8-heavy` 已經每 2 秒把最低值寫在各名額的 `.min` 檔），整個執行期間都算，不是只算 120 秒。
- 保留量先用 2000 MB（與 `f8-ffmpeg` 相同），等甲的資料再校正。

- 要改善的數字：被記憶體門檻擋下的等待（12-14 起 8 天 360 分鐘）；以及放行後被殺的次數。
- 怎麼量：`queue.tsv` 裡原因是 `MemAvailable` 的等待分鐘數；`usage.tsv` 裡下降量超過額度的比例；`exit-info` 的 `LOW_MEMORY` 次數。
- 什麼情況撤回：改後 7 天，下降量超過額度的工作多於 5%，或有被下調的種類在跑時 Termux 被殺，就改回原式。
- 對額度的影響：等待本身不花 token，但會拖長會話的牆上時間；估計等待時間少 58%。
- 時點：`usage.tsv` 只有 1.6 天，`WORKSTATION-PLAN-20261219.md` 訂的是滿 7 天再調。建議 12-27 重跑 `scripts/f8_heavy_usage.py`，數字沒有大變再改。

### 丙、單一程序的重工作按類別套核心上限（已規劃；要改 `f8-heavy`）

把 `f8-ffmpeg` 的做法推到其他「單一程序、撞到會出聲」的類別：node 腳本與 python。上限是每個程序的 `RLIMIT_DATA`＝該類的額度加固定開銷（node 約 300 MB），不超過「可用記憶體減保留量」。

不套的：`claude` 指令（閒置 VmData 7.6 GB）、cargo（多個 rustc 各算各的，而且實測最高只掉 464 MB）、沒量過的程式。瀏覽器單獨開的分頁會繼承到上限，等於限住單一分頁；整棵樹的總量交給丁。

- 要改善的數字：由單一程序暴衝造成的 `LOW_MEMORY` 次數（已知 3 次：2026-09-23 的 Python、12-21 的 ffmpeg 兩次；ffmpeg 已由 `f8-ffmpeg` 處理。09-23 那次早於 exit-info 保留的 16 筆，出處是 `mem:lmk-kills-termux-stable`）。
- 怎麼量：`exit-info`；`usage.tsv` 加一欄記該工作有沒有撞到上限。
- 什麼情況撤回：30 天內某一類有 3 次「撞到上限但其實是正常工作」，就提高或拿掉那一類；出現一次「撞到上限卻 exit 0 而且沒被發現」也拿掉那一類（Chromium 與 ffmpeg 都有這種行為，所以瀏覽器類不靠它報錯）。
- 對額度的影響：每避免一次整個 Termux 被殺，省下所有會話重新載入上下文與至少一次審查重跑（單次 10 萬 token 以上）；誤擋一次的成本是重跑那個工作。

### 丁、樹層級守門（已規劃；等甲的資料再定門檻）

給丙管不到的情況：多程序的工作（瀏覽器、多個 rustc）、沒排隊就跑的指令、別的會話疊上來。一個常駐程序看甲的取樣；條件成立時，在 `f8-heavy` 登記過的工作裡，停掉最近成長最多的那一個的程序群組（每個工作的成長量由程序用量算，不靠整機水位，避免殺錯人）。只動登記過的重工作，不動會話、桌面與沒登記的程序。

- 現在的候選條件：30 秒內掉 1500 MB 以上。16 天 10 次，其中 3 次在事故前（有紀錄的事故全中，提前 47–122 秒），7 次不是。用這條等於每兩天多重跑一個工作，換掉每次事故的整機重來。3 個樣本不足以定案，所以先做甲。
- 要改善的數字：`LOW_MEMORY` 次數（21 天 6 次）；目標是「肇事者在登記工作裡」的那幾次歸零。
- 怎麼量：`exit-info`；守門每次動手記一行（條件、停了誰、之後 5 分鐘水位）。
- 什麼情況撤回：30 天內停掉的工作有一半以上事後看不是成長來源；或守門動手了 Termux 仍被殺兩次以上。
- 對額度的影響：0 token；與丙相同的省與賠。

### 戊、不建議做的

- **調整派工門檻**（`f8-route` 的 1500／4100 MB）：16 天裡可用記憶體低於 1500 MB 只有 1 次，這條門檻幾乎不會擋到人，也沒有事故指向子代理數量。沒有證據支持調高或調低，維持不動。
- **把水位門檻提高**：2.6 節顯示提高只會多擋，不會多救。
- **改 Termux 在系統眼中的重要性**：02:44 那次 Termux 是前景（重要性 100）照樣被殺。

### 己、下次被殺後先做的事

重開後越快越好（事件緩衝區約 75 分鐘就被蓋掉），從 Termux 那側：

```bash
adb -P 5038 shell dumpsys activity exit-info com.termux | head -12
```

```bash
adb -P 5038 shell 'logcat -b events -d -v threadtime' | grep -E 'killinfo|am_kill|am_proc_died' > ~/lmkd-events.txt
```

記錄器有在跑的話，再加 `f8-memwatch report`（兩個紀錄檔都滿時它自己要用約 50 MB，等可用記憶體回升再跑）。三樣合起來就是那次事故的完整紀錄。

## 6. 這個 PR 的內容

- `core-src/f8-tools/local-bin/f8-memwatch`、`core-src/f8-tools/test_f8_memwatch.py`（28 個測試；把程式改壞 24 處，每處都有測試變紅）。沒有加進 `release.json`，`f8-deploy` 不會安裝它。
- `scripts/f8_heavy_usage.py`、`scripts/test_f8_heavy_usage.py`（9 個測試）：2.8 節的表。
- 本檔，以及 `WORKSTATION-PLAN-20261219.md`、`core-src/f8-tools/README.md`、`PITFALLS-LOG.md` 的對應段落；CI 多跑兩個測試檔。

沒有做：乙、丙、丁的程式（都要改現役的 `f8-heavy` 或新增常駐程序，等使用者決定）；`NOT_RUN`：記錄器的長時間常駐、每秒取樣下的規則統計、「停掉肇事工作來不來得及」的實測。

## 7. 重跑方式

```bash
adb -P 5038 shell dumpsys activity exit-info com.termux
```

```bash
adb -P 5038 shell dumpsys activity exit-info com.termux.x11
```

```bash
adb -P 5038 shell 'getprop persist.sys.fflag.override.settings_enable_monitor_phantom_procs; device_config list lmkd_native; cat /proc/pressure/memory'
```

```bash
python3 scripts/f8_heavy_usage.py
```

```bash
cat /proc/pressure/memory /proc/self/cgroup; grep -c . /proc/vmstat
```

2.4 與 2.6 節的統計是把 `resources.jsonl`、`queue.tsv`、`usage.tsv` 的時間與 `MemAvailable` 合併後算的；`f8-memwatch rules` 對自己的紀錄做同一種統計。這幾個檔不是純 UTF-8，讀的時候要用 `errors="replace"`。

## 8. 外部來源（2026-12-21 讀取）

1. Android Developers，`ApplicationExitInfo`：<https://developer.android.com/reference/android/app/ApplicationExitInfo>
2. Android Open Source Project，Low memory killer daemon：<https://source.android.com/docs/core/perf/lmkd>
3. AOSP `platform/system/memory/lmkd`，`lmkd.cpp` 與 `statslog.h`（main）：<https://android.googlesource.com/platform/system/memory/lmkd/+/refs/heads/main/lmkd.cpp>
4. Linux 核心文件，PSI：<https://docs.kernel.org/accounting/psi.html>
5. AOSP `frameworks/base`，`PhantomProcessList.java` 與 `ActivityManagerConstants.java`（`DEFAULT_MAX_PHANTOM_PROCESSES = 32`）：<https://android.googlesource.com/platform/frameworks/base/+/master/services/core/java/com/android/server/am/PhantomProcessList.java>

幽靈行程限制沒有找到官方的說明文件，只有原始碼；「Android 12 起」是既有筆記（`mem:phantom-process-killer`）的說法，這次沒有另外查到官方出處。
