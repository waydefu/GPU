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

## P7　任務包重建的「fast9+09c」不是現役那一份原始碼（手機首輪後發現）

> **已撤回（2026-12-01，見 P10）**：現役 zip 本來就含 `6c8b9ad`。以下原文保留。

追查手機 DP-CA1B 的 SIGPIPE 差異時發現：上游 termux/proot 的 `6c8b9ad`（2026-07-28，"tracee: don't leak an ignored SIGPIPE into the guest"）已經在 git 標籤 `v5.1.107.88` 以後的每個標籤裡，**包括 `v5.1.107.92`**。但現役 fast9+09c 是由 termux-packages 的 `proot-5.1.107.92.zip`（`deploy-proot-candidate.sh` 的 `BASE_ZIP`）加補丁 01–09c 建出來的，手機上的 guest 會繼承被忽略的 SIGPIPE，表示那份 zip 沒有 `6c8b9ad`。版本號相同，內容不同。

- **影響**：`dp-exitkill-run.sh` v1／v2 用 git 標籤重建，所以手機首輪 `D4 PASS` 的「基準版」已含 `6c8b9ad` 等現役沒有的提交。D4 的結論（同一來源加不加 15 的差別）仍然成立，但不能當成「對現役直接加 15」的證據。
- **處置**：任務包 v3 改由同一份 zip 建置，並加上紅色對照：基準版必須洩漏 SIGPIPE，否則判 INVALID，表示來源不是現役。部署提案也改為走 `deploy-proot-candidate.sh` 從 zip 建置。

## P8　`f8d5`：照抄呼叫端的 SIGPIPE 處置

> **已撤回（2026-12-01，見 P10）**：手機上呼叫端是「阻擋」SIGPIPE，不是「忽略」；`f8d5` 解決不了首輪的差異。以下原文保留。

手機首輪 DP-CA1B 判 `NOT_GO`，唯一原因是 `f8d4` 依 Haiku H3S2-3 一律把 SIGPIPE 重設為預設值，而手機上的呼叫端（Android app → Termux → PRoot）是忽略的。`f8d5` 改成從 peer（`f8c3`）的 `/proc/<pid>/status` 讀 `SigIgn`，照抄給新 tracer。雲端驗證必須使用會洩漏的 PRoot（標籤移除 `6c8b9ad` 後加 01–09c）：呼叫端忽略時，`f8d4` 2 項 FAIL（重現手機）、`f8d5` 全過；呼叫端預設時兩者都過（`cloud-lab-20261201c/F8D5/result-emu.txt`）。若日後部署補丁 16，呼叫端的 guest 會變成預設值，`f8d5` 照抄的結果也會跟著正確。

## P9　本輪 Opus 的測試錯誤（留痕）

1. `f8d5` 第一輪測試其實都在原地執行：本雲端會話的環境有 `CLAUDE_PROJECT_DIR`，`f8c3` 依設計原地執行。判斷依據是 guest 的 TracerPid 等於呼叫端。結果作廢（`result-INVALID-inplace.txt`）。
2. 第二、三輪仍在原地執行：PRoot 內相對路徑的 `AF_UNIX` 連線失敗（`ENOENT`），而絕對路徑又超過 108 字元；呼叫端 tracer 沒有 `PROOT_L2S_DIR`，daemon 依規格拒絕（`rc 125`）。兩者都作廢。最後改用 `/tmp/f8x5`（只放 socket，測完刪除），並用與手機相同的 tracer 環境。
3. 一次以 `setsid` 啟動 daemon，`$!` 指到已經結束的 `setsid` 父行程，`kill $!` 沒有結束 daemon。之後改為直接以子行程啟動，並以 pid 結束殘留者（一個 `f8d5` 收到訊號後成為殭屍，不吃 CPU）。
4. 一次在模擬來源樹上誤用 `git stash`，把已套用的 01–09c 收起，導致補丁 15＋16 的第一次套用測試其實是對乾淨來源做的。已還原後重測。

## P10　P7、P8 與補丁 16 撤回：SIGPIPE 是被「阻擋」，不是被「忽略」（PR #77 手機審閱）

