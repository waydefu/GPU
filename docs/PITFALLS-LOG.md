# 踩坑日誌（F8 工作站）

新的寫在最上面。每條格式：**症狀 → 真正原因 → 修法 → 下次怎麼避免**。
細節以記憶檔為準（`~/.claude/projects/-root-projects-GPU--/memory/<name>.md`，下文寫成 `mem:<name>`）；本檔只做整理與索引，不重複全文。
`mem:` 檔只在手機上，不在 repo；機器本身的限制另整理在 [`F8-MACHINE-LIMITS.md`](F8-MACHINE-LIMITS.md)，每項附 repo 內出處。本檔以手機上的 `GPU加速/docs/` 為正本，同步到 `waydefu/GPU` 的 `docs/`。

---

## 2026-12-21　診所影片：ffmpeg 輸出 2K 讓 lmkd 殺掉整個 Termux（兩次）

兩次都是同一個會話、同一個專案（`clinic-videos`，案件檔在 `cases/v38/`，不進 git），都是 lmkd 殺掉整個 Termux（會話、背景工作一起沒了）。lmkd 的紀錄要 logcat，當時 ADB 沒連上，所以「最後一根稻草」是推論；時間點與 `f8-heavy` 的紀錄（`~/.local/state/f8-heavy/usage.tsv`）對得上。

**當天補查**（ADB 連上後）：Android 記下的原因兩次都是 `LOW_MEMORY`（`dumpsys activity exit-info com.termux`：02:44:30、13:20:01），不是子程序數量上限。當天整個 Termux 被殺就是這兩次；C2 從放行（13:19:02）到被殺是 59 秒，不是 4 秒。被殺前的走勢、哪些訊號在 PRoot 裡讀得到、核心上限對 node 與瀏覽器的實測、防護設計，都在 [`MEM-KILL-ROOTCAUSE-20261221.md`](MEM-KILL-ROOTCAUSE-20261221.md)。下次被殺後先做的兩條查詢在該檔第 5 節「己」。

### C1. 2K 編碼還在跑，又疊了解碼和測試（12-21 02:4x）
- **症狀**：1.25 倍預覽的 2K 編碼在 02:42 經 `f8-heavy` 放行（可用 4.6 GB），02:44 只寫出 82 MB 半成品，沒有完成紀錄；Termux 重開，背景的審查子代理也中斷。
- **原因**：編碼本身重：1440×2560 每格是 1080p 的 1.8 倍，libx264 沒限執行緒（8 核，frame threads 各暫存多格），解碼端也滿核。它還在跑的時候又疊上：(1) 我**沒經 `f8-heavy`** 另跑一支 ffmpeg 解碼片尾 42 秒 2K 抽圖；(2) 審查子代理在背景跑會編碼影片的 reel 測試；(3) 另一個會話在跑 `claude plugin test`。`f8-heavy` 只在開始那一刻量記憶體，放行之後疊上去的工作沒人管（同 P10）。
- **修法**：一次只跑一支 ffmpeg，抽幾張縮圖也排隊；編碼加 `-threads 4`、`-x264-params rc-lookahead=10`、`-filter_threads 1`，解碼每個輸入 `-threads 2`；預覽先出 1080×1920，定稿才出 2K；有編碼在跑時不派會跑影片測試的子代理。
- **避免**：見 C2 的通則。

### C2. 開頭插一段 5 秒，正片音軌延後 5 秒，ffmpeg 把 2K 畫面先解好排在記憶體（12-21 13:19）
- **症狀**：v17（開頭換成 2 秒綠底卡＋3.5 秒回答片段，再接正片）經 `f8-heavy` 放行（可用 4.8 GB、門檻 3 GB），4 秒後 Termux 被殺，半成品只有 0.8 MB。前幾版同類輸出吃掉的記憶體一路變多：v14 1.05 GB → v15 1.32 GB → v16 1.71 GB。
- **原因**：一個 filtergraph 裡，正片聲音用 `adelay=5300` 延後、再和開頭的聲音 `amix`。`amix` 從 t=0 就向每個輸入要資料，延後的正片音軌也被拉著讀；同一個檔案的影像封包跟著被解碼，送進還沒輪到的 `buffersrc` 排隊（沒有上限），等於先把約 5 秒的 2K 畫面（每格約 5.5 MB）放在記憶體。v13–v16 延後 2.3 秒就已經在付這筆（所以用量一路漲），v17 延後 5.3 秒又多解一路 2K 輸入，超過門檻。`xfade` 的 offset 拉長也是同一類問題。
- **修法**：分兩段輸出。A 段：只做 5.5 秒開頭（卡片＋回答），存成中間檔。B 段：中間檔和正片用 `concat=n=2:v=1:a=1` 接起來（影像和聲音成對前進，不會有一邊被提早讀），只有一小段墊底配樂用 `adelay`（它的影像沒被用到，ffmpeg 不會解）。再用守門程式包住：每 0.25 秒讀 `MemAvailable`，低於 2.2 GB 就殺掉整個程序群組（`memguard.py`，在會話 scratchpad）。實測：兩段式 v17 同一台手機、同樣 78 秒 2K，開始時可用 6.8 GB，全程最低 5151 MB，只用掉約 1.55 GB，116 秒完成，品管通過。
- **避免**（通則）：
  - filtergraph 裡不要讓同一個檔案的某條音軌或影軌用 `adelay`／長 `xfade` offset 等很久才用；長延遲改成「先輸出前段，再 `concat` v+a 接起來」。
  - `f8-heavy` 的門檻只看開始那一刻；新的 filtergraph 第一次跑，用守門程式包著，看實測最低 `MemAvailable` 再決定門檻。
  - 每次輸出後看 `usage.tsv` 的用量；同一類輸出的用量一路變大，就是有東西在排隊，先查再跑下一版。

## 2026-12-25　同時接兩支滑鼠，只有一支綁到外接螢幕

- **症狀**：Logitech M350 與新加的 LXD 2.4G Mouse 同時接著；`dumpsys input` 裡前者的 `AssociatedDisplayUniqueIdByDescriptor` 是外接螢幕，後者是 `<none>`。小工具照樣顯示「外接滑鼠已套用」。
- **原因**：`f8-mouse-external` 找到第一支外接指標裝置就停（awk 的 `exit`），成功與否只看有沒有任何一個游標在外接螢幕上，所以第二支沒綁也算成功。
- **修法**：列出每一支 `Classes` 同時有 `CURSOR` 與 `EXTERNAL` 的裝置逐一綁定，再逐支讀回；沒綁到的會在提示裡寫出名稱。`f8desk-external`、`f8-app-launcher` 都呼叫它，不必另外改。備份：`$PREFIX/bin/f8-mouse-external.bak-20261225-allmice`。
- **避免**：綁定跟著裝置識別碼（descriptor），只存在記憶體。接上沒綁過的滑鼠、或手機重開機後，要再按一次小工具。無線滑鼠接收器會同時列出好幾個同名裝置（鍵盤、媒體鍵），只有含 `CURSOR` 的那個是滑鼠。

## 2026-12-18　外接 App：被彈回手機、鍵盤滑鼠、音訊

