# DP-00 能力探針結果（2026-12-01，手機本機執行）

- 依據：`docs/f8-x-runtime-research-20261201/13-DEVICE-RUNBOOK.md`（PR #75 分支 `449317b`；任務包取自 `main` `3ce4fa4`）。
- 授權：使用者在手機本機會話指示「依 13-DEVICE-RUNBOOK.md 執行」；手冊 §0 記錄 2026-12-01「手機實驗：全部依序跑」。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。
- job：`~/f8x-dp00-20261201-A1/`（Termux home）。探針原始碼 = `device-packs/f8x-probe.c`（sha256 見 `inputs.sha256`），Termux clang 21.1.8 編譯，0 警告。

## 判決

**VALID**：紅色對照 `red_seccomp_kill_selftest` 在 `--red`、Termux 原生、PRoot guest 三處都是 `killed`（signal 31）。

## 結果（原生 → guest）

| 探針 | Termux 原生 | PRoot guest |
|---|---|---|
| seccomp RET_TRAP（SIGSYS handler） | ok，handler 執行 | errno ENOSYS，handler 不執行 |
| seccomp RET_ERRNO | ok | ok |
| seccomp USER_NOTIF listener | ok | ok |
| Syscall User Dispatch | EINVAL | EINVAL |
| io_uring_setup | **killed（SIGSYS）** | ENOSYS（PRoot 擋下） |
| userfaultfd（user mode） | ok | ok |
| inotify | ok；`max_user_watches`＝null（讀不到） | ok；4096 |
| fanotify_init | **killed** | ENOSYS |
| sched_setaffinity 逐核 | 8/8 綁定成功 | 8/8 |
| perf_event_open | EACCES（軟、硬體計數器皆是；paranoid 讀不到） | 同 |
| memfd F_SEAL_FUTURE_WRITE | ok | ok |
| RW→RX、RWX | ok | ok |
| MAP_FIXED_NOREPLACE | ok | ok |
| pidfd_getfd | ok | ok |
| process_vm_readv（自身） | ok | ok |
| clone3 | ok | ok |
| Landlock | ENOSYS | ENOSYS |
| rseq | **killed** | ENOSYS |
| faccessat2 | **killed** | ENOSYS |
| openat2 | **killed** | ok（PRoot 模擬） |
| cpufreq／cpuidle sysfs | 可讀 | 可讀 |
| 時鐘解析度 | 1 ns | 1 ns |
| hypervisor 節點 | `/dev/gunyah` present、`/dev/kvm` absent、`/sys/hypervisor/type` present、`/dev/vhost-vsock` present | 同 |

`present` 是探針以 `access(F_OK)` 判定的存在；PRoot guest 直接 `cat /sys/hypervisor/type`、`ls /dev/gunyah` 都是 Permission denied，內容讀不到。依任務包說明，`/dev/gunyah` 的存在與否都不決定 H-O8。

## NOT_RUN

- **ADB `getprop | grep -i -E 'hypervisor|gunyah|virt'`**：`f8-adb-port` 找不到無線偵錯埠（rc 5，無線偵錯關閉或被 Wi-Fi 漫遊關掉），腳本在任何 adb 指令之前就結束，沒有啟動 5038 server。需使用者開無線偵錯後另跑（`dp00-adb.sh`）。

## 附帶發現（影響後續各包）

- `f8x-guard.sh` 預設電池溫度節點 `/sys/class/power_supply/battery/temp`：Termux 原生（`untrusted_app_27`）與 PRoot guest 都是 Permission denied。電池溫度可由 `thermal_zone69`（type `battery`，m°C）讀到。依手冊 §1-3／§3，用 guard 的各包在使用者決定監看方式前不能開跑。
- `native-run.log` 最後的 `bg_rc=1` 來自檢查迴圈最後一個 zone 不是 battery（`[ … ] && echo` 的 rc），不是探針失敗；三個探針 rc 皆 0。

## Stable 與現役

`snap-start.txt`／`snap-end.txt`：Stable `:1` PID 25654（starttime 248742975）、X1 socket inode 3129097，與現役 `f8-offload`、`f8-shard`、`shard-daemon.sh`、`shard-run.sh`、`out8/bin/proot-fast8`（`4a6bc677…`）、`~/.local/bin/git`（`10628139…`）的 sha256 前後一致。
