# F8 小工具（現役副本，2026-12-08）

本機手寫的小工具，從安裝位置原樣複製，內容與當天的現役版本逐位元組相同。
正本仍是安裝位置那一份：在本機改完後，再把檔案複製回這裡提交。

| 目錄 | 安裝位置 |
|---|---|
| `termux-bin/` | Termux `$PREFIX/bin`（`/data/data/com.termux/files/usr/bin`） |
| `usr-local-bin/` | PRoot Ubuntu `/usr/local/bin` |
| `local-bin/` | PRoot Ubuntu `/root/.local/bin` |
| `usr-local-share/` | PRoot Ubuntu `/usr/local/share`（只收原始碼；編好的 `.dex` 不進倉庫） |

不在這裡、已收錄在別處的：

- `f8-redline` 與 hooks：`core-src/claude-hooks/`
- `f8-shard`、`proot-fast8`：`core-src/f8-proot-fast/`
- `f8-offload`、`hermes-bash`：`docs/f8-x-runtime-research-20261201/d1-deploy/`；`f8c5`／`f8c6`、`f8d7`：`docs/f8-x-runtime-research-20261201/device-packs/ca1/`

`f8-update` 與 `f8-rules` 內含 `~/.gemini` 的設定路徑，在 `scripts/check-governance.py` 的 `GEMINI_CONFIG_TOOLS` 有例外。`f8-update.test.py` 的安裝位置是 `/root/.serena/archive/f8-update/`。

## 清單