### B1. 「外接 App」沒滿版，Linux 開著時外接螢幕還是 Linux 桌面
- **症狀**：從「F8 外接 → 外接 App」開《鳴潮》，外接螢幕顯示手機鏡像（沒滿版）；Linux 桌面開在外接螢幕時則一直是 Linux 桌面。小工具沒有報錯。
- **原因**：A1 的 `move-stack` 有搬過去，但很多 App 的開場畫面會用新工作（`FLAG_ACTIVITY_NEW_TASK`）叫下一個畫面。這次啟動找到的是已在外接螢幕的工作，可是外接螢幕不准開畫面（`Not allow to launch ... on display 4`、`Failed to put Task ... on display 4`），Android 就把整個工作搬回手機（events log `wm_task_moved [task,task,0,...]`，原因 `bringingFoundTaskToFront`）。《鳴潮》在搬過去 1.1 秒後被彈回；104 工作快找 0.5 秒內；Canva 約 2.5 秒與 11.5 秒各一次。小工具只在搬完當下檢查一次，所以看不出來。另外舊版用 `am start -S`，會把已經開著的 App 強制關掉重開（遊戲進度跟著沒了）。
- **修法**：`f8-app-launcher` 搬完後在手機上起一個監聽（`nohup` 脫離 adb 連線；手機端的啟動、搬移、驗證與起監聽合併成一次 `adb shell sh -s`，整個流程約 3 秒）：開啟後 60 秒內跟著 `logcat -b events` 的 `wm_task_moved`，這個 App 的工作一離開外接螢幕就搬回去（實測 0.21–0.24 秒），60 秒後自己結束。拿掉 `-S`。紀錄在手機的 `/data/local/tmp/f8-extwatch.log`。
  - 12-18 晚更正：第一版監聽一直守到 App 關掉（另有 pid 檔交接與 12 小時上限）。結果使用者想切回 Linux 桌面時它會跟著搬回，而且程式變長。實測的彈回都在 12 秒內，改成只守 60 秒，那一整套刪掉。備份：`$PREFIX/bin/f8-app-launcher.bak-20261218-simplify`。
- **避免**：`/data/local/tmp` 不准 shell 建 fifo（`mkfifo: Permission denied`），要用管線；`adb shell input` 在 `persist.security.adbinput=0` 時被拒，不能拿來模擬點擊。真正的根治（外接螢幕可直接開 App）仍需 A1 那些被擋的路。

### B2. 外接 App 上鍵盤滑鼠沒反應（《鳴潮》），104 卻可以
- **症狀**：《鳴潮》在外接螢幕上，鍵盤滑鼠都沒反應；其他 App 有時正常。
- **原因**（12-18 晚更正：下面只對其他 App 成立。綁定與焦點修好後《鳴潮》仍不吃滑鼠，查到玩家回報 Android 版《鳴潮》會出現游標但不接受滑鼠輸入，官方的鍵鼠支援指 PC 版；所以《鳴潮》在手機上用不了滑鼠是遊戲本身，不是綁定問題。12-18 23:05–23:10 開著《鳴潮》實測：焦點在外接螢幕的 `GameActivity`、`Pointer Capture: UNCAPTURED`，滑鼠按下／放開各 105 次，標出目標的 70 筆全部送到 `GameActivity`，遊戲畫面沒有反應；這段時間 `resolvedPointerType: 0`（游標圖示為「不顯示」，由滑鼠所在視窗決定），所以本機上游標是遊戲自己藏的，和玩家回報的「游標會出現」不同。系統設定沒有強制顯示游標的選項）：當時 Linux 桌面（Termux:X11）在手機螢幕上、握有輸入焦點，並開著指標擷取（`dumpsys input`：`Pointer Capture: RELATIVE`，視窗 `com.termux.x11`）。指標擷取會把滑鼠整個交給那個視窗，不管滑鼠綁在哪個螢幕；鍵盤則送到有焦點的螢幕（`mTopFocusedDisplayId=0`），所以兩者都進了手機上的 Linux。
- **修法**：`move-stack` 本身會把焦點交給外接螢幕，焦點離開 X11 時 Android 會解除它的擷取（實測 `UNCAPTURED`、`mTopFocusedDisplayId=4`）。`f8-app-launcher` 搬完後在背景跑 `f8-mouse-external` 綁滑鼠（有接外接指標裝置時才跑，免得沒滑鼠時每次跳錯誤提示）。Linux 桌面在手機上時，碰手機螢幕會讓 X11 拿回焦點與擷取（原本會跳提示，12-18 晚精簡時拿掉）。App 關掉後焦點回到外接螢幕上的 X11，幾秒內自己重新擷取（實測）。
- **避免**：鍵盤滑鼠「沒反應」先看 `dumpsys input` 的 `Current Window with Pointer Capture` 與 `dumpsys window` 的 `mTopFocusedDisplayId`，不要先怪 App。要確認事件送到哪個視窗，用 logcat 的 `MIUIInput` 行（`deviceId=<id>` 與 `channel '<視窗>'`）；`<id>` 是 `dumpsys input` 裡 `Device <id>: <名稱>` 那一行的號碼，不是開頭 `<號碼>: <名稱>` 列表的號碼（兩者不同，例：滑鼠是 66 不是 81）。

### B3. 「禁止 HDMI 搶音訊」其實從沒生效
- **症狀**：媒體音訊跑到 HDMI（螢幕喇叭）。`f8-audio-route no-hdmi` 回報成功，`dumpsys audio` 的 `Non-default devices for strategy` 卻是空的；查到時 `active_for_media` 是 `hdmi`。
- **原因**：兩個錯疊在一起。(1) Android 17 的 `IAudioService.getAudioProductStrategies` 多了 `boolean` 參數，手機端小程式 `F8AudioRoute` 用反射找無參數版，`NoSuchMethodException` 後整個程序被系統殺掉（`rc=137`），`status`／`set`／`no-hdmi` 全壞；12-14 升級時只確認了方法名稱還在。(2) 更早就有：`run_dex` 把參數原樣交給 `adb shell`，HDMI 位址 `controller=0;stream=0` 在手機 shell 被分號截斷，只登記到 `controller=0`，Android 16 上也沒真的擋住 HDMI。
- **修法**：`F8AudioRoute` 先找無參數版，沒有就用 `(boolean)` 版（false、true 都試，取第一個支援 `USAGE_MEDIA` 的策略）；`f8-audio-route` 的參數用 `shlex.quote`。清掉錯的 `controller=0` 那筆，重設後 `nondefault` 只剩 `hdmi controller=0;stream=0`，媒體改走藍牙（沒有藍牙時走手機喇叭）。`f8-app-launcher` 每次開 App 都在背景確認一次，必要時重設並重啟 Termux PulseAudio。備份：`/usr/local/share/f8-audio-route/*.bak-20261218-sdk37`、`/usr/local/bin/f8-audio-route.bak-20261218-quote`。
- **避免**：系統大改版後，反射呼叫的系統方法要實際跑一次，不能只看名稱；工具回報成功之後要讀回設定確認。

### B4. 外接 App 開著時，按「外接 Linux 桌面」切不回 Linux
- **症狀**：《鳴潮》在外接螢幕上時按「F8 外接 → 外接 Linux 桌面」，畫面沒變；把遊戲從多工畫面滑掉後 Linux 才出現。
- **原因**：`f8desk-external` 只檢查 X11 是不是「在外接螢幕上」。X11 本來就在外接螢幕、只是壓在 App 後面，`move-stack` 到同一個螢幕不會把它拉到最上層（events log 在兩次按鈕時都沒有 X11 的 `wm_task_moved`），驗證又通過，於是什麼都沒做。
- **修法**（使用者 12-18 同意改 `f8desk-external`）：X11 已在外接螢幕時，把同一個螢幕上壓在它上面的其他工作搬回手機（`am display move-stack <id> 0`），再按一次 HOME 讓它退到背景（App 沒被關掉，從「外接 App」再選一次就搬回、不重開）。實測：計算機在外接螢幕時執行，計算機退到手機背景、外接只剩 Linux；再開回去是同一個工作。App 開啟後 60 秒內監聽還在，這段時間切回 Linux 會被搬回去。部署要使用者放行（redline `live-direct` 擋直接改寫現役 `f8desk*`）；備份：`$PREFIX/bin/f8desk-external.bak-20261218-raise`。

