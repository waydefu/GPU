# 本機限制總表（POCO F8 Ultra／Termux／PRoot Ubuntu）

2026-12-01 整理。這台機器「天生」或「已知無解」的限制，以及目前的對策；每項附 repo 內出處，沒有出處的寫「本機」（細節只在手機上的記憶檔）。
個別修補時踩到的坑寫在 [`PITFALLS-LOG.md`](PITFALLS-LOG.md)；現況與紅線以 [`HANDOFF.md`](../HANDOFF.md) 與 [`AGENTS.md`](../AGENTS.md) 為準。
帶日期的數字會過時，要用時現場重量。

## Android／Termux

| 限制 | 對策 | 出處 |
|---|---|---|
| 記憶體不足時 lmkd 殺掉**整個** Termux（PRoot、Stable 桌面、Claude、adb 都在它底下），不是肇事的那一支 | 開子代理前 `MemAvailable` ≥ 1500 MB；重工作經 `f8-heavy`，多步驟測試每步各自過門檻；模糊／壓力測試包 `ulimit -v 1500000`；裝置 runner 要內建記憶體 watchdog | [INCIDENT 1](../evidence/session/gate-a-a1/INCIDENT-20260923-LMK-KILLED-TERMUX.md)、[INCIDENT 2](../evidence/session/gate-a-a1/INCIDENT-20260923-2-LMK-B3-S.md)、[claude-hooks](../core-src/claude-hooks/README.md)、日誌 P10／R4 |
| Android 12+ 子程序限制（phantom process killer）沒關，桌面約 3 秒就消失 | 新裝置第一步由使用者在開發人員選項關掉；唯讀檢查 `getprop persist.sys.fflag.override.settings_enable_monitor_phantom_procs` 應為 `false`（Android 16 的 `settings get` 是 null，不能用） | [HANDOFF](../HANDOFF.md) |
| Termux `am`（app_process）缺 `ANDROID_ART_ROOT`／`ANDROID_I18N_ROOT`／`ANDROID_TZDATA_ROOT`／`ANDROID_ROOT`／`ANDROID_DATA`／`BOOTCLASSPATH`／`DEX2OATBOOTCLASSPATH` 時靜默 exit 0，intent 沒送出 | 啟動腳本繼承原環境再加變數，不要從空 dict 建；`termux-bg-run` 缺變數時 exit 4 | [調查報告](../evidence/session/proot/TERMUX-BG-RUN-REPORT-INVESTIGATION-20261127.md) |
| PRoot 內是假 root，Termux 的 apt 直接拒絕 | 用 `adb -P 5038 … shell run-as com.termux`（Termux 是 debuggable 版）；先 `apt-get install -s` 模擬 | [09-24 交接](../HANDOFF-NEXT-SESSION-20260924-PROOT.md) |
| Termux procps 的 `pgrep`／`ps` 把程序名截成 7 字 | 比對 `/proc/*/comm`，或用 PRoot 內 Ubuntu 的 `pgrep` | [09-25 交接](../HANDOFF-NEXT-SESSION-20260925.md) |
| 部分程序的 `/proc/<pid>/cmdline` 是「整串帶空格的命令列＋NUL 補位」（X server、Claude Desktop） | 比對前先 NUL→空格，再比「前綴＋空格或結尾」；測試資料兩種格式都放 | [09-25 交接](../HANDOFF-NEXT-SESSION-20260925.md) |
| 跑不了真 VM：Gunyah 只開受保護 VM（`ro.boot.hypervisor.vm.supported` 空白），系統有 AVF 元件但 Linux Terminal 需要非受保護 VM；同晶片別家可以，屬廠商韌體決定 | 不 root 無解；HyperOS 大改版後重查那一個 getprop，變 `true` 再評估（2026-11-30 實查） | 本機 |
| MIUI「USB 偵錯（安全設定）」關閉時，adb shell 的 `settings put` 全部 SecurityException（讀可以），即使 shell 有 WRITE_SECURE_SETTINGS | 要寫設定的工具先用同值寫入預檢，失敗就改手動 | 本機 |
| 省電模式會把 cpu6/7 上限壓到 768 MHz、cpu0–5 到 2.61 GHz | 量效能前先記錄 `low_power`／`POWER_PERFORMANCE_MODE_OPEN`／`speed_mode` | [Stage 6 稽核](../evidence/session/proot/stage6-audit-20261127/README.md) |
| 連 adb shell 都讀不到 `/proc/pressure/*` 與 zram `mm_stat`（SELinux）；`/proc/vmstat` 只有經 adb shell 讀到的是真的（PRoot 內是假檔） | 量不到寫 null；ZRAM 改看 `dumpsys meminfo`；vmstat 用 adb shell 前後差 | [Stage 6 稽核](../evidence/session/proot/stage6-audit-20261127/README.md)、[HANDOFF](../HANDOFF.md) |
| 磁碟常在 89–95%（09-25 89%、10-27 95%） | 95% 前先清；清什麼先問使用者 | 本機 |
| 「完全沒聲音」常是 Android 端該輸出裝置的媒體音量為 0（HDMI／藍牙各自記一份） | 先查 `termux-volume`／`termux-audio-info`，再查 PulseAudio | 本機 |

