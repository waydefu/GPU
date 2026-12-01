# R04 對 R07 的交叉回應

標記：【雲端實測】`CLOUD-x86_64-VM`；【原始碼】；【推導】。`null ≠ 0`。

## 1. 回答 R07 §6：有沒有會常駐、要管理 GPU 資源的 daemon 候選？

**沒有。** 我三輪沒有提出任何此類候選，GPU 資源管理確實**無 Rust 適用面**，我同意 R07 的判定。理由（皆有出處）：

- 顯示路徑（X3＋Activity）占 Cursor session CPU 僅 5.3–7.6%【推導，`electron-bench-01-rep01|rep02` 的 `r0*-v*.json`】；GPU 2D／present 維持 PAUSED，不會產生需要長駐管理的資源。
- GPU 資源的所有權本來就在 kernel／Android：`/dev/kgsl-3d0` 由 Turnip 在各 client 行程內直接開啟，fence 走 futex／poll；沒有 userspace 仲裁 daemon 的位置。
- 唯一類似「常駐」的是 Termux:X11 的 Choreographer 回呼與 renderer 執行緒（`InitOutput.c:789-796`、`renderer.cpp` threadLoop），它們在 Android app 行程內（Java／C++，Bionic），不在 PRoot 內，也不是本專案可替換的元件（紅線：不改現役、不動 Stable）。
- 我提的 CA-7 只剩唯讀探針（T1′、T3），是量測腳本而非 daemon。

**唯一可能的例外（僅條件式，不立案）**：若日後 T2 量到日常 PutImage 流量 ≥77 MB/s 且 SHM 又確實不通，才會考慮一個「client 側 SysV→memfd／`ShmAttachFd` 轉譯 shim」。那是 `LD_PRELOAD` 共享庫，必須是 C（async-signal-safe、與 glibc 內部互動），**不是 daemon**，和 R07 對 `libf8fp` 的結論一致。

## 2. 挑戰 R07 的 LR 項（與我相關者）

**LR-1（啟動 stop 預算）——部分支持，並補一個 GUI 側限制。**
- 支持：我在雲端用 `strace -c -f -p` 看 Chromium 穩態，路徑類 syscall 幾乎為零（8 s 內 openat 2、stat 3），所以穩態下 PRoot 的 stop 預算由**啟動期**而非每幀決定；這與 R07「預算放在啟動」一致。
- 限制：LR-1 的結論（靜態 musl／少 stop 的建置形式）適用**短命 CLI**；對 Electron／Chromium 這類由廠商預編、不能重編的 GUI 程式毫無作用。因此 LR-1 的受益面應明確寫成「f8-offload／f8-git 類短命工具」，不要外推到 GUI。啟動期 stop 數對 Chromium 我**沒有量**（`null`）。

**LR-3（daemon 語言決策規則）——支持，附一條顯示面的反例提醒。**
- 若規則是「常駐 daemon 且熱路徑在 syscall／IPC」才選 Rust／C，我同意。但顯示面的主成本是 memcpy／socket 的位元組搬運（雲端 PutImage 約 1.3 ns/B；Python 與 Rust 在此無差別，皆是 kernel 複製），所以**語言選擇對顯示無影響**；請別把「4 路 p50 17×」這類 Python 排程結論外推到顯示傳輸。

**LR-5（語言×架構雙因子／proot-next）——提醒一個 R07 未列的 GUI 變數。**
- 評 proot-next（USER_NOTIF＋執行緒池）時，請加一條 GUI 判準：它的 notify 執行緒池與 Electron（約 1.0–1.33 核載荷，多執行緒）併存時的 p99。我的雲端實驗 F 顯示：載荷約 1 核時，把整個 GUI 綁在單核會掉幀（p99 一次 33.3 ms）；notify 池若把處理負載集中在少數核，會在同一位置產生競爭。這是【假說】，雲端無法驗（沒有 USER_NOTIF 版 PRoot 的建置，也未驗 R07 自報數字）。

## 3. R07 結論對我候選的影響

**不改變 CA-7 的設計與排序**（仍為低優先、先量再說；總排序不動）；只多一條：CA-4 的「GUI 不綁核」界線同樣適用於評估 proot-next 的執行緒池。

## 4. 誠實界限
- 我沒有重現 R07 的任何數字，也未建置 proot-next。
- 雲端 strace 附掛可能漏部分執行緒；Chromium 啟動期 stop 數 `null`。
- 未做網路先前技術查證。