## 2026-12-14　升級 Android 17（HyperOS 4）後外接桌面失效

### A1. 外接螢幕只剩鏡像，「F8 外接」開不過去
- **症狀**：升級到 HyperOS 4（OS4.0.1.0，Android 17／SDK 37）後，「外接 Linux 桌面」把桌面開在手機上，外接螢幕只顯示手機畫面的鏡像。`am start --display <id>` 回 `activity launch is not allowed on a display that cannot host tasks`。
- **原因**：Android 17 新增「外接螢幕內容模式管理」。`DesktopModeHelper.canEnterDesktopMode()` 為 false 時（這台 `config_isDesktopModeSupported=false`），`SecondaryDisplayPolicy.forceEnableMirrorBuiltInDisplaySettingIfNeeded()` 會把 `secure mirror_built_in_display` 寫回 1，外接螢幕的 `canHostTasks=false`，啟動檢查（`ActivityTaskSupervisor.isCallerAllowedToLaunchOnDisplay`）就拒絕。Android 16 的 `force_desktop_mode_on_external_displays=1` 仍在，但已不起作用。
- **試過、確定不行的（沒有 root）**：`settings put secure mirror_built_in_display 0`（寫得進去，馬上被改回 1）；`setprop persist.wm.debug.desktop_mode_enforce_device_restrictions false`（`Failed to set property`，只有 userdebug 的 sepolicy 允許 shell 設）；`cmd overlay fabricate`（要 root）與直接呼叫 `IOverlayManager.commit`（`Non-root shell cannot fabricate overlays`）；aconfig 旗標全是唯讀。
- **修法**：不能「開」但可以「搬」。先把 App 開在手機，再 `am display move-stack <taskId> <displayId>`（taskId 取自 `am stack list`）。`ActivityTaskManagerService.moveRootTaskToDisplay` 只檢查 `INTERNAL_SYSTEM_WINDOW`（adb shell 有），`Task.reparent` 以 pid／uid `-1/-1` 呼叫檢查，在 `canHostTasks` 判斷之前就放行。搬過去的工作視窗是滿版 1920×1080、沒有 Android 工作列，手機螢幕照常可用。`f8desk-external`、`f8-app-launcher` 已改成這個做法，`f8-auto` 的綁滑鼠併進 `f8desk-external`，選單拿掉「外接 App 改成滿版」（`f8-fullscreen` 的 `am start --display` 在 Android 17 會被拒）。備份：各檔的 `.bak-20261214-movestack`。
- **避免**：拔掉螢幕，工作視窗會回到手機（`removeMode 0`）；重開機或重插後要再按一次小工具。這是 AOSP 的行為、不是小米的漏洞，但日後系統更新仍可能補上檢查：小工具失效時先用計算機重測 `move-stack`。備案（都還沒做）：用 `wm size 1080x1920` 讓鏡像滿版（實測可行，手機螢幕會顯示同一個桌面）；寫 App 用 Presentation 投到外接螢幕。

### A2. 滑鼠綁到外接螢幕的呼叫編號換了
- **症狀**：`service call input 42 ...` 不再綁定滑鼠，也沒有錯誤。
- **原因**：`IInputManager.addUniqueIdAssociationByDescriptor` 的 binder 編號隨 Android 版本改變：SDK 36 是 42，SDK 37 是 56；SDK 37 的 42 是 `isMicMuted`（回傳值而已，沒有副作用）。解除綁定是 57。
- **修法**：`f8-mouse-external` 依 `ro.build.version.sdk` 選編號，沒驗證過的版本直接拒絕。綁定只存在記憶體，重開機後消失。
- **避免**：系統大改版後，從 `/system/framework/framework.jar` 的 `IInputManager$Stub` 重新讀 `TRANSACTION_addUniqueIdAssociationByDescriptor`，不要沿用舊編號。

### A3. 外接螢幕上滑鼠變慢
- **原因**：Termux:X11 用指標擷取收原始位移（Android 的「指標速度」不適用），再乘上所在螢幕的密度（`TouchInputHandler.java` 的 `capturedPointerSpeedFactor * mMetrics.density`）：手機 480dpi 是 3.0，外接螢幕 128dpi 是 0.8，所以只剩約四分之一。
- **修法**：Termux:X11 偏好設定的「Captured pointer speed factor」調高（上限 300），或調 XFCE 的滑鼠加速。

### 這次升級另外確認沒變的
- 幽靈行程限制仍關閉（`persist.sys.fflag.override.settings_enable_monitor_phantom_procs=false`）。
- 小工具解析的 `dumpsys display`／`dumpsys input`／`dumpsys activity activities` 格式、`settings put global`（`persist.security.adbinput=1`）、`f8-audio-route` 用的 `IAudioService` 方法都還在。外接螢幕的 displayId 從 19 變成 4（腳本本來就是動態找）。
- 系統更新會關掉無線偵錯，Wi-Fi 重連也會；小工具失效先查它。

---

## 2026-12-07　輸入法切不到中文、上下工作列不見

### I1. GTK 程式沒挑到 fcitx5，Shift／Ctrl+Space 都沒反應
- **症狀**：fcitx5 在跑、新酷音已載入，但 Thunar 和 Claude 桌面版按 Shift 都切不到中文，系統匣也沒有鍵盤圖示；重啟 fcitx5（`fcitx5 -r`）後紀錄正常，仍然不行。英文照常可打。
- **原因**：桌面工作階段沒有設 `GTK_IM_MODULE`／`XMODIFIERS`，GTK3 只能依語系自己挑輸入法模組。`immodules.cache` 裡 fcitx、ibus 都標 `ja:ko:zh:*`，xim 也標了 `zh`，在 zh_TW 下 GTK 沒有選到 fcitx（ibus 沒在跑；xim 少了 `XMODIFIERS` 也接不上），按鍵根本沒送到 fcitx5。D-Bus 通道沒問題：Claude 桌面版經 `f8-shard` 啟動，環境變數有完整帶到。
- **修法**：`xfconf-query -c xsettings -p /Gtk/IMModule -n -t string -s fcitx`，xfsettingsd 即時推給 GTK 程式。新開的 Thunar 和已在跑的 Claude 桌面版都不必重開就能打中文。設定存進 `xsettings.xml`，重開機仍有效。另外在 `~/.config/fcitx5/config` 的 TriggerKeys 加了 `Control+space`，Shift 也保留（備份 `config.bak-20261207`）。
- **避免**：fcitx5 在跑卻沒反應時，先看程式有沒有選到它（`/Gtk/IMModule`、`GTK_IM_MODULE`），不要先懷疑 fcitx5 本身。Qt 程式與舊式 X 程式還要 `QT_IM_MODULE=fcitx`、`XMODIFIERS=@im=fcitx`；這得改 `f8desk`（現役工具），目前沒遇到就沒改。

### I2. 上下工作列「不見了」其實是程式開成全螢幕
- **症狀**：上下兩條工作列都看不到，滑鼠移到邊緣也叫不出來。
- **原因**：Claude 桌面版開成全螢幕（F11），全螢幕視窗蓋在工作列上面，跟工作列的自動隱藏設定無關。`xfce4-panel` 和外掛都正常在跑。兩條工作列另設了 `autohide-behavior=1`（視窗蓋到就隱藏），12-06 20:51 改的，找不到紀錄；上方那條已改回 `0`。
- **避免**：工作列不見先按 F11 或 Super+D 確認是不是全螢幕，再查 `xfce4-panel`。

