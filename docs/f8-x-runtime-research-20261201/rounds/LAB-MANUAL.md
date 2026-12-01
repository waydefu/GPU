# F8-X 雲端實驗室使用手冊（給所有研究代理）

根目錄：`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`

## 機器（標記一律寫 `CLOUD-x86_64-VM`）
- Firecracker VM，Intel Xeon 2.1 GHz，4 vCPU，16 GB RAM，kernel 6.18，Ubuntu 24.04，glibc 2.39，git 2.43.0（與裝置 rootfs 同版），Python 3.13，node 22，gcc 13 / clang，cargo 1.97，hyperfine 1.18，strace，valgrind。
- **沒有**：ARM64、qemu、Android seccomp/SELinux、Termux、Bionic、Adreno、perf 計數器（perf_event_paranoid=2，未裝 perf）。
- ptrace、seccomp（含 USER_NOTIF、RET_TRAP）可用；可 `apt-get install` 一般套件、可 `git clone` 公開 GitHub、可 `cargo install`。

## 已建好的東西
- `$F8X/lab/termux-proot/src/proot`：上游 `termux/proot` `c0b2d09`（與裝置補丁基底相同）x86_64 建置，支援 `-l`（link2symlink）。
- `$F8X/lab/repo`：合成 git repo，8,700 個追蹤檔、582 個目錄、深度 ≤5（模仿裝置上 8.7k 檔 repo 的形狀；內容為小 C 檔）。**唯讀使用**，要改請 `cp -a` 到自己的工作目錄。
- `$F8X/mech/f8x-mechbench`（原始碼 `f8x-mechbench.c`）：單一 path syscall（newfstatat）在各攔截機制下的成本探針：`native`、`sigsys`（RET_TRAP＋IP 放行 trampoline）、`unotify-cont`、`unotify-emul`、`ptrace-sys`、`ptrace-secc`、`ptrace-secc2`、`ptrace-xlat`。`-n` 次數、`-c tracer_cpu,tracee_cpu` 綁核、`-d` 路徑深度；`selftest` 含攔截計數與結果比對（會變紅）。

## 規則
1. **計時實驗必須持鎖**：`flock $F8X/lab/.bench.lock <指令>`。六位研究員共用 4 vCPU，不持鎖的計時結果標 `NOISY`、不得當判決依據。功能測試（不計時）可不持鎖。單次持鎖不超過 5 分鐘。
2. 只在自己的工作目錄寫檔：`$F8X/work/<你的代號>/`。不得修改 `$F8X/lab/repo`、`$F8X/lab/termux-proot`、`$F8X/mech`，也不得修改 `/home/user/GPU` 倉庫（由 Opus 統一收錄）。
3. 每個實驗寫下：完整指令、樣本數、是否持鎖、原始輸出檔路徑、紅色對照（應失敗的案例）與結果。量不到寫 `null`，不是 0。
4. 雲端結果只能回答「機制」與「相對排序」；絕對數字、Android 專屬行為（app seccomp、SELinux、WALT 排程、big/prime 核、熱節流）一律寫成**實機任務包**，不得冒充手機實測。
5. 不使用廣泛 `pkill`／`killall`；要停自己的程序用明確 pid。
6. 記憶體／並行：同時最多跑 1 個重型建置（`flock $F8X/lab/.build.lock`）。
- 2026-12-01 追加：已裝 `aarch64-linux-gnu-gcc`（glibc 交叉編譯，只能做編譯檢查，不能執行；沒有 qemu）。