| 檔案 | 用途 |
|---|---|
| `termux-bin/f8desk`、`f8desk-external` | 啟動日常桌面：proot-fast 加上 Termux:X11 `:1`；後者用於外接螢幕 |
| `termux-bin/f8stop` | 結束 XFCE 與 `:1` |
| `termux-bin/f8-auto` | 依有無外接螢幕選桌面；由「F8 工作站」小工具在桌面沒開時呼叫（原「F8 自動」小工具 2026-12-12 併入） |
| `termux-shortcuts/` | Termux:Widget 的五個小工具（安裝位置 `~/.shortcuts/`）：「F8 工作站」（開桌面；已開著時選切換／關閉／重啟音訊）、「F8 外接」、「F8 設定」、「F8 遊戲模式」、「F8 開發模式」。測試：`python3 -B core-src/f8-tools/test_f8_workstation_widget.py` |
| `termux-bin/f8-devmode`、`f8-gamemode` | 「F8 開發模式」／「F8 遊戲模式」：一鍵切換無線偵錯等設定 |
| `termux-bin/f8-adb-port` | 找出無線偵錯（adb over TLS）的埠 |
| `termux-bin/f8-app-launcher`、`f8-app-launcher-phone` | 在外接螢幕或手機上開 Android App（固定 adb 裝置）。`f8-app-launcher` 只列常用 App（`~/.config/f8-external-apps/favorites`，一行一個套件名；選單最後的「＋ 加入 App…」「－ 移除 App…」增減） |
| `termux-bin/f8-fullscreen`、`f8-mouse-external` | 外接螢幕的全螢幕與滑鼠設定。`f8-mouse-external` 把目前接著的每一支外接滑鼠都綁到外接螢幕，不認型號（測試：`python3 -B core-src/f8-tools/test_f8_mouse_external.py`）；換了新滑鼠再按一次小工具即可。Android 17 起外接螢幕不能直接開 App，`f8desk-external` 與 `f8-app-launcher` 改成先開在手機再搬過去（`am display move-stack`），`f8-fullscreen` 不再列在「F8 外接」選單（`docs/PITFALLS-LOG.md` 2026-12-14）。2026-12-18 起 `f8-app-launcher` 搬完後在手機上留一個監聽，App 被 Android 彈回手機時立即搬回；開 App 時順便綁滑鼠、確認媒體音訊不走 HDMI（`docs/PITFALLS-LOG.md` B1–B3） |
| `termux-bin/f8-pulse-restart` | 重啟 Termux PulseAudio（AAudio sink＋給 PRoot 的 localhost TCP） |
| `termux-bin/f8-x11gpu` | 實驗版 `com.waydefu.x11gpu` 並排啟動器 |
| `usr-local-bin/f8-update`、`f8-update.test.py` | 更新中心：Claude、ChatGPT、Cursor、Antigravity、Hermes 的檢查與更新；Hermes 更新後補回本機補丁 |
| `usr-local-bin/f8-doctor` | 工作站唯讀健康檢查 |
| `usr-local-bin/f8-gpu` | 讓 glibc 程式經 `/opt/mesa-kgsl`（Turnip＋Zink）用 Adreno |
| `usr-local-bin/f8-adb-port` | 從 PRoot 呼叫 Termux 端的 `f8-adb-port` |
| `usr-local-bin/f8-android-apps` | rofi 選單開 Android App |
| `usr-local-bin/f8-audio-route`、`f8-audio-restart` | 切換 Android 媒體音訊輸出（ADB lane 5038），切換後重啟 PulseAudio。手機端小程式的原始碼在 `usr-local-share/f8-audio-route/F8AudioRoute.java`；重編：`javac --release 11 F8AudioRoute.java` 後 `~/android-sdk/build-tools/36.0.0/d8 --min-api 30 --output . F8AudioRoute*.class`，產出的 `classes.dex` 改名為 `/usr/local/share/f8-audio-route/f8-audio-route.dex`（大小不同時工具會自動重推到手機）。2026-12-18 修了兩個錯：Android 17 的 `getAudioProductStrategies` 多了 `boolean` 參數（舊版一呼叫就當掉）；HDMI 位址 `controller=0;stream=0` 沒加引號被手機 shell 從分號截斷 |
| `usr-local-bin/f8-ekbar-toggle`、`f8-mousebar-toggle` | 切換 Termux:X11 額外鍵列／滑鼠列 |
| `usr-local-bin/f8-xfce-session` | XFCE session 環境（`DISPLAY`、fcitx） |
| `usr-local-bin/hermes-desktop-f8` | Hermes 桌面版：獨立 shard，PATH 前置 f8hb（指令走 D1） |
| `usr-local-bin/cursor-f8` | Cursor（獨立 user-data-dir） |
| `local-bin/f8-rules` | 讓各桌面客戶端的規則檔保持一致：`check` 回報差異、`sync` 從共用正本重寫、`selftest` 驗證檢查會變紅。Claude Code 啟用 `agent-skills@waydefu-agent-skills` plugin 後，不再管 `~/.claude/skills/agent-router`，改為檢查它不存在（避免路由器載入兩次）。2026-12-10 起（f8-route 切片 D，`docs/F8-ROUTE-DESIGN-20261210.md` 11、14.8）：結果多了 `WARN`（印出來但不算失敗，只有 `FAIL` 讓 exit 1）；`check` 另外讀 `f8-deploy status --json`（本機改過或更新中斷 FAIL，欠部署 WARN，exit 4 表示正在部署、不判定；exit 2 表示無法比較已部署的 commit，FAIL；過期的變體 FAIL；agent-skills plugin 與共用 export 不同版、plugin cache 超過 5 版 WARN），檢查 `f8-route` plugin 啟用且在已部署的 commit、Claude 規則檔有 f8-route 規則段且沒有階梯表與記憶體表、`dispatch-table` 等於依已部署參數產生的表（`sync` 會重寫它；Claude 檔不收這一段）、`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` 等於參數的最大上限，以及派工紀錄：上次部署之後有 `error` 列 FAIL、更早但在 24 小時內 WARN（`decide` 逾時另算：24 小時內不超過 decide 列的 10%，decide 不到 30 列時少於 3 次，是 WARN，超過才 FAIL）、24 小時內 10 筆以上的 start 至少 90% 有 decide、模型別名解析到 `model_epoch` 以外 WARN。`selftest` 每項新檢查都有紅案例 |
| `local-bin/f8-restore` | 一鍵還原代理設定（接線、守門、規則檔、`f8-*` 工具、git 推送前掃描）：`save` 存下目前狀態（`f8-rules check` 全過、守門也真的會擋才存），`f8-restore` 換回最近一份好的，`apply --cloud 備份包` 用雲端私人備份補（包裡只有設定、規則與筆記；守門、工具與 git hooks 要靠存檔，或從倉庫重跑各安裝腳本）。還原要在自己的終端機輸入 `yes`，還原前會先存一份可反悔的副本。部署現役工具並確認 `f8-rules check` 全過後，跑一次 `f8-restore save`。測試：`test_f8_restore.py`。雲端備份包的 `settings.json` 若比現行接線舊，檢查會報 FAIL，再跑 `core-src/claude-hooks/install-wiring.py` |
| `local-bin/f8-heavy`、`f8-heavy.test.sh` | 重指令排隊（build、整套測試、headless 瀏覽器）。CI 已經會跑的整套檢查不在本機跑（2026-12-15）：`~/.config/f8-heavy/ci-only.tsv` 一行一個倉庫（`<owner>/<repo> 代號…`）。代號寫 `verify` 表示沒有「只跑指定檔」的版本，一律以 exit 76 拒絕；寫 `test:unit=files` 表示指令要指定 1–5 個測試檔、不含目錄或萬用字元才放行。`bash -c '…'` 裡的指令逐條判斷，倉庫看該指令實際執行的目錄（`cd`、`-C`）。`F8_HEAVY_LOCAL='<原因>'` 可照跑並留紀錄。沒列在表裡的倉庫不受影響。判斷用內嵌的 Python（只有指令提到表內代號時才啟動；語言比較見 `core-src/claude-hooks/HOOK-LANGUAGE.md`） |
| `local-bin/f8-shot` | 排隊的 headless Chromium 截圖 |
| `local-bin/f8-ffmpeg`、`test_f8_ffmpeg.py` | 裝成 `~/.local/bin/ffmpeg`（排在 `/usr/bin/ffmpeg` 前面；部署要使用者同意）。有 `-i` 的呼叫一次只跑一支（`flock`，等最多 `F8_FFMPEG_WAIT` 秒，預設 900，超過 exit 75；接在另一支 ffmpeg 管線兩端的不排隊，`-f null -` 照樣排），並用核心的 `RLIMIT_DATA` 限住記憶體：可用記憶體減 2000 MB、最多 6000 MB，不到 1000 MB 就等（`F8_FFMPEG_CAP_MB` 可固定）。ffmpeg 撞到上限時可能 exit 0 卻只寫出半成品，所以撞到就印 `f8-ffmpeg: memory cap of … reached`，原本 exit 0 的改成 exit 70。「撞到」指 stderr 出現 `Cannot allocate memory`，或 VmData 峰值離上限不到 64 MB。ffmpeg 被訊號結束時，包裝也以同一個訊號結束；呼叫端忽略的訊號（`nohup`）照樣忽略。沒有 `-i` 的（`-version`、`-h`、`-encoders`…）原樣執行。每次執行在 `~/.local/state/f8-ffmpeg/usage.tsv` 記一行（上限、VmData／VmHWM 峰值、等待秒數、是否撞到上限）。關掉：`F8_FFMPEG_OFF=1`，或直接呼叫 `/usr/bin/ffmpeg`。起因與實測：`docs/PITFALLS-LOG.md` 2026-12-21。管不到：用完整路徑呼叫的 ffmpeg（`/usr/bin/ffmpeg`、PRoot 外的 Termux 原生 ffmpeg）與 `ffprobe`。 |
| `local-bin/f8-memwatch`、`test_f8_memwatch.py` | 記憶體記錄器（不由 `f8-deploy` 安裝；使用者 2026-12-21 決定常駐：手動裝成 `~/.local/bin/f8-memwatch`，由 `~/.config/autostart/f8-memwatch.desktop` 在 XFCE 登入時啟動，更新時重新複製這個檔）。`f8-memwatch run` 每秒把 `/proc/meminfo` 的 `MemAvailable`、`MemFree`、`SwapFree`、檔案快取、匿名頁（MB）與「醒來晚了幾毫秒」寫成一行到 `~/.local/state/f8-memwatch/samples.tsv`，每 10 筆加上看得到的程序 RSS 總和與最大的三個；讀不到的欄位寫 `-`，不寫 0。每行一次 `write()`，被 SIGKILL 也不掉已寫的資料；同時只跑一個（`flock`），檔案超過 8 MB 換成 `samples.1.tsv`，新檔開頭寫 `# cont`（同一次執行還在繼續）。正常停止會寫 `# stop`，記錄器自己出錯寫 `# stop … error …` 並 exit 1（磁碟滿時這一行也寫不進去，那次執行會被算成不正常結束；下一次執行會先補換行，不會接在半行後面）；沒有 `# stop` 就接著下一個 `# start`，算一次不正常結束（整個 Termux 被殺就是這樣）。`f8-memwatch report [--before '時間'] [--secs N]` 印出每次不正常結束前的取樣（只印那一次執行的）；`f8-memwatch rules` 統計各候選規則（水位、下降速度、swap 寫出量、檔案快取、醒來延遲）在不正常結束前 5 分鐘內與其他時間各觸發幾次；不同次執行之間、取樣中斷超過 30 秒、或時鐘被往回調，不互相比較。兩個檔都滿時 `rules` 約用 59 MB、6 秒。變數：`F8_MEMWATCH_DIR`、`F8_MEMWATCH_INTERVAL`、`F8_MEMWATCH_TOP_EVERY`（0＝不掃程序）、`F8_MEMWATCH_MAX_MB`。起因與量法：`docs/MEM-KILL-ROOTCAUSE-20261221.md` |
| `local-bin/f8-mcp-lazy`、`test_f8_mcp_lazy.py` | 延遲啟動的 stdio MCP 代理（Claude Code、Codex 用）：有快取就自己回答開場與清單，第一次真的用工具才啟動本體。沒有快取時先啟動本體抄下答案，沒人用就在 2 秒後關掉（`F8_MCP_REST_S`）；`F8_MCP_STAY=1` 不關（`f8-serena-mcp` 在專案第一次使用時設定，因為 Serena 要在背景偵測語言）；`F8_MCP_EAGER=1` 關閉延遲 |
| `local-bin/f8-serena-mcp` | Serena MCP 啟動器（Claude Code、Codex、Antigravity、Cursor）。快取看的是設定內容，不看檔案時間與資料夾，所以新增專案不會讓快取作廢 |
| `local-bin/f8-claude-flags` | 把 F8 啟動旗標補回 Claude Desktop 的 `.desktop` 檔 |
| `local-bin/f8-web-open` | 用桌面瀏覽器開網址或本機 HTML：2026-12-21 起是 Google Chrome（`chrome-f8`），沒有它時退回 Chromium（`chromium-f8`），都起不來時交給 Android Chrome。XFCE 的預設瀏覽器指向它 |
| `install-f8-route.sh` | 把 `scripts/` 的 f8-route CLI（`f8_route.py`、`f8_dispatch.py`、參數檔）裝進 `~/.local/share/f8-route/releases/<commit>/`，用一次 rename 切換 `current`，連結 `~/.local/bin/f8-route`（部署現役工具需使用者同意；測試只對暫時 HOME 跑）。設計：`docs/F8-ROUTE-DESIGN-20261210.md` |
| `f8-deploy`、`release.json` | 讓本機裝的工具跟上 `waydefu/GPU` 已合併的某個 commit。`status`（唯讀）回報部署了什麼、欠部署、本機改過、變體過期、更新中斷；無法比較已部署的 commit 與 `origin/main` 時 exit 2、`behind` 為 `null`（不會顯示成沒有落後）；`apply <commit>` 先做完所有檢查並備份，再依序呼叫各自的安裝腳本、逐步驗證並寫日誌，中斷後重跑同一條即可接續；`rollback` 換回上一組（設定檔只還原自己動過的鍵）。`release.json` 列出每一項的來源與方向，`direction: local` 的項目只回報、不寫入。方向是倉庫到機器（這兩個檔案的正本在這裡，不是安裝位置）。`apply` 是部署現役工具，需使用者同意；本身第一次用手複製到 `~/.local/bin`。`status` 的退出碼：0 一致、1 需要處理、4 有 `apply`／`rollback` 正在跑（`in_progress: true`，這時什麼都不判斷，不是漂移，稍後再問）。測試：`test_f8_deploy.py`（暫時根目錄；`F8_DEPLOY_KILL_STRIDE=N` 讓中斷測試每 N 點測一次，CI 用 1）。2026-12-21 在手機上整檔 708 秒，86% 是 test 13、14 的每個中斷點（apply 68 點、rollback 約 20 點）各做一次「中斷→接續→還原」，一輪約 7 秒，多半是 PRoot 下開子程序的固定代價（一次 apply 41 次 `git`）；GitHub 上整檔 91 秒。全量交給 CI；本機改 `f8-deploy` 時用 `F8_DEPLOY_KILL_STRIDE=10` 先看一遍。`apply` 本身慢在 redline 那一步（見 `core-src/claude-hooks/f8-redline-rs/diff.py`），與這個測試無關。設計：`docs/F8-ROUTE-DESIGN-20261210.md` 第 14 節（與原設計不同之處在 14.7） |
| `local-bin/f8-r8-fixture` | 重建 Gate A P2 R8 lifecycle fixture |
| `local-bin/f8-adb` | 一個指令讓 ADB 可用（只走 lane 5038）：`f8-adb <adb 參數>` 自動啟 server、連線手機端點（`127.0.0.1:<探到的埠>`，不退回其他裝置）、補 `-P 5038 -s <serial>`；server 與裝置由工具決定（拒收 `-H -P -L -s -t -d -e -a --one-device`，清掉 `ANDROID_ADB_SERVER_*`／`ADB_SERVER_SOCKET`／`ANDROID_SERIAL`）；`--status`（直接問 5038，不啟 server）、`--done`（本機 kill-server，會切斷所有正在用 adb 的會話，平常不用）。多個會話可以同時執行：一個連線、其他等它；指令最長 600 秒（`F8_ADB_TIMEOUT`），超過 exit 124。守門 hook 把 `f8-adb` 當 `adb -P 5038` 判。測試 `python3 -B core-src/f8-tools/test_f8_adb.py` |
| `local-bin/chromium-f8` | 個人用 Chromium（與 Hermes profile、CDP 分開） |
| `local-bin/chrome-f8` | 個人用 Google Chrome（官方 `google-chrome-stable` arm64，經 Google 的 apt 來源更新），2026-12-21 起是預設瀏覽器。可以登入 Google 帳號同步（Playwright 的 Chromium 不行：Google 2021-03 起只讓 Chrome 用同步服務）。用 CPU 畫（`--disable-gpu`），設定檔在 `~/.config/chrome-f8`（不用 Chrome 預設的 `~/.config/google-chrome`：Chrome 在預設資料夾上不准開遠端除錯埠，當天搬書籤要用到）；書籤與瀏覽紀錄當天從 `chromium-f8` 的設定檔複製過去 |
| `local-bin/chatgpt-f8`、`chatgpt-hud` | ChatGPT（Codex）桌面版；後者加用量 HUD |
| `local-bin/antigravity-hub-zh` | Antigravity 繁中介面＋用量 HUD |
| `local-bin/cursor-gpu` | Cursor GPU 版（Turnip／Zink） |
| `local-bin/hermes-gpu`、`hermes-browser-gpu`、`hermes-hud` | Hermes 軟體算圖版、GPU 瀏覽器、用量 HUD 版 |
| `../f8-night/f8-night-gate`、`../f8-night/f8-night-next` | 過夜接力的關卡與判斷下一步的程式，見 `../f8-night/README.md`；兩支都在 `release.json` 的 `live-tools` 裡：`f8-deploy` 只回報差異，不會寫入 |