### 代理操作注意
- 紅線 hook 會擋下代理對 `:1` 下的指令，連 `xfconf-query`、`fcitx5-remote` 這種只走 D-Bus 的也擋。所以這次的修改都由使用者在終端機執行，代理只讀 `/proc` 與設定檔。

---

## 2026-12-07　子代理留下永不結束的背景等待迴圈

### H1. `while pgrep -f X; do sleep …; done` 比對到自己
- **症狀**：子代理回報結束後，背景還掛著 `while pgrep -f "gradlew …"; do sleep 10; done` 這類 shell，跑了好幾小時；各專案都出現過。
- **原因**：子代理把 build 丟到背景後收不到完成通知，就自己寫迴圈等。`pgrep -f` 比對完整命令列，而迴圈本身的 `bash -c "while pgrep -f gradlew…"` 就含有這個字，所以條件永遠成立。子代理結束時沒有人停掉它開的背景工作。觸發點之一是派工說明與專案技能寫了「背景跑 build」。
- **修法**：`f8-redline` 規則 8（2026-12-09 前是獨立的 `no-pgrep-wait.py`），擋下 `while/until` + `pgrep -f` + `done` 的命令；共用規則 `dispatch-limits`（`f8-rules sync` 到各客戶端）與 `f8-implementer`／`f8-reviewer` 加上等待規則；nyxel-build 技能拿掉「背景跑 build」。
- **避免**：長指令前景跑並給工具 timeout，或背景執行後等完成通知／讀輸出檔；子代理回報前停掉自己開的背景工作。hook 只認得這一種寫法，`ps | grep` 輪詢等其他寫法靠規則；Codex／Hermes／AGY 不讀 Claude hook。

---

## 2026-12-02　桌面資料夾打不開：測試 fixture 讓 Thunar 空轉

### G1. PRoot 下權限 555 的資料夾，每被 stat 一次 ctime 就更新
- **症狀**：XFCE 桌面上的資料夾圖示雙擊沒反應。`Thunar --daemon` 還在、D-Bus `Ping` 有回，但 `org.xfce.FileManager.DisplayFolder` 10 秒逾時；主執行緒持續吃 CPU（停在 `ptrace_stop`），重啟後新的 Thunar 一開視窗又掉進同一個狀態。
- **原因**：快速通道 glue 測試的 fixture `/root/fp-ro`（`mk-jobs.sh` 的 `chmod 555`，見 E2）。在 PRoot 假 root 下，555 的資料夾外表顯示 `drwxr-xr-x`，但每次 stat 都把它的 ctime 改成當下（實測：連 stat 三次 ctime 各差 8 ms；改回 755 後就不再變）。Thunar 監看家目錄 `/root`：stat `fp-ro` → ctime 變 → 收到屬性變更 → 重載 `/root` → 再 stat……無限循環，主迴圈沒空處理開資料夾請求。取樣 `/proc/<pid>/syscall` 加 `/proc/<pid>/mem`，`newfstatat`／`faccessat` 幾乎全打在 `/root/fp-ro`。
- **修法**：`chmod 755 /root/fp-ro` 當場止血；`mk-jobs.sh` 把 fixture 改到 `/var/tmp/fp-ro`（rootfs 內、非 bind、沒人監看），glue 跑完 `chmod 755` 再 `rmdir`。
- **避免**：唯讀 fixture 不放在家目錄或桌面這類被檔案管理器監看的地方，測試結束要收掉。查「程式卡住」時先別殺程序：PRoot 下 `/proc/<pid>/task/*/syscall` 讀得到，殺掉就沒現場了。

### G2. glue 測試拿共用的 `$PREFIX/tmp` 當 bind 來源，結果受別的程式干擾
- **症狀**：搬 fixture 後重跑，正確版 `glue new` 出現 FAIL；差異只有 bind 來源本身的 nlink（364↔365）、目錄項數（894↔895）和 mtime。
- **原因**：`/fpglue/a/b` 和 `fp-ro/a/b` 都 bind 到 `$PREFIX/tmp`，也就是 guest 的 `/tmp`。別的程式在比對進行中改動它，「有／沒有 preload」兩次讀到的就不一樣。
- **修法**：bind 來源改成專用的空資料夾 `~/build/proot-fastpath/glue-src`；重跑後 4 項全過（正確版 0 差異，`mut-noglue` 仍有 3 處差異）。
- **避免**：差異比對的輸入不要用會被其他程式改動的共用目錄。

---

## 2026-12-01（晚）　快速通道 P1 上線（Claude 的 git 簿記）

### F1. 繞道探測在「同名 bind」下誤判
- **症狀**：端到端測試時，git 確實跑在 proot-fp 上，但函式庫 `on=0 gate=4`，沒有加速。
- **原因**：探測比較的是「經 PRoot」和「不經 PRoot」各讀一次 `/proc/self/cwd`。當 cwd 位在 guest 路徑等於 host 路徑的 bind 裡（例如 `~`），或在 `/`，兩邊字串相同，就被誤判成不是 proot-fp。
- **修法**：改比較 `/proc/self/exe`。PRoot 底下核心看到的 exe 是 loader，PRoot 回答的則是程式本身，兩者必定不同。
- **避免**：探測要選「只要繞道成功就一定不同」的東西，並且在多個 cwd 下都驗證過。

### F2. bash 會保留啟動時讀到的環境變數
- 在建構函式裡 `unsetenv("LD_PRELOAD")`，對一般 C 程式（例如 git）有效，git 的子程序就拿不到它；但 bash 仍保有自己的那份。P1 只對 git 預載，所以不受影響；要對 bash 預載時另外處理。

### F3. 包裝程式不要把 exec 改成子程序
- f8-git 原本 `exec f8-offload`。改成子程序之後，SIGKILL 只殺得到 f8-git，f8-offload 會變成孤兒繼續跑，還佔著輸出管道。（opus 審查重現）
- **修法**：保留 exec。「失敗時停用」改在 guest 端判斷：檢查自己的 tracer 是不是 proot-fp，不是就寫入 `disabled`。抽樣比對改成回答完之後另外背景跑。

### F4. 壓力測試的雜訊與 PRoot 既有問題
- **每秒 100–1000 次的計時信號**：多執行緒程式在 PRoot 底下吞吐量會崩，有沒有快速通道都一樣，是 PRoot 既有的問題。
- **屬主缺執行權限的目錄**：PRoot 自己回報 600 或 700 不一致（原生是 600）。壓力測試要排除這類物件；快速通道對它們本來就交回 PRoot。
- **測試被砍時正在放寬權限**：fixture 會永久停在放寬後的權限，要重建 fixture。
- **FIFO**：阻塞式開啟會一直等寫入端，壓力測試的路徑清單要排除。

### F5. 端到端的固定成本
- 每條 Claude git 都要經 f8-offload 開一個 shard（約 200 ms）。檔案少的 repo（clinic）只快 1.4×，大 repo 快 2.4×。下一步若要更快，常駐的暖 tracer 比再加一刀更有效。

## 2026-12-01（晚）　pnpm 安裝方式試驗（不用硬連結＋平坦 node_modules）

### N1. pnpm 11 不讀 `.npmrc` 的 pnpm 設定
- **症狀**：`.npmrc` 加了 `node-linker=hoisted`、`package-import-method=copy`，重裝後 `node_modules` 仍有 36,119 個連結和 `.pnpm`。
- **原因**：pnpm 11 的這類設定改到 `pnpm-workspace.yaml`（`nodeLinker`、`packageImportMethod`）或全域設定；`.npmrc` 只剩 registry、認證類設定。
- **避免**：改完用 `pnpm config get node-linker` 確認，再數 `find node_modules -type l`。

