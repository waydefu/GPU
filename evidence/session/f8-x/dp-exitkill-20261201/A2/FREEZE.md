# DP-EXITKILL FREEZE（範本；ADR-F8X-001 V6、D4）
# 在看到任何資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 runner 內的規則依本檔計算。

日期：2026-12-01
執行者：Claude Opus 5.5（手機本機 Claude Code 會話）
授權範圍（使用者原話或授權紀錄連結）：使用者在手機本機會話：「依 docs/f8-x-runtime-research-20261201/13-DEVICE-RUNBOOK.md 執行」；手冊 §0（PR #75 `449317b`）記錄 2026-12-01「手機實驗：全部依序跑」。監看方式（電池溫度換算檔、排除 cpu-hw-trip zone）與不等熱態穩定，見 §D 末。
裝置狀態：電源模式＝平衡（cpufreq 上限 policy0 2745600／policy6 2880000 kHz，與 Stage 6.2 B1 相同；ADB 不可用，未讀設定值）；外接散熱開啟；Stable `:1` PID＝25654（starttime 248742975，X1 inode 3129097）；現役 sha256：f8-offload e0640953…5b88、f8-shard 7158e011…2e3d、shard-daemon.sh 8becae04…2c87、shard-run.sh 03a24987…0955、out8/bin/proot-fast8 4a6bc677…7660（結束時核對不變）

## A. 參數與門檻
EK_TRIALS=5               # 每個建置的 tracer SIGKILL 次數（裁決 §5.1 第 7 項：n ≥ 5）
EK_SURVIVORS_MAX=0        # EXITKILL 版每次存活 tracee 數上限
BASE_SURVIVORS_MIN=1      # 紅色對照：基準版每次至少 1 個存活（雲端：sh 父行程＋2 個 sleep＝3 個；舊版只數 sleep 為 2 個）
CELL_TIMEOUT_S=900        # 單格逾時（含建置）；逾時先送 SIGQUIT

## B. 判讀（先寫死）
- **INVALID（程序衛生）**：試驗結束後仍有本 job 建置產生、失去 tracer（`TracerPid=0`）卻帶 seccomp（`Seccomp=2`）的孤兒——它們會空轉吃 CPU（BS-23）。先以 pid 清掉，再開新 attempt。
- **INVALID**：基準版本身沒通過 `fast9_regress`（工具或環境壞了，不是補丁 15 的問題）；或試驗次數不足；或基準版任一次沒有存活者（紅色對照沒紅）。
- **D4 ELIMINATED**：EXITKILL 版沒通過 `fast9_regress`；或任一次有存活者。
- **D4 PASS**：兩版都通過 `fast9_regress`，EXITKILL 版每次 0 存活，基準版每次都有存活。
- PASS 只代表「實驗副本可行」；套用到現役 `out8/` 是另案授權（ADR D4）。
- **重跑**：只限基礎設施 INVALID（逾時、溫度或記憶體中止、雜湊不符），新 attempt、新 job、新 FREEZE；原判決保留。

## C. 檔案雜湊（guard_init 逐一驗證）
INPUT_SHA256=fa1f779729173ad095826b03cb151f013f2dd4d6b57fb48bd1186c5df6139c38  dp-exitkill-run.sh
INPUT_SHA256=1a4f9c24d3bf49099a83eee80887898c2ee14a46c2d62254f3361a6f73df68b5  f8x-guard.sh
INPUT_SHA256=a79746e987493968ec306191942c58f07e20fa69a4bbf1418ccb5a83128da1f5  fast9_regress.c
INPUT_SHA256=49edf2f12d88e53057fc9c5414e76c141ccf5acee88e45aa92d2c6663b9ec4eb  patches/01-proot-fast-bwrap-compat.patch
INPUT_SHA256=d721e7775cfca672f9abdc5f312945f3dac50e3f7330ba5e9ca6d0c4db43eb06  patches/02-proot-fast2-kompat-lean.patch
INPUT_SHA256=10b6802ed699dee69d2b65aaaa295466b83ebeefd136df390c78ff0816a671ae  patches/03-proot-fast5-stat-at-enter.patch
INPUT_SHA256=e9021565c7d35969a05aee832a4f69486d98399f4322966e45c5c52bbd0c365d  patches/04-proot-fast6-statx-at-enter.patch
INPUT_SHA256=64311ab72beb3a4e79ec6942cb0f178ee7c9be387222756af5650c1e5763ebc5  patches/05-proot-fast7-peercred.patch
INPUT_SHA256=3b582e90ff5216802ebb763d0d2bf7ee3d1f8324f5fc8c7184d5e178433c1611  patches/06-proot-fast8-autoshard.patch
INPUT_SHA256=62e09173fbf5993cc30ab072235de989b010e258d9876240e6fec01a0ba422c7  patches/07-proot-fast9-ioctl-bpf.patch
INPUT_SHA256=3c6f0bd91009613de18bd9dda73ec7e465bc3e23bc9a0507ee91d51224e0bd5b  patches/08-proot-fast9-geteventmsg.patch
INPUT_SHA256=7ed757da64a62cf214bd82946dfe0cdc7356e7de3ef90b8dbf4959a06dc9e363  patches/09-proot-fast9-no-close-stop.patch
INPUT_SHA256=7ad407ce608dcc84d5747953ef7d0a3ea99d9cb7734808741246785eac5bca90  patches/09b-terra-claude-host-fix.patch
INPUT_SHA256=8a07c62933faf12533813c47e1d6ccefc1ba069ad60a8539e61a2d1629a9b5bd  patches/09c-netlink-socket-identity.patch
INPUT_SHA256=bdaff1c922183ff7a04397d6c9c5fd609021cc2b72e7cd283c93cfd9deba3483  patches/15-f8x-exitkill.patch

