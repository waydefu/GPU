# F8-X 雲端：chroot-ng（fake-chroot-ng）ARM64 交叉編譯＋QEMU 部分驗證（2026-12-02，Opus，`CLOUD-x86_64-VM`）

> 在 x86_64 雲端用 `aarch64-linux-gnu-gcc` 交叉編譯，以 `qemu-aarch64-static` 執行，**不是手機實測**。
> - qemu-user 不執行 guest 安裝的 seccomp 過濾器（上游 DESIGN.md「Build & test」節）。所以這裡驗的是載入器、路徑翻譯與 `-R` 改寫層，不是 seccomp `RET_TRAP` 主層。
> - **沒有任何效能意義**。

## 背景
使用者指出三點：
- D1（指令派送）與 fake-chroot-ng（Linux 執行環境的底層 ptrace 成本）互補，不互相取代；
- 上游已在 Android 實機驗證 git HTTPS clone、gcc、Go、cgo、Alpine `apk`；
- App Installer 的安裝程式有研究價值。

上游 `docs/STATUS.md` 開頭的「Verified on-device (Android 15, kernel 5.15, rootless, SELinux, no userns)」列出的正是這些項目。

## 受測版本（`builds.txt`）
| 版本 | commit | 版本字串 |
|---|---|---|
| App Installer 固定版（`domain/installers/chroot_ng.sh` 的 `CHROOT_NG_COMMIT`） | `a41aa92e183adbb7806f269369393f229ccdba52` | 1.1.0 |
| 上游最新（2026-10-30） | `869c42b705e889a487a9503e219fedfab71f4d88` | 1.6.0 |

## 結果
| 項目 | 固定版 | 最新版 |
|---|---|---|
| `make`（交叉編譯） | 成功 | 成功 |
| `--probe`（qemu） | `LIKELY VIABLE`；seccomp 行為 `SET_SECCOMP rejected`（qemu 預期如此） | 同左 |
| 上游 `make test`（qemu，Alpine 3.22.8 aarch64 minirootfs） | 1,128 通過、9 失敗、22 略過 | 1,426 通過、19 失敗、36 略過 |
| DP-FCNG guest 腳本（`-R -u -l`，`method.txt`） | W3 `OUT=249`、W4 `OUT=15070`，與主機直接對 rootfs 計算的值相同；相容性 15 項 rc 0；W2 在 qemu 上 300 s 內跑不完 | 同左 |

## 判讀與限制
- **路徑翻譯在 qemu 上正確**：W3、W4 的內容檢查與主機計算一致，動態連結的 busybox 也一樣。
- **W2 逾時的原因**：300 次 exec 每次都走 chroot-ng 的載入器，加上 qemu 模擬。這不是功能錯誤，也不代表手機速度。
- **上游測試的失敗項目**（`upstream-test-*.FAILS.txt`）集中在「與 kernel 的行為比對」：execve 的執行緒語意、argv 上限、vfork、ptrace 選項、`SO_PEERGROUPS`。
  - 在 x86 主機上，這類比對的「kernel」是 qemu-user 的模擬，所以**推測**多數是 qemu 造成的。
  - **沒有逐項證實。**
  - 手機上可以在 Termux 原生跑 `make test`（上游支援的主機之一）來對照。
- **App Installer 的驗收只 grep `LIKELY VIABLE`**，但 probe 的判定只看核心與 execmem（`src/probe.c` 的 verdict 段）。真機上 seccomp 那一行還必須是 `filter RET_ERRNO WORKS`，probe 自己也這樣提醒。
  - App Installer 的第二步會在 rootfs 實際跑 `/usr/bin/true`：沒有 seccomp 又沒開 `-R` 時，chroot-ng 會拒絕進入 guest，所以整體驗收仍然擋得住。
  - DP-FCNG 的前置檢查兩行都看。

## 未發布
交叉編譯的執行檔、Alpine rootfs 與 tarball 都不發布：執行檔的雜湊見 `builds.txt`，tarball 的來源與雜湊見 `method.txt`。