### N1b. pnpm 11 的全域設定不接受 `nodeLinker`
- `pnpm config set node-linker hoisted --location global` 會被拒（`ERR_PNPM_CONFIG_SET_UNSUPPORTED_YAML_CONFIG_KEY`）。全域 `~/.config/pnpm/config.yaml` 只收 `packageImportMethod` 這類設定，`nodeLinker` 只能寫在專案的 `pnpm-workspace.yaml`。
- 所以「只在這台手機改、不動 repo」只做得到 copy 那一半。

### N1c. hoisted 會讓 `pnpm deploy --legacy` 不讀 lockfile
- **症狀**：clinic 改成 `nodeLinker: hoisted` 後，容器用的 `pnpm deploy --prod --legacy` 警告 `prohibits to read or write a lockfile`，正式 runtime 的版本偏離 lockfile（例如 `@fastify/error` 4.2.0 → 4.3.0）。
- **教訓**：改 linker 這類全 repo 的依賴設定，不能只看單元測試，要把正式部署的產物也拿來比對（套件 name@version 集合＋依賴能否解析）。這次就是靠比對部署輸出才擋下。

### N2. 試驗不要讓 clinic 共用的 `.l2s` 倉被改動
- 用 `git clone --no-hardlinks`，安裝都用 `packageImportMethod: copy`。`git clone --local` 和 pnpm 預設的硬連結，都會讓 PRoot 把 clinic 的檔案搬進 `.l2s` 倉、改寫計數。
- 對照組要只差一個變數：兩份都用 copy，只差 isolated／hoisted，才能把差異歸因給 hoisted。

## 2026-12-01（晚）　PRoot 快速通道第 3 刀（ENOENT 自答）

### E1. 「bind 上層目錄」的紅色對照抓不到東西
- **症狀**：拿掉 bind 上層檢查的壞版本，在 glue 測試裡沒有變紅。
- **原因**：PRoot 平常把 bind 的上層目錄直接建在 rootfs 裡當佔位目錄，結束時再刪掉；只有 rootfs 不可寫時，才改用臨時 glue rootfs。所以一般情況下，這些目錄在磁碟上真的存在，壞版本也不會答錯。
- **修法**：建一個唯讀目錄 `/fpro`，把測試 bind 掛在 `/fpro/a/b`，逼 PRoot 改用臨時 glue，壞版本這才變紅。
- **避免**：紅色對照要先確認觸發條件在這個環境真的會出現；可以先用 `ls` 看 guest 與磁碟兩邊的狀態。

### E2. 安全檢查不讓刪 rootfs 根層目錄
- `rmdir /fpro` 被內建安全檢查擋下，必須由使用者本人核准，不可繞過。`/fpro` 只好留著當固定 fixture。
- **避免**：需要上層目錄唯讀的 fixture，不要放在 rootfs 根目錄，也不要放在 `/root/` 底下（2026-12-02 更正：`/root/fp-ro` 讓 Thunar 空轉，見 G1）；改用 `/var/tmp/fp-ro`，測試結束移除。

### E3. 已發布的證據不能改
- 第 2 刀的報告已隨 PR #66 發布，而 repo 規定 `evidence/` 只能新增、不得修改。第 3 刀因此另寫新檔 `PTRACE-HOTPATH-STEP1C-20261201.md`，資料也放在新目錄。
- **避免**：同一系列的後續結果，一開始就規劃成新檔。

### E4. 負載變化讓倍數不能比
- **症狀**：這一刀量到的倍數，看起來反而比上一刀低：`git status` 9.3× → 7.6×。
- **原因**：機器負載變輕，PRoot 基準快了很多（755 → 434 ms），倍數的分母變了。
- **修法**：PRoot、上一版、新版三者輪流交錯量（`perf3.py`），同一輪比較。結果是 `git status` 6.2× → 8.8×，`git grep` 4.1× → 7.6×。

### E5. 防護改寫後，紅色對照變盲
- `O_NOFOLLOW` 的處理從「直接拒絕」改成「物件存在才交回」之後，原本的 `mut-nofollow` 用 sed 改不到新的防護，結果和正確版一樣。
- **修法**：紅色對照的 sed 規則要跟著防護一起改；`make-mutants*.sh` 的 `gone`／`has` 檢查要對準新的防護行。

### E7. #67 收緊 GitHub 規則後，推 PR 的流程要跟著改
- `main` 的 ruleset：必須透過 PR、只准 merge commit、`governance` 檢查要綠、分支必須跟上 `main`；repo 關掉了 auto-merge。所以 CI 綠了要手動合併。另一個 PR 先合併的話，要先把 `main` 併進自己的分支、重跑 CI。
- 新版 `check-governance.py freeze` 在 `pull_request` 事件下，要求檢出的是「第一個父提交＝base」的合併提交，也就是 GitHub 的 merge ref。本機要先 `git checkout --detach origin/main && git merge --no-ff <分支>` 再跑，直接在分支上跑會報 `checkout does not match the pull request base`。

### E6. 特殊回傳值等於某個 errno
- 自答用的特殊值原本是 -2，剛好等於 `-ENOENT`；日後只要有人直接 `return fd`，核心回的 ENOENT 就會被當成自答。（opus 指出）
- **修法**：改成 -4096，落在核心錯誤碼範圍（-4095..-1）之外。

## 2026-12-01（晚）　PRoot 快速通道第 2 刀（開檔／讀目錄／fstat）

### P1. 攔了 open／fstat，走訪資料夾仍有 600 多次 openat、fstat 被攔
- **症狀**：`-v 5` 計數顯示走訪 8.7k 檔還剩 openat 606、fstat 613 次，正好約等於目錄數（582）。
- **原因**：glibc 2.39 的 `opendir` 內部用 GLIBC_PRIVATE 的 `__open_nocancel` 和內部 fstat，不經 PLT，LD_PRELOAD 攔不到；`fopen` 同理。（fable 指出，主代理用目錄數複核）
- **修法**：自己實作整組 DIR 函式（`opendir`／`fdopendir`／`readdir*`／`telldir`／`seekdir`／`rewinddir`／`dirfd`／`closedir`），以 magic 和 glibc 的 DIR 區分；`fopen` "r" 改成快速開檔再 `fdopen`。
- **避免**：動手攔截前，先用 `proot -v 5` 計數，確認呼叫到底從哪裡來。符號攔截只攔得到經 PLT 的呼叫。

### P2. fstat 讀到 PRoot 暫時放寬的權限
- **症狀**：權限 000 的檔開檔後 fstat，快速通道回 600，PRoot 回 000。
- **原因**：PRoot 假 root 開檔時會暫時 chmod，等那個程序下一次停下來才還原。快速通道的 fstat 不停，所以讀到暫時值。
- **修法**：fstat 也查補丁 13 的「正在放寬的物件」登記表，查到就交回 PRoot。
- **避免**：任何「不停下來」的查詢，都要考慮 PRoot 延到下一次停下才做的動作。

### P3. 帶 `O_NOFOLLOW` 的開檔，`F_GETFL` 少一個旗標
- **原因**：快速開檔是先驗證 `O_PATH` 再經 `/proc/self/fd/N` reopen。magic link 本身是 symlink，reopen 不能帶 `O_NOFOLLOW`（會 ELOOP），`F_SETFL` 也補不回去。
- **修法**：帶 `O_NOFOLLOW` 的開檔整個交回 PRoot。

