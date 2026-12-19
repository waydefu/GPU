# f8-proot-fast

`f8-proot-fast` 是 POCO F8 Ultra（及 POCO F6 Pro）在非 Root Android / Termux + Ubuntu 24.04 ARM64 PRoot 環境下使用的 **日常 PRoot 效能修補與自動追蹤器分流（auto-shard）工具鏈**。

## 專案定位與脈絡

- 原先寄生於 `src/f8-ahb-exa-async/tests/tracer_shard/`（未提交）與 `evidence/session/proot/` 零散 patch 檔；2026-11-26 獨立收斂為此專案倉庫，與 `termux-x11` 顯示研發線分離。
- 目標：消除單一單執行緒 `proot` 追蹤器在 Electron / AI Agent 高頻 syscall 下的排隊停頓，並降低 `stat`/`fstat`/`statx` 與無效 syscall 攔截的 ptrace stop 成本。

## 累積 Patch（基於 Termux `proot 5.1.107.92`，現役部署：`fast9 + 09c`，見根目錄 `HANDOFF.md`）

| 順序 | 檔案 | 版本 | 說明 |
|---|---|---|---|
| 01 | `patches/01-proot-fast-bwrap-compat.patch` | v1 | `PROOT_BWRAP_COMPAT=1` 才開啟 socket／clone 相容攔截 |
| 02 | `patches/02-proot-fast2-kompat-lean.patch` | v2 | `kompat-lean`：停攔無需處理的 syscall（futex/epoll 等），恢復 vDSO；`PROOT_KOMPAT_FULL=1` 可還原 |
| 03 | `patches/03-proot-fast5-stat-at-enter.patch` | v5 | `newfstatat` / `fstat` 於 seccomp enter stop 直接代答，省去 sysexit stop；`PROOT_STAT_AT_ENTER=0` 可關 |
| 04 | `patches/04-proot-fast6-statx-at-enter.patch` | v6 | `statx`（含 `AT_EMPTY_PATH`）於 seccomp enter stop 直接代答 |
| 05 | `patches/05-proot-fast7-peercred.patch` | v7 | 跨追蹤器 `SO_PEERCRED` 映射（讓各分流追蹤器下的程式能連上同 UID 日常 D-Bus） |
| 06 | `patches/06-proot-fast8-autoshard.patch` | v8 | `PROOT_F8_AUTOSHARD=1`：Electron/Chromium（同目錄含 `v8_context_snapshot.bin`）與終端機 `execve` 自動改寫為 `f8-shard --auto=...` |
| 07 | `patches/07-proot-fast9-ioctl-bpf.patch` | v9 | seccomp BPF 放行無需改寫的常見 `ioctl`（減少不必要 ptrace stop） |
| 08 | `patches/08-proot-fast9-geteventmsg.patch` | v9 | 優化 `PTRACE_GETEVENTMSG` 讀取路徑，降低 fork/clone/execve 事件停頓 |
| 09 | `patches/09-proot-fast9-no-close-stop.patch` | v9 | `close` syscall 僅於必要時觸發 stop，減少高頻關閉 fd 的 ptrace 往返 |
| 09b | `patches/09b-terra-claude-host-fix.patch` | v8/v9 | 針對 `shared-memory-region` memfd 回報 `ENOSYS`（觸發 Chromium 安全具名檔備援），並限縮 `/proc/self/fd` dup 相容例外至常規 stdio 與 `fcntl(F_DUPFD_CLOEXEC)` |
| 09c | `patches/09c-netlink-socket-identity.patch` | v9（11-27 起現役） | socket FD 重用後核對 inode，避免把新 socket 誤判為舊 netlink。 |

> **未採納項目備註**：`fast10`（patches `10`–`11`）、`hybrid/`（橋接原型）與 Mesa 27 經評估後**未採納**進入 `main`。

