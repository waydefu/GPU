# f8d7 手機建置與檢查（2026-12-02，手機本機）

- 依據：`15-HANDOFF-PHONE-20261202.md` 步驟 1（main `d20f438`，見 `source-commit.txt`；crate 雜湊見 `source.sha256`，`fuzz/` 未複製，手機不需要）。
- 授權：使用者在本會話同意步驟 1，並同意在 Termux 原生安裝 `rust`（見下方「工具鏈」）。**只建置與測試，沒有啟動 daemon，沒有任何部署。**
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。以 `launch.template.sh` v3 包一層，再 `termux-bg-run`（runner 的 `SigBlk=0000000080000000`，bit 12 已清）。

## 判讀

| 閘門 | 項目 | 結果 |
|---|---|---|
| G0 | 工具鏈 | `rustc 1.100.1`、`cargo 1.100.1`，host `aarch64-linux-android`，LLVM 21.1.8（≥ `rust-version` 1.77）。`cargo fetch --locked` 下載 `libc v0.2.191`，`Cargo.lock` 未變 |
| G6 | `build-f8d7.sh` | **7／7 PASS**，0 個 warning；`f8d7` sha256 `acd21d1e…3bf2a`（`f8d7.bin.hardening.txt`） |
| — | `cargo test --release --locked` | **9 passed、0 failed**（含 `ident::tests::anchored` 等身分閘對抗輸入） |
| G2 | 佈局 | `cargo test layout` 與 `clang -O0 layout.c` 的 `LAYOUT-BEGIN`～`LAYOUT-END` 都是 60 行，**逐行相同**；應紅對照 `-DLAYOUT_RED` **不同**（`layout-red-vs-c.diff`） |

雲端只比過 x86_64；這是 aarch64-android（Bionic）上的第一次比對。

## 允許清單

`/data/data/com.termux/files/home/build/proot-fast/out8/bin/proot-fast8`：由 Claude Bash 工具讀 `readlink /proc/$(sed -n 's/^TracerPid:\s*//p' /proc/self/status)/exe` 取得（用 `sed`，不用 `grep`），在 Termux 原生以 `readlink -f` 確認為正規路徑，sha256 前 16 碼 `4a6bc67723d95177`（現役 fast9+09c）。

**這支 `f8d7` 的允許清單是現役 tracer，不能直接用於 DP-CA1B。** 步驟 2 要求允許清單是 job 內的 `out8/bin/proot-fast8`，runner 會核對 `hardening.txt` 的 `allowlist:` 行，所以步驟 2 要以 job 路徑重建一次（同一份原始碼與工具鏈）。

## 工具鏈（交接檔的事實修正）

交接檔寫「手機有 Rust」。實際上手機原本只有 PRoot Ubuntu 裡的 rustup（`aarch64-unknown-linux-gnu`，glibc），而 `f8d7` 和 `f8d4` 一樣是在 Termux 原生執行的 daemon，需要 Android（Bionic）目標。使用者選擇在 Termux 原生安裝套件 `rust`：只新增 `rust`、`rust-std-aarch64-linux-android` 兩個套件，0 個升級、0 個移除（`apt-install.log`），`clang` 仍是 21.1.8。

## 工具出錯留痕

- 第一次執行（`launch.attempt1-timeout300.out`、`apt-install.attempt1-timeout300.log`）：`termux-bg-run` 預設 300 秒逾時，下載 `rust` 128 MB 途中被 `timeout` 結束，還沒進入 dpkg；之後 `dpkg` 的 `updates/` 是空的，套件狀態沒有受影響。第二次加 `--timeout 3600` 重跑。
- 第二次的 `apt-get update` 回傳 100（連鏡像站 `connect (13: Permission denied)`，`apt-update.log`），但 `apt-get install` 用第一次更新的套件清單完成、rc 0。

## 現役與 Stable

`snap-start.txt` 與 `snap-end.txt` 相同：Stable `:1` PID 25654、starttime 248742975、X1 inode 3129097，6 個現役檔案雜湊與 2026-12-01 基線一致。沒有 kill 任何程序。