## ADB

| 限制 | 對策 | 出處 |
|---|---|---|
| 無線偵錯的連線埠每次都變，這支手機的 mDNS 找不到 | 一律用 `f8-adb-port` 重探（快取 → 掃描並驗證 adb 協定 → mDNS）；不沿用舊值 | [ADB-CONNECT](../ADB-CONNECT.md) |
| 任何 `-P <port>` client 呼叫都會自動起 server；`adb pair` 不帶 `-P` 會在 5037 偷開 server | 只用 5038（`adb -P 5038 …`），preflight 檢查預期 serial 而不只看 exit 0；測完 `adb -P 5038 kill-server` | [ADB-CONNECT](../ADB-CONNECT.md)、[gpu-structure](../.claude/rules/gpu-structure.md) |
| 家裡同一 SSID 有兩台 AP，手機每次漫遊 `AdbDebuggingManager` 就關掉無線偵錯（IP 不變，看不出來） | 長時間裝置量測前固定單一 AP；連不上先查 logcat 的 `Detected wifi network change` | [09-26 交接](../HANDOFF-NEXT-SESSION-20260926-GL.md) |
| 配對過期的埠仍會回應 adb 協定 | 找到埠 ≠ 已授權：要 `adb get-state` = `device`；TLS `CERT_UNKNOWN` 就重新配對（配對碼不離開本機輸入） | 本機 |
| PRoot 內 `ss`／`/proc/net/tcp` 看不到 adb 的 listener | 用程序清單判斷 server 是否在跑 | 本機 |

## PRoot

| 限制 | 對策 | 出處 |
|---|---|---|
| 路徑類 syscall 每次都要停給 tracer：比原生慢 10–19 倍（10-27：`stat` 46 µs、`getppid` 0.32 µs） | 快速通道（`proot-fp`＋`libf8fp.so`，P1 只給 Claude 的 git）；metadata 密集的工作（git、npm）最受影響 | [STEP0](../evidence/session/proot/PTRACE-HOTPATH-STEP0-20261201.md)、[P1](../evidence/session/proot/FASTPATH-P1-LIVE-20261201.md) |
| Ubuntu 的 glibc 程式不能在 PRoot 外原生執行：連 `true` 都被 Android app seccomp 以 SIGSYS 殺掉 | 原生對照只能用 bionic 或靜態程式 | [STEP0](../evidence/session/proot/PTRACE-HOTPATH-STEP0-20261201.md) |
| proot-distro 帶 `--kernel-release` 時，kompat 白攔 futex／epoll 等並拿掉 vDSO | proot-fast2 起修掉（現役 fast9+09c 已含） | [KOMPAT](../evidence/session/proot/PROOT-KOMPAT-OVERHEAD-01.md) |
| socket send／recv 被攔（55.5 µs 對 1.56 µs） | 自編 proot 改掉 | [TRACER-OVERHEAD](../evidence/session/proot/PROOT-TRACER-OVERHEAD-01.md) |
| 單一 tracer 被 Electron 或大量檔案 I/O 塞滿，整個桌面一起卡 | 自動分流 `f8-shard`；Claude 的 Bash 經 `f8-offload`、git 經 `f8-git` 各自用獨立 tracer | [AUTO-SHARD](../evidence/session/proot/AUTO-SHARD-01-RESULT.md)、[f8-proot-fast](../core-src/f8-proot-fast/README.md) |
| proot-distro 只把 `PROOT_NO_SECCOMP`／`PROOT_VERBOSE`／`PROOT_L2S_DIR` 傳給 proot，其他 `PROOT_*` 被丟掉 | 用包裝程式（`out8/auto/proot-fast8`）設定 | [AUTO-SHARD](../evidence/session/proot/AUTO-SHARD-01-RESULT.md) |
| 硬連結被 link2symlink 模擬成 `.l2s` 兩跳鏈：PRoot 內 `lstat`／`realpath`／`readlink` 不可靠（Termux home 下 readlink EINVAL）；`/tmp` 下測會得到錯誤的安心結果 | 判斷連結用 readlink＋`d_type`；路徑安全測試要在 Termux home 下做 | [Stage 7.6 l2s](../evidence/session/proot/STAGE7-6-L2S-AUTOSTART-20261128.md) |
| proot-fast 的 rtnetlink 模擬讓 `getifaddrs` EINVAL（Node 的 `networkInterfaces()` 丟例外） | `/etc/ld.so.preload` 的 f8ifaddrs shim；Python `ifaddr` 仍失敗 | [NETLINK](../evidence/session/proot/PROOT-FAST-NETLINK-01.md) |
| PRoot 內起的程式全被追蹤（TracerPid ≠ 0），任何 fork 技巧都逃不出 | 要量「沒被追蹤」的行為，經 TermuxService 啟動 | [untraced launcher](../evidence/session/gate-a-a1/p2-runtime-phase1/runner/start-x3-untraced.sh) |
| PRoot 內 `/proc/stat`、`ps` 的 %CPU 不可信 | 用各程序 `/proc/<pid>/stat` 的 ticks 取樣 | 本機 |
| 有計時器訊號的多執行緒程式，在 PRoot 下吞吐量大跌（與快速通道無關） | 壓力測試把訊號與無訊號分開跑 | [P1](../evidence/session/proot/FASTPATH-P1-LIVE-20261201.md) |
| 屬主缺執行權限的目錄，PRoot 的 stat 與 statx 回報不一致（600／700） | 快速通道交回 PRoot；比對測試排除這類物件 | [fastpath](../core-src/f8-proot-fast/fastpath/README.md) |
| 假 root 下 `chmod` 做不到真正唯讀 | 凍結的基線只靠雜湊保護 | 本機 |
| bionic linker 拒絕 glibc 的 `LD_PRELOAD`，帶著它的 Termux 程式起不來 | 只對 glibc 程式預載，並在程式啟動後從環境移除（`F8FP_STRIP_PRELOAD`） | [fastpath](../core-src/f8-proot-fast/fastpath/README.md) |