> **另一條實驗線（2026-12-01；P1 只給 Claude 的 git 用，15:08 上線）**：`patches/10`–`14-f8-fastpath-*.patch` 與 [`fastpath/`](fastpath/README.md) 是「熱路徑去 ptrace」快速通道（`proot-fp` ＋ LD_PRELOAD `libf8fp.so`），與上面的 `fast10` 無關；不影響現役 `out8/`。P1：Claude Desktop／Claude Code 自己跑的唯讀 git 經 `shard/f8-git` 改到 `proot-fp` tracer、只對那個 git 預載函式庫（見下表 `shard/f8-git` 與 fast-path 安裝兩列）；其他程式仍走 `out8/`。結果見 `evidence/session/proot/PTRACE-HOTPATH-STEP1-20261201.md`、`PTRACE-HOTPATH-STEP1C-20261201.md`、`FASTPATH-P1-LIVE-20261201.md`。

> **現役是 `fast9+09c`**（11-27 部署，`proot-fast8` SHA256 `4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660`）。下表的 proot 三列與引言是 11-26 `fast9 + 09b` 的部署快照；工具列的日期各自標明。

## 目錄與部署對照（proot 列為 2026-11-26 `fast9 + 09b` 快照）

> **11-26 快照（`LIVE_REDEPLOY_AND_VERIFY_PASS`，22:28）**：`patches/01..09 + 09b` 已完成原子部署至 `out8/`（`5.1.107.92-fast9`，`shared-memory-region` PRESENT、`PROOT_SYSCALL_STATS` ABSENT），通過部署閘門、`fast9_regress` 4/4、`test_terra_proc_fd_reopen` 7/7 與全部實機桌面／GPU 應用驗收（含 live `f8-shard` 啟動之 `claude-desktop` 與 `org.freedesktop.secrets`）。

