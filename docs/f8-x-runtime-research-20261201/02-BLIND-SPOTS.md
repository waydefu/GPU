# F8-X 技術盲點總表（v1：第一輪後，2026-12-01）

> 證據型態：`C` = 雲端實測（`CLOUD-x86_64-VM`，持量測鎖）；`S` = 原始碼／二進位靜態分析；`D` = 裝置既有證據；`推導`；`假說`。狀態欄在第二、三輪與 Fable 裁決後更新。

| ID | 盲點 | 提出者 | 證據 | 為何前人沒看到 | 對應候選 | 狀態 |
|---|---|---|---|---|---|---|
| BS-01 | **PRoot 每 stop 成本的主導項是跨 CPU 會合，不是 tracer 的運算**（**更正**：同 SoC 的 DroidDeck 已記錄此點，前人看過但當成量測干擾——這是本專案的盲點，不是業界的盲點）；同核配置在雲端讓單 stop 降到約 1/7、真 PRoot `git status` 快 1.58–1.70×（R03 E6／E6b）與 2.12×（Opus O1 `o1-placement.json`；兩個來源分開列——Haiku H2-02） | Opus O1、R03 B2／H1（獨立得到） | C（mechbench、真 PRoot `c0b2d09`、R03 `ptdecomp` 分段） | 前輪把「同核／未綁核排序不同」當量測干擾，並建議不固定核心 | H-PLACE（同核配置） | 同 SoC 第三方手機證據支持（DroidDeck，Haiku H5-1）；**非原創**；F8 app UID 下待 DP-01 |
| BS-02 | 前人的單 stop 成本分解不閉合（CPU 加總 > 牆鐘、4×waitpid > 牆鐘），漏掉「通知延遲」與「喚醒延遲」兩段 | R03 B1 | D 推導＋C（ptdecomp） | 只量 tracer 自己發出的呼叫，用 tick 型 CPU 時間 | 實機 `ptdecomp` | 待手機 |
| BS-03 | 手機「tracer 自旋無效」與 VM「自旋省一次喚醒」矛盾；可能機制：`ptrace_check_attach()`→`wait_task_inactive()` 在跨核時等 tracee 下 CPU | R03 §1.4、Opus（機制假說） | C＋核心原始碼／LKML 討論 | 自旋結果被解讀成「喚醒不是主因」 | 同上 | 第二輪 R03 驗證中 |
| BS-04 | 多 agent 反覆對同一工作樹做 O(檔案數) 掃描從未被當成架構問題；原生側變更日誌可讓 PRoot 下 `git status` 約 22× | R05 B1／B2、R02 B2、Opus O6 | C（兩份獨立實作，差異測試全過，紅色對照會紅） | 優化單位是「一條命令更快」，不是「重複總量」 | H-NCL（原生變更日誌） | 第二輪合併設計中 |
| BS-05 | `GIT_OPTIONAL_LOCKS=0` 會讓 fsmonitor token 不前進；Claude Code 2.1.333 同時有 `0` 與 `1` 兩種 git 呼叫，且部分呼叫忽略全域 git 設定 | R02 B3、Opus（二進位字串） | C＋S | 新發現 | H-NCL 的部署前提 | 手機版本待確認 |
| BS-06 | `.l2s` 的大宗來源是 git 預設 `core.createObject=link`（每個 object 兩個 `.l2s` 產物）；pnpm 硬連結同理 | R01 B2、Opus O3 | C（含原生紅色對照） | 把 `.l2s` 當 PRoot 內部成本，沒追問誰在呼叫 `link()` | H-SRC（源頭消除） | 待手機 |
| BS-07 | PRoot heap 模擬（brk/mremap）是 2015 年為舊 kernel 寫的 workaround | R01 B1 | S＋C（輸出相同、stop −5～−26%） | 把 brk 當要加速的 stop，不是不該存在的 stop | H-SRC | 小、待手機相容性 |
| BS-08 | glibc 原生被 app seccomp 殺的確切 syscall 從未量過，可用 ptrace 取 SIGSYS `si_syscall` 直接定位 | R01 B3、R06 B6 | C（探針與紅色對照） | 被當成環境事實接受 | X04 閘門 | 待手機 |
| BS-09 | LD_PRELOAD 名稱攔截漏掉 `__xstat`／`__lxstat`／`__fxstatat` 舊相容符號；`libf8fp.c` 沒有攔這組（Opus 已核對） | R06 B2 | C＋S | 事實表只列「靜態／Go／內部呼叫」未涵蓋 | H-COV（覆蓋補完）、R06 H1 | 影響範圍待手機（哪些日用二進位引用舊符號） |
| BS-10 | 攔截面積其實很小：arm64 libc＋ld.so 路徑類 `svc` 約 62 站 | R06 B3 | S | 設計從「API 名稱」切入 | R06 H1（libc 站點分派） | 成本未知（`c_xlat`） |
| BS-11 | AVF／pKVM 虛擬機路線在倉庫內從未評估 | R06 B1 | S（grep 0 筆）＋公開資料 | 前提「非 root＝沒有 VM」未查證 | R06 H3 | 待手機唯讀查 |
| BS-12 | Python 單程序內 54–57% 路徑 syscall 是重複查詢；import 型負載可由 fork-server 吃掉 | R02 B4／B6 | C | 把整條命令搬位置，沒消除重算 | R02 H1（zygote）、H2 | 待手機 |
| BS-13 | f8-offload 開 shard 約 200 ms 固定成本，在 P1 上線後已成為 Claude 簿記 git 的主導項 | 事實表更新（PR #71） | D | P1 刻意不處理（「常駐暖 tracer 另議」） | 暖 tracer／zygote | 第二輪 R01 研究中 |
| BS-14 | PRoot 吞掉 tracee 自己的 seccomp SIGSYS（`event.c` 把所有 seccomp SIGSYS 當 Android 外層 filter 處理） | Opus O4 | S＋C | 只觀察到現象 | 相容性修補候選 | 根因已定位 |
| BS-15 | timer slack 預設 50 µs 是未列入的短逾時成本 | R03 B4 | C | 不在 ptrace 路徑上 | R03 H3 | 小 |
| BS-16 | agent 回合成本分母（LLM 等待、換出回填）完全未量；多 agent 的瓶頸可能是記憶體駐留而非 CPU | R05 B3／B4 | 推導 | PSI／mm_stat 不可讀 | R05 H2 | 假說 |
| BS-17 | ld.so 預連結／靜態連結不是槓桿（負面結果） | R02 B5 | C | — | 淘汰 | 已否定 |
| BS-18 | git 2.55（2026-06）已有 Linux 版內建 fsmonitor daemon；原生側 daemon 可直接服務 PRoot 內 git 2.55，CA-2 的自製 daemon 可能不需要 | Haiku H4-03、Opus O9 | C（git 2.55 雲端建置，PRoot 內 282.4 → 21.3 ms） | 研究員以 git 2.43（Ubuntu）為準，未查上游新版 | CA-2 改寫 | 待手機（Termux git 2.55 已在裝置上） |
| BS-19 | 社群已有不經 PRoot、以 glibc-runner 執行官方 Claude Code 的專案（二手） | Haiku H4-11 | 網路來源（未驗證） | CA-6 只做文件評估 | CA-6 補證據 | 待手機重現 |
| BS-20 | CA-1 fd 直通會改變背景工作語意（`cmd &` 讓讀端阻塞到背景結束）；`setsid` 子行程在行程群組 TERM 後存活 | Haiku H3 F-1／F-2 | C（實測 3005 ms、孤兒） | R01 的紅色對照未涵蓋 | CA-1 規格修正 | 必須在原型修正 |
| BS-21 | `core.checkStat=minimal` 會漏報同大小、同 mtime 的改寫（`touch -r`） | Haiku H3 F-3 | C | 被標為「零風險」 | CA-1N／CA-2 的前提 | 需風險接受或替代 |
| BS-22 | **現行 f8-offload 鏈在 client 被 SIGKILL 時清不掉 `setsid` 子行程**（5/5 存活）：清理只靠行程群組 TERM，脫離行程群組的子行程不受影響；送 SIGQUIT 給該請求的 tracer（PRoot 既有 `kill_all_tracees`）可清（0/10 存活，不送則 6/6 存活） | R01（S2 附帶發現） | C（現行鏈的雲端複本） | 先前只驗一般子行程；`setsid` 與 zombie 計數需要專門的測試 | CA-1（清理規格）、O10 | 雲端成立；裝置未驗。CA-1 v2 的 SIGQUIT 清理已涵蓋；現役 v1 是否補，屬使用者另案決定 |
| BS-23 | **tracer 被 SIGKILL 後的孤兒 tracee 會空轉吃 CPU，直到被人工結束**：它仍帶 PRoot 裝的 seccomp filter（`Seccomp=2`）卻沒有 tracer（`TracerPid=0`），被導向 tracer 的 syscall 失敗，shell 類程式在迴圈裡重試；雲端 16／16 個孤兒全部空轉，最長約 2 小時。裝置上任何讓 tracer 被 SIGKILL 的情形（手動 `kill -9`、系統終止）都可能留下這種耗電、發熱的程序 | Opus（裁決後，因 R01 回報高負載而發現） | C | O10 的空轉偵測腳本比對錯對象，把它判成「未重現」 | D4（EXITKILL）、DP-EXITKILL | 雲端成立；裝置未驗。機制（哪個 syscall 重試）未直接取樣：`/proc/<pid>/syscall` 只見 `running` |