## GPU／圖形

| 限制 | 對策 | 出處 |
|---|---|---|
| 這支手機的 KGSL 回報 `UBWC_MODE=6`，上游 Mesa 26.0.6 只認 1–4，release 版不印訊息、直接 0 個裝置 | 自編 `/opt/mesa-kgsl`（帶 UBWC 5/6 與 0017 修補），經 `f8-gpu` 套用 | [MESA-KGSL](../evidence/session/gl/MESA-KGSL-UBUNTU-BUILD-01.md) |
| PATH 上的 `glxinfo`／`vulkaninfo` 是 Termux 版，載入 Termux 的 Mesa | 不能當 Ubuntu 程式的 GPU 證據；用 Ubuntu 的 libvulkan 探測 | [MESA-KGSL](../evidence/session/gl/MESA-KGSL-UBUNTU-BUILD-01.md) |
| Chromium 系 GPU 程序經 libpci 讀 `/proc/bus/pci` 失敗就 exit(1) | 要開 GPU 時同時帶 libnopci 與 mesa-kgsl；只帶其一更糟 | [GPU-PROBE](../evidence/session/gl/ELECTRON-GPU-PROBE-RESULT.md) |
| Electron 走 GPU 可行但沒有收益 | Electron 定案用軟體繪圖 | [ELECTRON-BENCH-01](../evidence/session/gl/ELECTRON-BENCH-01-RESULT.md) |

## Claude 與其他代理工具

| 限制 | 對策 | 出處 |
|---|---|---|
| `CLAUDE_CODE_SHELL_PREFIX` 不只包 Bash，也包 hook 與 CLI 啟動的 MCP；分流時 stdin 變 `/dev/null`，hook 會靜默放行 | `f8-offload` 遇到 `CLAUDE_PROJECT_DIR`（只有 hook／MCP 有）就原地執行 | [claude-hooks](../core-src/claude-hooks/README.md)、日誌「紅線 hook ＋ f8-offload」1 |
| Linux 版 Claude Desktop 沒有 computer use；這台的無頭 `claude -p` 沒登入 | 實測在桌面版會話或子代理裡做 | 日誌 R5、3 |
| Codex 的 `hooks.json` 一改，信任就失效、hook 被跳過 | 改之前先跟使用者約好，改完立刻請他重新信任；新規則另加一組 matcher | 日誌 R5 |
| 網路慢（10-27：GitHub 單次請求 5–7 s、git 傳輸 50–300 KB/s） | 大量下載先告知；重試前先確認不是網路問題 | 本機 |