| 本倉庫路徑 | 裝置現役部署路徑 | SHA256 / 狀態（2026-11-26 核對） |
|---|---|---|
| `patches/01..09 + 09b` | `~/build/proot-fast/out8/bin/proot-fast8`（`5.1.107.92-fast9`） | `2524856b351a740021c189a32bbf94c7393af51e5ef4f6dcb304833c8e313af3`（11-26 當時 live） |
| `patches/01..09 + 09b`（loader） | `~/build/proot-fast/out8/libexec/loader` | `eab6b2135421a2e0268832cf171d877146a9e816d7b060ce425e5017d65f08a6` |
| `patches/01..09 + 09b`（loader32） | `~/build/proot-fast/out8/libexec/loader32` | `91381891fa2627a4573705a754eced936b3ba1159c9f6d041b6472f26189f46a` |
| `build/build8.sh` | `~/build/proot-fast/build8.sh` | — |
| `build/wrapper/proot-fast8` | `~/build/proot-fast/out8/auto/proot-fast8` | `f1c211fd6571d29bd4cde93a2f13a49b0463c2e5b1e288e5f1dd27c27183e552` |
| `shard/f8-shard` | `/usr/local/bin/f8-shard`（PRoot 內） | `7158e011aa07db1c4b5031dd64b3e2529e6aace3c99445768bda830d96fa2e3d` |
| `shard/shard-daemon.sh` | `~/build/proot-fast/shard2/shard-daemon.sh` | `8becae04d2d1e58b544727741f87b6af8fd7d72a230d56dd138ab63af9bd2c87` |
| `shard/shard-run.sh` | `~/build/proot-fast/shard2/shard-run.sh` | `03a249873b4e29a04546d78ab96fbb1a4b4f04330f104c168dcbc9d490a35955` |
| `shard/apply-v8-*.sh` | `~/build/proot-fast/shard2/` | 部署與 fix1/fix2 套用腳本 |
| `shard/f8-offload` | `/root/.local/bin/f8-offload`（PRoot 內；`~/.claude/settings.json` `env.CLAUDE_CODE_SHELL_PREFIX`） | `1df06f3e6e9a45d637a2efce020b9cc4b5572d43c48bc1a46a123b9b82ba561c`（2026-11-30 審查修正 `fc41cf1`：stdout／stderr 同檔保序、還原 INT／QUIT／HUP、啟動競態；前版 `c5759581…`）；每條 Claude Code Bash 指令經 `f8-shard` 在獨立 tracer 執行，傳回 stdout／stderr／exit code，f8-shard 拒絕時原地執行；`F8_NO_OFFLOAD=1` 單次略過。測試 `tests/test_f8_offload.sh`（19 項；rc 突變版 FAIL，前版在 T15／T16 FAIL）。本地來源 `src/f8-proot-fast` 分支 `feat/f8-offload-20261130`（`fc41cf1`） |
| `shard/f8-git` | `/root/.local/bin/git`（PRoot 內，PATH 最前面） | `10628139e05783bbfe1d09668618f8dde79c61446cf0a875bba0d9ad293214ee`（2026-12-01 P1；前版 `e7c51672…` 留在 `/root/.local/bin/git.pre-fp-20261201`）；只攔父程序是 Claude Desktop／Claude Code CLI 的 git：訊息改英文（兩者比對英文 "not a git repository"），status／diff／ls-files／log 等唯讀走樹指令經 `f8-offload` 到獨立 tracer；其他呼叫者與會讀 stdin 的指令原地跑 `/usr/bin/git`；`F8_NO_OFFLOAD=1` 單次略過，`rm ~/.local/bin/git` 回退。**P1 快速通道**：`/root/.config/f8fp/enabled` 指向 `~/build/proot-fast/out*` 下的安裝目錄、且沒有 `disabled` 時，該 git 改由 `proot-fp`（`F8_SHARD_PROOT`）執行並預載 `libf8fp.so`（tracer 的 rootfs／bind 從現役 tracer 的 argv／environ 讀，看不懂就走舊路）；新 tracer 不是 proot-fp 時自動寫 `disabled`；約 1/50 次背景抽驗「舊／快／舊」，兩次舊結果相同而快的不同就寫 `disabled`。關閉：`touch /root/.config/f8fp/disabled`（Termux 側也可）。測試 `tests/test_f8_git.sh`（12 項，舊路徑）與 `tests/test_f8_git_fp.sh`（19 項，快速通道；5 個突變版各 1–3 項 FAIL）、`fastpath/p1/e2e.sh`（真實 f8-offload＋f8-shard＋proot-fp＋git）。本地來源 `src/f8-proot-fast-fastpath` 分支 `feat/fastpath-20261201`（`02b026e`） |
| `fastpath/`（P1 安裝） | `~/build/proot-fast/outfp-20261201-9e8e24e3/`（唯讀；`bin/proot-fp`、`libexec/loader`、`libexec/loader32`、`lib/libf8fp.so`、`SHA256SUMS`） | `proot-fp` `5dfa0716…`、loader `4de42dbd…`、loader32 `91381891…`（同 out8）、`libf8fp.so` `9e8e24e3…`；只有 `shard/f8-git` 用。任何 proot-fp tracer 還活著時不能刪（每次 execve 都讀 loader） |
| `deploy/` | — | `deploy-proot-candidate.sh`（含 `09b`、`shared-memory-region` 檢查、fail-closed `fast9_regress` 與 `claude-desktop` non-SIGTRAP 閘門）與 `rollback-to-fast8.sh` |
| `scripts/` | — | `android-host-audit-readonly.sh`（唯讀 Android 主機稽核腳本） |
| `scripts/termux-bg-run` | `/usr/local/bin/termux-bg-run`（PRoot 內） | `c415f189df9092240242bfed725862cf911632d71af0c87cd9299119de7f8391`（2026-12-19 修正：逾時時 log 尾端遺失或截斷、log 不可寫仍回報成功、空的 `TERMUX_BG_RUN_MAX_LOG_MB` 當掉；前版 `302cb1c3…`、`738226b3…`）；缺 `ANDROID_ART_ROOT`／`BOOTCLASSPATH` 等 7 個變數時 exit `4`（Termux `am` 會靜默 exit 0 不送 intent）；自動擷取的 log 上限 64 MiB（`--max-log-mb`／`TERMUX_BG_RUN_MAX_LOG_MB`，`0`＝不限），讀尾端最多 256 KiB；逾時後對該程序群組補送 SIGKILL，清掉不理 SIGTERM 的子程序（自己 `setsid` 的不在內）；腳本在背景執行，stdin 是 `/dev/null`；帶 `--rc-file` 時不經包裝，log 上限與補殺都不適用 |
| `scripts/restart-desktop.py` | 單次實測腳本（11-27 fast9+09c 換版） | PID／身分／SHA256 為該次專用；修正後只從呼叫端帶入上述 7 個變數（允許清單，不繼承其餘環境），並在 SIGTERM 舊桌面前檢查 |
| `scripts/restart-stable-desktop.py` | `~/build/proot-fast/tools/restart-stable-desktop.py` | `72f879c770df7859307ef843e1bdeade0e1e7a0d71fc9ae924adfa2341e911ef`；可重複使用的 Stable XFCE 重啟（現場偵測 pid，`--dry-run` 不送訊號，`--apply` 需 `--confirm-stable-restart`），實跑步驟與驗收見 [`STABLE-RESTART-APPLY-20261127.md`](../../evidence/session/proot/STABLE-RESTART-APPLY-20261127.md) |
| `scripts/restart-stable-desktop.{dryrun,apply}.sh` | 同上 `tools/` | `3eb19e0d…`／`102e6a72…`；固定模式的包裝（`termux-bg-run` 不能帶參數） |
| `tests/` | — | `test_restart_stable_desktop.py`（非破壞性：不送訊號、不啟動桌面；5 個突變對照皆 FAIL）、裁判單元測試、`fast9_regress.c`、mutation check、daemon fix3/fix4 離線回歸測試、`test_termux_bg_run.py`（裝置上經 TermuxService 跑 7 項行為；可帶路徑測別的副本，前版 `302cb1c3…` 有 3 項 FAIL）、`test_android_env_guard.py`（裝置上執行的非破壞性測試：不觸發 TermuxService、不重啟 Stable 桌面，並比對 Stable 身分前後不變） |