## D. 已知限制
- 實驗副本是在 job 內由原始碼重建，不是現役 `out8/` 的位元組副本；兩者的差異由「基準版也重建」抵銷，比較只在同一次建置的兩版之間。
- 只測 tracer 被 SIGKILL；lmkd 殺整個 Termux 的情境不在本包（那時 tracee 也會被殺）。
- 回歸只用既有的 `fast9_regress`；`claude-desktop` 非 SIGTRAP 冒煙測試不在本包。

## E. 本次執行條件（手機本機會話加註，看到資料前寫入）
- Attempt A2。A1（FREEZE 4c6d9895…dfe5）判 INVALID（基礎設施）：runner 以 Termux clang 編出 Bionic 版 fast9_regress（interpreter /system/bin/linker64），guest 無法執行（兩版回歸皆 rc=127：'No such file or directory'）；A1 的試驗另記為參考：基準每次 3 存活、EXITKILL 每次 0。A2 修正（runner 與 guard 不改）：`proot-src/` 同 A1 由本機 clone（`--no-local`，checkout 7266fb3e…）；launch.sh 把 `<job>/shim` 放在 PATH 最前，`shim/clang`（sha256 80f1b2617055f22027a0180d07843a74857bd7ab575a32e3dd5972f843601419）只在參數含 `fast9_regress.c` 時改為複製 guest 內以 `gcc -O2 -Wall` 預編的 glibc 版 `prebuilt/fast9_regress`（sha256 ab83b83788399a5055608404a18a6ac9c1b82e4b3bbfc597bbec3d2e34dd9cb4，interpreter /lib/ld-linux-aarch64.so.1，與現役資格認定所用的 glibc 建置方式一致），複製前核對雜湊；其餘呼叫（含 PRoot 本身的 make CC=clang）原樣執行 Termux clang。
- 電池溫度：`/sys/class/power_supply/battery/temp` 對 app UID 是 Permission denied。啟動器 `launch.sh`（不在凍結清單內，不改 runner／guard）每秒讀 type＝`battery` 的 thermal zone（m°C），除以 100 寫入 `<job>/bat_dC`，以 `F8X_BATTERY_TEMP` 交給 guard；42 °C 門檻不變。使用者 2026-12-01 選「換算檔監看」。小迴圈中途若結束，guard 會讀到舊值（已知風險）。
- CPU 溫度：本機有 `cpu-hw-trip-0`／`cpu-hw-trip-1` 兩個 zone，恆回報 95000（硬體跳脫門檻，mode=disabled），guard 的 `cpu*` 比對會把它們當溫度而在第一次檢查就中止（DP-CA1A A1，21:13:01）。啟動器把 `/sys/class/thermal` 中符合 guard 比對、但不是 `cpu-hw-trip-*` 的 zone 以符號連結放進 `<job>/thermal/`，以 `F8X_THERMAL_ROOT` 交給 guard；85 °C 門檻與其餘 CPU 感測區（cpu-0-*、cpu-1-*、cpullc-*、cpu_therm）不變。
- 熱態穩定：使用者 2026-12-01 21:0x 指示不等 `stage76_thermal_settle.py` 通過即開跑（外接散熱剛裝上、溫度仍在下降）。執行期仍由 guard 每 2 s 監看。