### P4. git status 幾乎沒變快
- **原因**：git 開目錄時路徑結尾帶 `/`（`docs/`），而 `resolve()` 原本一律拒絕結尾斜線。
- **修法**：照 PRoot 規則處理：結尾斜線要跟著最後的連結走、結果必須是目錄；碰到連結或非目錄就交回。git status 從 4.5× 變 9.5×。

### P5. Electron 偶發整個沒加速
- **症狀**：約 1/6 次，Electron 主程序的快速通道初始化失敗（`gate=3`，trampoline 映射失敗）。子程序拿不到計數 fd，也跟著關。結果正確，只是沒加速。
- **原因**：Chromium 的 PartitionAlloc 在別的函式庫的 constructor 裡，先預留了一大塊隨機位址的記憶體池，偶爾蓋到固定位址 `0x28f8f00000`。
- **修法**：補丁 14 讓 PRoot 的 loader 在任何程式碼執行前，先映射 trampoline 頁。函式庫遇到 `EEXIST` 時，讀回比對內容，再自己設成 RX，設不成就關。loader 的 mprotect 失敗時會 munmap。（opus 複驗抓到：頁面停在 RW 會直接當掉）
- **避免**：
  - 固定位址的資源要在 exec 最早期由 loader 佔好。
  - 驗證偶發問題要寫成必定觸發的測試：讓一個依賴庫的 constructor 先佔位址，舊 loader 必紅，新 loader 必綠。
  - 測試統計輸出要記錄初始化停在哪一道檢查（`gate=`），偶發失敗才查得到原因。

### P6. 補丁 14 後，紅色對照全部「不變紅」
- **原因**：那些故意弄壞的版本，是補丁 14 之前從舊原始碼編的。它們不會沿用 loader 佔好的頁，快速通道直接關閉，行為和沒掛函式庫一樣，於是「和 PRoot 一致」。
- **修法**：`reg-all.sh` 每次開頭都從當下原始碼重編全部壞版本。
- **避免**：紅色對照必須和受測版本出自同一份原始碼；壞版本本身也要確認快速通道是開著的（`on=1`）。

### P7. 和 glibc 語意的細節差異（opus 審查抓到，已修）
- reopen 出來的暫時 fd 沒有 CLOEXEC：別的執行緒剛好 fork，子程序會多繼承一個 fd → 一律帶 `O_CLOEXEC` 開。
- open／fopen 是 cancellation point，快速通道原本不是 → 先 `pthread_testcancel()`。`opendir` 不是 cancellation point（glibc 用 `__open_nocancel`）。
- glibc 2.39 的 `fdopendir` 會拒絕 `O_PATH` fd（`EBADF`），也會把 fd 設成 CLOEXEC。
- glibc 2.39 的 `readdir` 不跳過 `d_ino==0`，只有 `readdir_r` 會跳。
- 初始化前就被要求關閉（例如更早的 constructor 呼叫了 setuid），初始化結束時不能再自動打開。

### P8. 測試本身的雜訊
- `/tmp` 會被其他會話即時寫入（nlink、項目數），`/proc/` 的 nlink 隨程序數變化，差異測試因此誤報。
- 修法：所有計數類輸出都要跳過易變路徑；corpus 不放 `/proc/`；相對路徑（從 `/` 出發的 `tmp`）也要判斷。

### P9. Node 幾乎沒變快
- **原因**：pnpm 的檔案在 PRoot 裡全是 link2symlink 模擬的硬連結（`.l2s`）。快速通道一律交回 PRoot，`openat@exit` 那 385 次就是 l2s 開檔。
- **下一步**：要自己處理 `.l2s`，Node 才會有收益。

### P10. 整套回歸跑到一半，Termux 被殺（記憶體）
- **症狀**：09:39 回歸跑到相容性測試（無頭 Chromium）時，整個 Termux 連同這個會話被 lmkd 殺掉。
- **原因**：`f8-heavy` 只在開始時檢查一次可用記憶體，但整套回歸是一個長命令，裡面依序開 Chromium、兩次 Electron；同時其他會話也在跑。
- **修法**：把整套拆成一步一步跑，每步各自經過 `f8-heavy` 的記憶體門檻；Chromium／Electron 放最後，門檻提高到 2.5 GB（`reg-rest.sh`）。
- **避免**：長的多步驟測試不要整串包在同一個 `f8-heavy` 底下；重的步驟要各自設門檻。相關：`mem:lmk-kills-termux-stable`。

## 2026-12-01（晚）　紅線 hook 的 Rust 移植

### R1. 原版 Python 有寫入繞過，四輪審查都沒抓到
- **症狀**：`printf "" > <凍結路徑>`、`> <凍結路徑>`、`X=1 > <凍結路徑>`、`echo "" >> /usr/bin/f8-shard` 全部放行。
- **原因**：
  - `all(c in PUNCT for c in '')` 對空字串回傳 True，所以空字串 token `''`/`""` 被當成指令分隔符，把重導向跟指令拆開。
  - 拆開後那一段沒有指令字，`if not args: return` 直接返回，跳過了寫入檢查。
- **怎麼抓到的**：Opus 中途審查移植版時，順著「Rust 照抄的可疑行為」往回查原版。
- **修法**：判斷分隔符前先要求 `t` 非空。寫入目標改在剝掉指令字之前檢查。新增 14 條測資，共 227 條。新舊版跑同一批 3000 筆模糊輸入，有 25 筆判定不同，全部是收緊方向。
- **避免**：
  - Python 的 `all()`／`any()` 遇到空集合有預設值（`all` 為 True、`any` 為 False），拿來當「是不是某類字元」的判斷前，先排除空字串。
  - 重寫或移植是重新審視原版的好時機：移植者列出的「照抄的怪行為」要逐條看。

### R2. 紅線 hook 也會擋自己的測試指令
- 在 Bash 裡直接寫 `> /x/gate-a-a1/v` 這種測試字串會被現役 hook 擋下，這是正確行為。
- **做法**：把測試輸入寫進檔案再讀。產生檔案時用字串拼接（`'gate-a'+'-a1'`），不要在指令裡寫出完整路徑。

### R3. Python 語意的手寫移植要注意的地方
- Python `re` 的 `$` 在沒開 MULTILINE 時，也會在結尾 `\n` 之前成立；Rust `regex` 不會。
- `\w`、`\s`、`isdigit` 的 Unicode 範圍兩邊不同，Python 的 `\s` 多了 U+001C–001F。所以從這台 Python 直接匯出字元對照表，綁定 3.12.3，`test.sh` 會檢查版本。
- 浮點數 `repr` 遇到剛好一半時，Python 用四捨六入五成雙；Rust 的 `{:e}` 往上進位。
- `serde_json` 的巢狀上限（128）和是否接受 lone surrogate 都跟 Python 不同，所以 JSON parser 也改成手寫。
- `panic = "abort"` 會讓 `catch_unwind` 失效。stack overflow 和 OOM 一定是 abort，等於失效放行，所以不能有無界遞迴。
- 驗證靠三層：測資、兩套各自獨立寫的差異模糊測試（實作者一套、我一套），加上紅色對照（拿 `cat` 或 `/bin/true` 當受測程式，必須報出大量差異）。

