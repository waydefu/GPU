# Opus 首席研究員 第一輪發現（2026-12-01）

> 全部為 `CLOUD-x86_64-VM`（Firecracker VM，Xeon 2.1 GHz，4 vCPU，kernel 6.18）或原始碼閱讀；**沒有任何手機實測**。原始腳本與輸出在研究工作區 `work/OPUS/`，收錄時另存 `evidence/session/f8-x/`。第二輪會把本檔交給所有研究員攻擊，Opus 的結論不享有豁免。

## O1　PRoot 每 stop 成本的主導項是「跨 CPU 會合」，同核配置可砍掉大半（`X01`／`X07`）

**機制探針**（`f8x-mechbench`，newfstatat，40,000 次，持量測鎖，中位數 µs；`o2-mechbench.txt`）：

| 機制 | 未綁 | 同 CPU | 跨 CPU |
|---|---|---|---|
| ptrace＋seccomp 單 stop | 27.9 | 3.7 | 27.4 |
| ptrace＋seccomp 進出兩 stop | 53.6 | 6.3 | 53.1 |
| 模擬 PRoot 翻譯 | 83.8 | 18.3 | 81.8 |
| USER_NOTIF＋CONTINUE | 31.4 | 5.2 | 28.7 |

**真實上游 PRoot**（`c0b2d09`，8.7k 檔 `git status`，n=12，持鎖；`o1-placement.json`）：未綁 643 ms → 全部在 cpu0 304 ms（CPU 時間 714 → 297 ms）；tracer cpu0／git cpu1 固定跨核 617 ms；git 可用 {0,1} 605 ms。

**第一性原理**：ptrace 是同步會合，同一 syscall 上 tracer 與 tracee 不會同時執行；分到兩顆 CPU 對單一 tracee 沒有平行收益，卻在每個 stop 付兩次跨 CPU 喚醒。

**與前人的關係**：前輪審查注意到「同核與未綁核的 USER_NOTIF 排序不同」，但把它當成「微測不能代表日用」的量測干擾，並建議「不固定大核」（`docs/F8-WORKSTATION-ARCHITECTURE-REVIEW-20261127.md:64,78`）。本研究把同一現象當成**架構槓桿**。先前技術：gVisor 維護者曾非正式提到 ptrace 平台的「CPU binding」可能帶來約 2× 改善（gvisor-users 郵件列表）；所以**概念不是原創**，在 Android PRoot 上的量測與配置策略是本研究的新應用（查證不完整，不宣稱首創）。

**已知弱點（請攻擊）**：VM 的跨 vCPU 喚醒比手機裸機貴得多，幅度可能嚴重高估；綁單核會犧牲多執行緒 tracee 的計算平行；裝置上的 `/foreground` cpuset、WALT 與熱節流可能改變結論；裝置先前「自旋無效」的結果與本模型的關係只是推論。實機驗證見 DP-01。

## O2　單一 tracer 下 tracee 的「平行」主要是攤薄喚醒，不是平行工作

未綁核時關閉 git `core.preloadIndex`（平行 lstat 執行緒）：643 → 944 ms；全部同核時無差異（304 vs 293 ms）。推論：多個 tracee 同時停下時，tracer 一次醒來可以連續處理，攤薄了喚醒成本；同核時沒有喚醒可攤。這說明現役「把 git 的平行執行緒丟給同一條 tracer」的收益來源和直覺不同。

## O3　`.l2s` 的大宗來源是 git 預設的 `core.createObject=link`

`proot -l` 下 git add＋commit 300 檔：預設產生 604 個 `.l2s` 相關 symlink；`core.createObject=rename` 為 0；兩者 `git fsck --strict` 皆乾淨（`lab/t3`）。R01 在第一輪也得到相同結論並量了時間（約 1.6×）與原生紅色對照；但 Opus 的檔案當時放在共用 `lab/` 目錄，R01 報告雖未引用，仍不能算完全獨立的重現。

## O4　PRoot 會吞掉 tracee 自己的 seccomp SIGSYS（根因）

DP-00 探針在雲端 PRoot 內：`SECCOMP_RET_TRAP` 的 handler 不執行（原生正常），與裝置 Step 1 的觀察一致。原始碼：`src/tracee/event.c` 的 `case SIGSYS:` 只要 `si_code == SYS_SECCOMP` 就交給 `handle_seccomp_event()`，把**所有** seccomp 造成的 SIGSYS 都當成 Android 外層 filter 擋下 PRoot 改寫過的 syscall 來處理，無法分辨 tracee 自己裝的 filter。影響：任何在 PRoot 內自行使用 RET_TRAP 的程式（Chromium sandbox、in-process SIGSYS 翻譯方案）都不能正常運作。

## O5　「自送訊號 handler 在 PRoot 下不執行」在上游 x86_64 PRoot 不重現

`raise`／`kill(getpid())`／`tgkill` 三種方式在原生、`proot`、`proot -l -0` 下 handler 都正確執行（`work/OPUS/selfsig.c`）。所以裝置上的現象若屬實，範圍縮小到 arm64 或 fast8 以後的補丁；列入實機任務。（第一版測試程式因變數未宣告 `volatile` 產生錯誤結果，已修正並保留紀錄。）

## O6　fsmonitor 的上限（null hook）

PRoot 下 `git status`：465.7 → 28.3 ms（null hook，只代表上限，紅色對照證明它會漏報）。R05 已用真正的原生 inotify daemon 量到 32.6 ms 且正確性全過，O6 只作為上限交叉核對。原跑 6 格中 2 格因中斷而 NOT_RUN。

## Opus 的流程失誤留痕

- 一組 mechbench 沒有在量測鎖內執行（`flock` 誤放在迴圈之後），整組標 `NOISY` 並保留為 `o2-mechbench-NOISY-unlocked.txt`，已持鎖重跑。
- 第一版 mechbench 的 USER_NOTIF 監聽迴圈少算了一次 `stat()`，造成卡住；修正為輪詢＋完成旗標。