手機本機會話準備第二輪時做了驗證，結果貼在 PR #77 的留言（comment id 7314719271）。手機的數值見 `evidence/session/f8-x/dp-ca1b-20261201/CORRECTION-20261201.md`，雲端旁證見 `evidence/session/f8-x/cloud-lab-20261201c/PR77-VERIFY/`。

1. **現役 zip 本來就有 `6c8b9ad`**：
   - 手機量到 zip 的 `src/tracee/event.c` sha256 為 `f7632cc7…ec8a`，雲端算出的標籤 `v5.1.107.92` 同一檔也是這個值。
   - 在標籤加 01–09c 上套補丁 16，輸出與手機逐字相同（`Hunk #2 succeeded at 101 (offset 4 lines)`）。
   - P7 的前提不成立。
2. **首輪 DP-CA1B 的兩項差異來自 `termux-bg-run`**：它讓程序**阻擋** SIGPIPE，而且會跨 fork 與 exec 繼承。
   - 參考端與 v1 的寫端因此拿到 EPIPE；f8d4 清空遮罩，所以 v2 的寫端被靜默終止。
   - 日常 Claude Bash 不阻擋 SIGPIPE，所以 v2 的行為才跟日常一致。
   - `f8d5` 只照抄 `SigIgn`，處理不到被阻擋的情況。另外 `6c8b9ad` 會在 PRoot 的 fork 子程序把 guest 的 SIGPIPE 設回預設，所以照抄「忽略」也到不了 guest。
3. **首輪「`SigIgn` 含 `0x1000`」是讀法造成的**：Bash 工具的 hook 把 `grep` 改寫成 `rtk grep`（Rust 會讓自己忽略 SIGPIPE），Termux 的 gawk 也會。雲端的 rtk 會另起子程序讀檔，沒有重現這一點，所以這項只採手機的觀察。
4. **補丁 16 有害**：`deploy-proot-candidate.sh` 與 v3 runner 都用 `patch --batch`。遇到已套用的補丁，`--batch` 會**自動反向套用**（`Assuming -R`），結果是靜默**移除**現役已有的 SIGPIPE 重設。
5. **Opus 的錯誤鏈**：
   - 接受了首輪「忽略」的解讀，沒有自己核對 zip 的內容。
   - 用「移除 `6c8b9ad`」的替身 zip 做雲端驗證，結果讓錯誤的前提看起來成立。
   - 兩個「應紅對照」都建立在同一個錯誤前提上，所以不會抓到它。這是「不會失敗的對照組不是對照組」的實例。
6. **處置**：
   - `f8d5.c`、`f8d4-to-f8d5.diff`、`16-f8x-sigpipe-reset.patch` 從 `device-packs/` 移除；git 歷史與 `cloud-lab-20261201c/` 保留原檔。
   - DP-CA1B 的 v2 臂回到 `f8d4`。
   - `launch.template.sh` v3 在啟動 runner 前清空遮罩，並把 SIGPIPE 設回預設。
   - DP-EXITKILL 升為 v4：只建 base／ek，每個補丁都加 `--forward`，拿掉 `S16`。
   - 部署提案 A 只留補丁 15。

## P11　手機修法 (a) 照字面寫會有陷阱：Python 自己會忽略 SIGPIPE

PR #77 建議在 runner 前用 `python3 -c '… pthread_sigmask(SIG_SETMASK, []); os.execv(…)'` 清空遮罩。

- **陷阱**：Python 啟動時會把 SIGPIPE 與 SIGXFSZ 設成 `SIG_IGN`，而「忽略」會跨 exec 保留。照字面寫，runner 會從「阻擋」變成「忽略」（雲端 `sig.txt` B 段：`SigIgn=0000000001001000`）。
- **v3 的做法**：
  - 在 `execv` 前把這兩個訊號設回 `SIG_DFL`。
  - runner 啟動前檢查 `SigBlk`／`SigIgn` 都不含 PIPE，否則拒絕啟動。這項檢查有應紅對照：拿掉重設後 rc=2。
  - 前後兩種狀態都寫進 `launch.out`。