### R4. 紅色對照把手機記憶體吃光（lmkd 殺掉整個會話）
- **症狀**：補完 Fable 的發現後跑紅色對照，整個 Termux 被殺，Claude 會話中斷。
- **原因**：新加的測資 `A=$A$A` 重複 34 次，是用來測「變數展開上限」。新版有 64 KiB 上限，沒事；但紅色對照是拿**修正前**的舊版跑同一份測資，舊版會照指數展開到約 256 GB。Fable 審查時有設 `RLIMIT_AS` 才沒出事，我跑時沒設。
- **修法**：測資改成重複 14 次（256 KB）：超過上限所以新版仍判 ask，舊版也只吃 256 KB。之後跑 hook 一律包 `ulimit -v 1500000`。
- **避免**：
  - 「會讓舊程式爆掉」的測資，在紅色對照時一定會餵給舊程式。測資大小要選「剛好超過門檻、但舊程式吃得下」的值。
  - 跑會耗資源的對照時，先設資源上限（`ulimit -v`）。
  - 不要用 `pgrep -af` 列 Claude 相關程序：命令列太長，一次就塞爆輸出。

### R5. 把紅線 hook 擴到 Codex／Hermes／AGY 時踩到的坑
- **模型自己就會拒絕，所以 hook 測不到**：Hermes 被要求跑 `killall`、寫凍結路徑時，模型直接回文字，連工具都沒呼叫，hook 根本沒機會觸發。實機探針要選「模型不會拒絕、但 hook 會擋」的無害指令：這次用 `cksum /usr/local/bin/f8-shard`。cksum 不在唯讀白名單，碰現役路徑會被判 ask。
- **紅色對照要真的把 hook 關掉，不能只看模型拒絕**：
  - Hermes：`hermes hooks revoke` 撤銷授權，等 gateway 約 30 秒同步後重跑，再用 `_record_approval` 恢復授權。
  - Codex：只對單次執行加 `-c features.hooks=false`，不動設定檔，信任記錄也不會失效。
- **`hermes hooks test --payload-file` 的格式不一樣**：檔案裡要寫 `args`，不是 `tool_input`。Hermes 送進 hook 前才會把 `args` 轉成 `tool_input`。寫錯的話 hook 收到空的指令，回 exit 0，看起來像 hook 壞了。
- **Opus 端到端重現的覆蓋漏洞**（都已修好，並各有測資）：
  - Codex 用 shell 跑 `apply_patch <<EOF`，hook 收到的是 Bash，看不到 heredoc 裡的 patch。
  - Codex 的 patch 標頭可以縮排，原本的 regex 漏掉。
  - Hermes 對 OpenAI 系模型改用 V4A `patch(mode="patch")`，這種呼叫沒有 `path` 欄位。
  - Hermes 的 shell 在每次指令之間保留 cwd，但 hook 收到的是 gateway 程序本身的 cwd。修法：Hermes 指令結束時，shell 不能停在凍結或現役目錄。
  - 互動式 shell，例如 `adb shell` 後面不接指令，之後再用 `write_stdin` 送進去的指令完全不經 hook。修法：轉接模式下，不帶指令的互動式 shell 一律擋下。
  - AGY 的工具名稱沒有文件記載。修法：matcher 設成 `*`，已知的讀取工具放行，其他帶路徑參數的工具一律當寫入檢查。
- **每家處理 ask 的方式不同**：Codex 不支援 ask；Hermes 因為 `approvals.mode: off`，ask 會變成直接放行；AGY 無人值守時 force_ask 的行為不明。所以三家的 ask 一律轉成 deny，理由前面加上「需要使用者授權」。
- **Codex 的 `hooks.json` 只要一改，信任就會失效**：在使用者重新信任之前，hook 會被跳過。改之前要先跟使用者約好時間，一改完就請他重新信任。
- **Fable 最終審又找到的**（都已修好並有測資）：
  - Hermes 的 shell 會把 `export` 的變數一直留著，所以 `export E=<凍結路徑>` 之後，下一條指令再用 `$E`，hook 就看不到了。修法：在賦值的當下就擋。
  - 原本只要 shell 後面沒接指令就一律擋，結果把輸入來自 pipe／heredoc／檔案的 shell 也擋了（例如 `cat x | sh`、`adb shell <<EOF`）。這些 shell 不會停下來等人輸入，所以改成放行。
  - Hermes 的 `workdir` 只對單一指令有效，不會移動 session 的 cwd。只有指令裡真的執行了 `cd`／`pushd` 才套「cwd 不能停在凍結或現役目錄」的規則。
  - hook 設定裡 client 名稱打錯，例如寫成 `Codex`，原本會靜默放行，現在一律擋下並報錯。
  - 執行檔存在卻跑不起來（exit 126／127）時，Codex 和 AGY 會把它當成 hook 錯誤而放行。現在啟動腳本遇到這兩個退出碼會改用 Python 判斷。
- **Codex 新增 matcher 時，不要改既有的那一組**：信任記錄是依組別記的（`hooks.json:pre_tool_use:<組>:<序號>`）。另外加第二組，只有新的那組需要重新信任，原本 Bash 那組的防護不會中斷。
- **這個版本的 `gh` 沒有 `pr update-branch` 子指令**：改用 `gh api -X PUT repos/<owner>/<repo>/pulls/<n>/update-branch`。
- **用子字串比對工具名稱會誤中**：用 `repl` 判斷 REPL 工具時，也比對到了 Serena 的 `replace_content`。改成要求 `repl` 前後不能接英文字母。
- **子代理在背景工作還沒結束時，只能回報一次**：之後的回報都送不到。這時直接從實際產物驗證（安裝的 sha、測試結果、有沒有出現 stale 警告），不要等它回報。
- **子代理還在搬移時，參考檔又被改過**：`install.sh` 安裝前會拿當下的 Python 版做比對，不一致就不裝，所以搬錯的版本不會上線。另外還要通知子代理哪一版才是目標。
- **Linux 版 Claude Desktop 沒有 computer use**：官方說明寫「尚未推出」。Codex 的 cua_repl 是它自己的實作，所以可以用。

---

## 2026-12-01　紅線 hook ＋ f8-offload

### 1. 所有 hook 從 11-30 起都在空轉（最大的坑）
- **症狀**：紅線 hook 啟用後，新會話與 haiku 子代理的 `killall` 探針都沒被擋；沒有任何錯誤訊息。
- **原因**：`CLAUDE_CODE_SHELL_PREFIX=f8-offload`（11-30 為了減少介面卡頓加的）除了包 Bash 指令，**也包 hook 指令**，而分流路徑一律 `exec </dev/null`。hook 讀到空的 stdin，照「壞輸入就放行」的設計全部放行。`rtk hook`、hybrid2 提示 hook 也從 11-30 起靜默失效。
- **修法**：`f8-offload` 遇到 `CLAUDE_PROJECT_DIR`（Claude Code 只在 hook 的環境設這個變數，Bash 指令沒有）就直接原地執行。修好後同一會話：`killall` 被擋、`echo` 放行。PR waydefu/GPU#65 `ce69afb`。
- **避免**：
  - 全域包裝器（shell prefix、wrapper）上線時，要逐一確認它包到的**所有**東西：Bash、hook、MCP。
  - hook「沒反應」時，先在 hook 裡記 `os.fstat(0)` 與讀到的長度，確認 stdin 有沒有到，再懷疑載入問題。
  - 「失敗就放行」的程式要另外有一個「應該要紅」的對照組；不然壞掉跟正常看起來一樣。

### 2. 以為「hook 只在新會話載入」
- **原因**：錯的假設。`settings.json` 的改動在**已開的會話會熱載入**。第一次實測失敗被誤判成載入時機，其實是坑 1。
- **避免**：先量（stdin、debug log），再下結論。

### 3. 無頭 `claude -p` 不能拿來實測
- 這台的無頭 CLI 沒登入，跑不起來。實測只能在桌面版會話或子代理裡做。

