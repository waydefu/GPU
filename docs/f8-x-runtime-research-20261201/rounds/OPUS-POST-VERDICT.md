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