## 常用環境開關與回退方式

- **單次略過自動分流**：執行程式前設 `F8_NO_SHARD=1`。
- **停用 enter-time stat 代答**：設 `PROOT_STAT_AT_ENTER=0`。
- **切回原版 proot**：在 Termux 建立 `~/.f8-proot-stock`（或使用「F8 設定」小工具）後重開桌面。
- **一鍵回退至已驗證 `fast8` 備份**：最新 `fast8` 備份位於 `/data/data/com.termux/files/home/build/proot-fast/backups/out8-fast8-20261126-222816`（前次備份 `out8-fast8-20261126-205447` 亦完整保留），可使用 `deploy/rollback-to-fast8.sh`（先 `--dry-run` 驗證，再 `--apply --confirm-live` 還原）。上一版 `fast9+09b` 的備份路徑見根目錄 `HANDOFF.md`。

## 離線測試

- `tests/daemon/test_daemon_wipe.sh <fixture-dir>`：用支援 `F8_SHARD_BASE` 的 `old/`、`new/` fixture 測試清空暫存後的 daemon 行為。每次建立獨立狀態目錄。只有所有檢查與清理完成才輸出 `DAEMON_FIX3_TEST_PASS` 並回傳 0。
- `tests/daemon/test_daemon_inherit.sh`：驗證 `shard-daemon.sh` fix 4（`3>&- 9>&-`）使分流子樹不繼承 lock/fifo fd（`PASS T7`）。
- `tests/test_shard_judge.py`、`tests/test_autoshard_judge.py`：分流／自動分流裁判單元測試。`test_shard_judge.py` 需要 `xfce_v6_judge.py`（副本在 `evidence/session/xfce-v6/tools-*/`，本目錄未收，CI 不跑這支）。
- `python3 tests/test_deploy.py`：離線驗證部署失敗回復、fast8 備份選擇與 Claude 啟動檢查。
- `tests/fast9_regress.c`：`proot-fast9` 回歸探針（ioctl BPF / GETEVENTMSG / no-close-stop（含 netlink FD 重用與 Unix socket 收發），以及 `09b` `shared-memory-region` `ENOSYS`、`/proc/self/fd` `O_RDONLY|O_CLOEXEC` + `O_PATH` 與 `/dev/fd/1` `FD_CLOEXEC` 驗證）。