### 4. 實測探針選錯會自己踩紅線
- 用 `adb devices` 當探針：hook 沒生效時會起 5037 server。改用 `killall <不存在的名字>`，擋不住也無害。

### 5. 用 regex 判 bash 指令，Fable 連退兩輪
- **原因**：bash 的引號、註解、here-doc、`$(…)`、管線、變數作用域，用 regex 一定漏，邊修邊冒新漏洞。
- **修法**：改寫成 Python `shlex`（`punctuation_chars` 處理 `;&|()<>`、`commenters=''`、`whitespace_split=True`），第 4 輪 APPROVE。
- **避免**：要「理解」shell 語法就用斷詞器，不要用 regex。

### 6. 斷詞與作用域的細坑（都已收進 213 條測資）
| 坑 | 原因 | 修法 |
|---|---|---|
| `grep '#define'` 被當註解吃掉 | `shlex` 預設把字中間的 `#` 當註解 | `commenters=''` ＋ 自寫「看得懂引號」的註解剝除 |
| `VAR=5038 adb …` 的設定漏到後面的指令 | 前綴賦值和單獨賦值的作用域不同 | 單獨賦值與 `export` 是全域；前綴賦值只對該指令有效 |
| `pids=$(pgrep …)` 的變數值變成 `'$'` | 斷詞器把 `$(` 拆開 | 值是 `'$'` 或 `` '`' `` 時不存；另用原始字串比對追蹤 process 變數 |
| `cat <<EOF \| bash` 的 here-doc 內容沒檢查 | 只看 here-doc 之前的前綴 | 判斷「餵給 shell」要看整行 |
| bash 版：巢狀 `[[ =~ ]]` 覆蓋 `BASH_REMATCH` | bash 只有一組 `BASH_REMATCH` | 先把比對結果存進區域變數，再做內層測試 |

### 7. 測試名稱撞號
- `test_f8_offload.sh` 新增的 T15／T16 與既有的同名，改成 T17／R17。新增測試前先 `grep` 名稱。

### 8. f8-offload 的 T8／T13 是不穩的測試
- 它們算的是**全系統**的程序數。有其他 Claude 會話同時在跑時會誤報；修改前的版本一樣會失敗，跟這次的修正無關。需要另外把測試隔離。

### 9. 新會話一開就吃掉約 10 萬 token
- **原因**：不在 `settings.json` 裡，是桌面版帳號帶進來的：superpowers 外掛（已停用）、data 外掛、約 330 個連接器工具名。11-29 精簡後原本是 83–85k，現在是 98.5k。連接器使用者選擇保留。見 `mem:claude-context-trim-20261129`。

### 10. serena 一直 `CONNECTION_CLOSED`：很可能也是坑 1
- 12-01 對照實驗：
  - 經 `f8-offload` 啟動 `f8-serena-mcp`、**有** `CLAUDE_PROJECT_DIR` 時，`initialize` 正常回應。
  - 沒有這個變數時完全沒有回應，跟 hook 讀到空 stdin 是同一個機制。
- **還沒證實**：CLI 啟動 MCP 時會不會設 `CLAUDE_PROJECT_DIR`。桌面版自己起的 hybrid2 relay 環境裡沒有這個變數，但它也不經過這個前綴，不能拿來推論。
- **下一步**：12-02 開新會話，看 serena 有沒有連上。如果還是失敗，就改用 MCP 專屬的判別條件，例如在 `~/.claude.json` 的 serena `env` 裡加一個旗標。

### 11. Rust 工具鏈（不是坑，記成本）
- 12-01 網路好時裝好了 rustup minimal：`rustc 1.100.1`，佔 505 MB（`~/.rustup`）＋ 20 MB（`~/.cargo`）。`regex` 和 `serde_json` 已抓進 `~/.cargo/registry`。
- 骨架在 `~/.claude/hooks/f8-redline-rs/`（只讀 JSON、不做判斷），release 版編譯 27 秒，執行檔 1.5 MB。
- PRoot 內各跑 20 次平均：**Rust 5–7 ms／次，Python 版 68–71 ms／次**。
- 移植的前提：213 條測資要跑出完全相同的結果，而且要經過 Opus 審查（`mem:review-model-opus`）。

---

## 之前的坑（索引）

### PRoot／追蹤器
- 每個指令都 stat：路徑類 syscall 在 PRoot 慢 10–19 倍 → `mem:perf-baseline-20261027`、`mem:ptrace-step0-20261201`
- kompat 無條件攔 futex／epoll → `mem:proot-kompat-traps-futex`
- socket send/recv 全被攔給追蹤器 → `mem:proot-socket-syscalls-trapped`
- `.l2s` 連結讓 lstat／realpath 失效 → `mem:proot-l2s-hides-links`
- proot-fast 讓 `getifaddrs` 失敗 → `mem:proot-fast-getifaddrs-shim`
- 單一追蹤器被 Electron／檔案 I/O 塞滿 → `mem:tracer-shard-v7`、`mem:claude-ui-lag-cold-scan`
- PRoot 內啟動的 X 會被追蹤，效能量測要用 untraced 啟動 → `mem:x3-must-run-untraced`
- 熱路徑去 ptrace 原型的多個坑 → `mem:ptrace-step1-fastpath`

### Termux／Android
- lmkd 會殺掉整個 Termux（含 Stable） → `mem:lmk-kills-termux-stable`
- 子程序限制沒關，桌面 3 秒就消失 → `mem:phantom-process-killer`
- `am` 靜默 exit 0（缺 7 個環境變數） → `mem:termux-am-env-trap`
- apt 在 PRoot 被 root 檢查擋，改用 `adb run-as` → `mem:termux-pkg-via-adb-run-as`
- argv[0] 被塞進整串命令列 → `mem:argv0-whole-cmdline-trap`
- Gunyah 擋住 AVF → `mem:avf-blocked-gunyah`

### ADB
- Wi-Fi 漫遊會關掉無線偵錯 → `mem:adbwifi-roaming-disable`
- mDNS 舊 endpoint、鎖屏、Monitor 殺子程序、`/proc` 迴圈殺到自己 → `mem:device-run-hazards-20260923`
- `adb pair` 沒帶 `-P` 會偷開 5037；省電模式鎖頻 → `mem:stage6-adb-baseline-findings`
- 外接小工具的 mDNS 與 `setsid -f` → `mem:f8-widgets-external-display`

### 工具與代理
- Hermes 更新在 PRoot：uv hardlink EPERM → `mem:hermes-update-proot-uv-hardlink`
- Hermes 重在啟動（firebase MCP、serena 漏出） → `mem:hermes-heavy-change-watcher`
- Serena 啟動走遍整棵樹、延遲啟動代理 → `mem:serena-gitignore-walk-loads-tracer`、`mem:serena-lazy-proxy`
- Electron 開 GPU 會死（libpci） → `mem:electron-gpu-libpci-exit`
- Mesa KGSL 缺 UBWC 6 修補，靜默 0 個裝置 → `mem:mesa-kgsl-ubuntu`
- Drive 連接器的限制 → `mem:drive-docs-refresh`

### 證據與 PR
- 疊層 PR、已合併後才推、raw logcat 外洩 → `mem:gpu-repo-pr-pitfalls`
- 判定器漏洞白燒裝置時間 → `mem:verify-before-device-runs`
- XFCE runner 的 telemetry 每秒 5.4 萬行 → `mem:xfce-runner-telemetry-firehose`
- 觸控讓 bench 作廢 → `mem:bench-touch-invalidation`

### Gate A（研究已暫停，回顧時用）
- `DE_RESET`、generation、nonce、只加速 PictOpOver、BGRA 目的地等 → `mem:archive-gpu-research`
