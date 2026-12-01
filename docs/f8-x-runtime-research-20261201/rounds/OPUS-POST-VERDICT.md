# Opus 裁決後紀錄：O9 更正、Claude 的 git 設定層、任務包撰寫中的發現（2026-12-01）

> 全部 `CLOUD-x86_64-VM`。原始檔：[`evidence/.../OPUS-POST/`](../../../evidence/session/f8-x/cloud-lab-20261201/OPUS-POST/README.md)。本檔不改變 Fable 裁決；只更正 Opus 自己的錯誤，並記錄撰寫實機任務包時發現的問題。

## P1　O9 的「daemon 停止」對照無效（Opus 錯誤，更正）

撰寫 ET-11 探針時，在容器內看到一個從 08:40 起常駐的 `git fsmonitor--daemon`，是 O9 實驗留下的。重現（`o9-respawn.txt`）：`core.fsmonitor=true` 時，`fsmonitor--daemon stop` 之後的下一次 `git status` **自動重啟 daemon**，並在 `.git` 留下 `fsmonitor--daemon.ipc` 與 cookie 目錄；拿掉設定後不會重啟（紅色對照）。

- **更正**：[`OPUS-ROUND3.md`](OPUS-ROUND3.md) O9 寫「daemon 停止後 `core.fsmonitor=true` 仍在，git 自動退回完整掃描且結果正確」不成立：那一步其實是 daemon 被重啟後的結果。O9 的正確性證據因此再降一級（計時仍可引用；正確性的對照組不存在）。
- **流程失誤**：O9 腳本結束後留下常駐 daemon 約 80 分鐘，未被察覺；已以 `fsmonitor--daemon stop` 正式停止並拿掉設定。
- **對裁決的影響（強化，不改變）**：內建 fsmonitor 一旦啟用，**任何** `git status`（包括 Claude 的）都會靜默起常駐程式並寫 `.git`。這加強了裁決 §3 第 3 題「系統與代理不得自動啟用、只允許使用者自行 opt-in」，也是 Haiku H3R2「`.git` 內 socket／cookie」的更強版本：問題不只是停止後殘留，而是停止本身不持久。

## P2　Claude Code 的 git 呼叫讀哪些設定層（雲端觀察，ET-11 探針試跑）

`dp-gitcfg-probe.py` 在本容器（Claude Code 2.1.333）觀察 60 秒，抓到 4 個 Claude 直接衍生的 git 呼叫：

| 子命令 | `GIT_CONFIG_NOSYSTEM` | `GIT_OPTIONAL_LOCKS` | 私有 `GIT_CONFIG_GLOBAL` |
|---|---|---|---|
| `status` | 1 | 1 | 有 |
| `update-index` | 1 | 0 | 有 |
| `status` | 未設 | 未設 | 無 |
| `config` | 未設 | 未設 | 無 |

另外，Bash 工具執行的指令（代理實際做 `git add`／`commit` 的地方）**沒有** `GIT_CONFIG_NOSYSTEM`。

判讀（雲端，未驗證於裝置）：放在 guest `/etc/gitconfig` 的 `core.createObject=rename` 會作用到**寫物件**的路徑（Bash 工具的 add／commit），而部分唯讀的內部呼叫讀不到 system 層——對 D2 而言無害，因為它們不建立物件。這與 O7 的靜態觀察一致，但裝置上的 Claude 版本與包裝（`f8-git`、`f8-offload`）可能不同，**仍須 ET-11 在裝置上確認**。

## P3　雲端 CA-3 計數方法搬到裝置會失效

R05 的雲端腳本在 **repo 目錄內** 計 `.l2s`（上游 PRoot 預設把 `.l2s` 放在原檔旁）。裝置經 proot-distro 設 `PROOT_L2S_DIR`，`.l2s` 在獨立目錄，照搬會讓 link 與 rename 都數到 0，紅色對照失效。這是 Fable §2.4「遷移器對不上裝置形狀」的同一個根源。`dp-ca3-run.sh` 改為計 job 私有 L2S 目錄的前後差值，並把「link 次必須產生 `.l2s`」設為陽性對照（否則整包 INVALID）。

## P4　共用守護函式庫（回應 Haiku H2S4-10、-11、-13）

`device-packs/f8x-guard.sh`：執行期（不只格與格之間）的溫度與記憶體監看、EXIT trap、每格逾時（先送 SIGQUIT，依 O10 PRoot 會清自己的 tracee）、只訊號自己登記且啟動時間相符的 pid（防 pid 重用）、門檻由 FREEZE 讀取、runner 與輔助檔的雜湊釘在外部記錄雜湊的 FREEZE 內。新的任務包（DP-CA3、之後的 P-CA1）與 R03 的 DP-01 修訂版都改用它。

## P5　孤兒 tracee 空轉在雲端重現 16／16；O10 的降級是錯的（Opus 錯誤，更正）

R01 回報 S2b 的安靜時段重跑等不到 loadavg < 1.5（實測 15.6、16.0）。追查發現負載來自 Opus 自己的測試留下的 16 個孤兒 tracee：O10 第一次嘗試（08:43）1 個、O10 重複實驗 KILL 臂（09:28）5 個、EXITKILL 基準版測試（10:27–10:32）10 個。全部 `TracerPid=0`、`Seccomp=2`、狀態 R，各吃約 0.25–1 顆核（[`orphan-spin-evidence.txt`](../../../evidence/session/f8-x/cloud-lab-20261201b/OPUS/orphan-spin-evidence.txt)：每個 pid 的完整指令列、啟動時間、每秒 CPU tick），10:39 UTC 核對啟動時間後以明確 pid 結束。

- **更正**：O10 原把「孤兒空轉吃滿 CPU」降為「未重現的單次觀察」，理由是 n=5 重做時沒偵測到空轉；但那個偵測腳本比對引數而非 pid（已列工具錯誤），偵測本身失效。實際上 KILL 臂的 5 個存活者都在空轉，從 09:28 一直到被發現。
- **對裁決的影響（強化 D4，不改變架構選擇）**：Fable §2.8 推論「存活者的 syscall 會失敗，本來就不是可用的程序」；現在多了一個代價：它們不會自己結束，而是持續吃 CPU。在手機上就是耗電與發熱。新增盲點 BS-23。
- **流程失誤**：Opus 只清掉帶標記的 `sleep`，沒清父行程；任務包 `dp-exitkill-run.sh` 的試驗迴圈有同樣的漏洞，下一版須把整個試驗的程序樹（以 job 私有標記辨識）都結束並在結束前檢查孤兒。
- 這批孤兒是 R01 S1 計時 NOISY 與 S2b 重跑 NOT_RUN 的主因。

## P6　H3S2-1 的實際後果是「靜默成功」，不是「廣播訊號」（Opus 推論更正）

Opus 依程式碼推論 fork 失敗時客戶端斷線會走到 `kill(-1, SIGQUIT)`。R01 以編譯期故障注入實測修正前邏輯：client 收到 `rc 0`、命令 0 次執行（`waitpid(-1)` 在沒有子行程時回 −1，恰與 `ch=-1` 相等，被當成子行程已結束）；kill 路徑在觀察中沒有走到。兩者是同一個缺陷，實測後果更隱蔽。修正版 `f8d3` 回 `rc 125` 並以守衛拒絕對 −1／0／1 送訊號（[`cloud-lab-20261201b/S2b/`](../../../evidence/session/f8-x/cloud-lab-20261201b/S2b/s2b-report.md)）。
