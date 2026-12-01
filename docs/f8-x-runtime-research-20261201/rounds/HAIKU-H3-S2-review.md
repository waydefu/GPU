H3 反證報告（S1／S2，R01 交回）。未寫 .md 報告檔（本代理規則禁止寫報告檔），全文在此交回。

## 摘要
- relay 的 fd 3 rc 回報、背景不阻塞、SIGQUIT 只對該請求的 tracer、紅色對照有效，這些主張成立。
- 但 relay 有兩個重大缺陷：(1) fork 失敗時 ch=-1，會造成 kill(-1) 廣播與永久掛起；(2) 常駐背景行程沒有上限與逾時。S2 的「通過」不足以放行。
- S1 的「v1.5 未達 1.5 倍門檻」結論穩健，但「非 Pareto 較優」的論證與 4.3 倍的數字需補證據。

## 反證清單

H3S2-1 重大：fork 失敗未檢查，ch=-1 造成廣播訊號與掛起
- 被挑戰：R01 §2.1、§2.2 的「清理只針對該請求的 tracer」。
- 證據：f8d2.c:56 `pid_t ch=fork();` 之後沒有 `ch<0` 檢查，:61 直接送出 "pid -1"。客戶端因此視為已啟動，不會 in-place 後備。handle 迴圈永遠等不到 ch，客戶端不斷線就永久掛起。客戶端斷線時，:67 與 :90 會呼叫 kill(-1,SIGQUIT)（對同 uid 所有可送訊行程廣播），以及 kill(1,SIGTERM)。
- 狀態：程式碼推論（依 POSIX kill 語義），未實跑，因為不能廣播訊號。
- 建議：fork 後若 ch<0，送 "rc 125" 並 _exit（尚未啟動任何東西，in-place 正確）；所有 kill 前斷言 ch>0；以 ulimit -u 做 fault injection 測試。

H3S2-2 重大：relay 常駐 handle 無並行上限、無逾時
- 證據：f8d2.c:82、84–93，rc 後迴圈只在 po／pe 寫端全部關閉時才結束。listener（:109）每請求 fork，沒有並行上限（listen(64) 只是 backlog）。rc 已送出後，ch 仍因有存活 tracee 而不結束。因此 `setsid server &`、`nohup daemon &`、長時間 `tail -f &` 這類正常完成的命令，會留下 handle 子行程加一個 proot tracer。R01 的 setsid 測試只測「client 被殺」路徑，沒有測「正常 rc 後背景常駐」。
- 狀態：程式碼推論，未量測。
- 建議：加並行上限（超過時回 rc 125 並在啟動前拒絕）；rc 後設存活上限；量測 100 次 `cmd &` 之後的 handle 與 proot 數量及 RSS。

H3S2-3 中：guest 繼承 SIG_IGN 的 SIGPIPE，管線語意與原生不同
- 證據：f8d2.c:108 在 fork 前設 `signal(SIGPIPE,SIG_IGN)`，SIG_IGN 會跨 exec 保留。雲端純 bash 測試：子行程 SigIgn=0x1000；`yes | head -1` 在 SIG_IGN 下印出 "yes: standard output: Broken pipe"、rc=1；預設值下靜默、rc=141。
- 狀態：雲端純 bash 驗證機制；未在 PRoot 內實跑。semantic.sh 沒有「早關讀端」案例，所以沒被偵測。
- 建議：fork 子行程內設 SIGPIPE 為 SIG_DFL。這與「背景不收 SIGPIPE」不衝突，因為 relay 永不關讀端。新增 `seq 1 1000000 | head -1` 的 rc 與 stderr 比較測試。

H3S2-4 中：daemon 已 fork 但尚未送 pid 時，客戶端會重跑腳本
- 證據：f8c.c:32 `if(k<=0){ if(started) return 125; here(sc); }`，started 只在讀到 "pid" 行後才設。daemon 在 f8d2.c:56 fork 之後、:61 送 pid 之前若崩潰或 EOF，客戶端會在 guest 內再跑一次同一腳本。
- 影響：有副作用的命令（git push、寫檔）會執行兩次。
- 建議：只有明確收到 "rc 125" 才 in-place；EOF 視為未知狀態，回 125 並報錯而不重跑。另加 fork 後 kill -9 daemon 的 fault injection 測試。

H3S2-5 中：socket 路徑截斷後，stale socket 會阻止 daemon 重啟（已重現）
- 證據：f8d2.c:105–106，unlink(sp) 用完整路徑，bind 用 strncpy 截斷到 107 位元組的路徑。我用 126 字元路徑重現：截斷路徑上留下 stale socket，unlink(完整路徑) 回 ENOENT，bind(截斷路徑) 回 EADDRINUSE。daemon 直接 perror 後退出；客戶端 connect 得 ECONNREFUSED，於是無聲地 in-place，沒有任何診斷。另外，兩條長路徑若共享前 107 字元，會綁到同一個 socket。
- 建議：啟動時拒絕 strlen≥108 並印錯誤；unlink 與 bind 使用同一路徑。

H3S2-6 中：rc 來源優先序錯誤，程序狀態先於 fd 3 管道
- 證據：f8d2.c:81–83，reaped 之後直接以 proot 的退出狀態當 rc 並 goto drain，管道中已寫入的 wrapper rc 沒有被讀。proot 退出碼通常與 tracee 相同，但不保證：proot 經 SIGQUIT 或 atexit 的 kill_all_tracees 路徑退出時，狀態語義不同（upstream tracee/event.c:162–171、:312，已確認）。另外 :88 的 `rb[16]` 寫滿時 read 長度為 0，會被誤判為 EOF。
- 建議：rc 以管道為準；只有在管道 EOF 且沒有 rc 時，才把 proot 狀態當成「未知」處理。

H3S2-7 中：身分閘之前有未認證的解析；relay 新程式碼沒有 fuzz 覆蓋
- 證據：f8d2.c:25–29（recvmsg 與 4 個欄位解析、atoi）位於 SO_PEERCRED（:30）之前。FUZZ 巨集在 :50–52 直接 _exit，所以 relay 的 pipe、poll、drain、rc 解析（:53–100）完全沒有被 fuzz，只有一次 ASan 實跑 30 萬行。REJ 路徑上的 SCM_RIGHTS fd 也沒有關閉（小）。
- 建議：SO_PEERCRED 移到 recvmsg 之前；FUZZ 改在 relay 迴圈入口之後；對 rc 解析與管道讀寫補 fuzz 與常駐 ASan。

H3S2-8 中：F8D_NO_QUIT 是 runtime 環境變數開關
- 證據：f8d2.c:105 `getenv("F8D_NO_QUIT")`。若發行版 daemon 的環境繼承了這個變數，所有清理都會關閉，而且沒有任何提示。
- 建議：改為編譯期選項（例如 -DF8D_RED_CONTROL），發行版不編入。

H3S2-9 中：v1.5 的 1.5 倍門檻結論穩健，但「非 Pareto 較優」的論證不足
- 成立：p50 比 4.0 到 4.5 倍、stop 比 23 倍，遠超 1.5 倍門檻。即使 v1.5 再快兩倍，仍在門檻之外。
- 不足：(a) 444 個 stop 沒有拆解來源。tail --pid -s 0.005 的輪詢每秒約 200 次 wakeup，整個命令期間持續，加上 mkdir、mkfifo、rm 與多次 exec，都可能是大宗，報告沒有以 stop 類型（nanosleep、kill、exec）證明。(b) 未量測 60 秒命令的 wakeup 成本，5 ms 輪詢的代價會隨執行時長線性增加。(c) 「Pareto」需要安全與維護成本，R01 沒有量化。v1.5 沒有新原生碼，這確實有利，但沒有數字。
- 建議：按 syscall 名稱分類 stop；試一版 v1.6（holder 寫 FIFO、減少 exec）；量長命令的 wakeup；把結論改寫為「v1.5 不達 §2.7 的 1.5 倍門檻」，除非補上 Pareto 證據。

H3S2-10 輕：負載下的倍率沒有安靜時段的原始證據
- 證據：abba-run1、2、3 的 loadavg 全部在 7.3 到 8.5（results 的第 7 欄），沒有安靜時段資料。§1.4 引用的「安靜機器 v1 145–151、v2 16.8 ms」沒有對應檔案。負載下 v2 被放大 2.1 倍、v1 只放大 1.4 倍，所以 4.3 倍不是安靜時的保守值，方向不定。
- 結論方向仍成立，但數字不應當成證據引用。
- 建議：以 flock 加 loadavg<1.5 的閘門重跑，附原始 CSV；或刪除那組數字。

H3S2-11 中：rc 後背景輸出被靜默丟棄，這是語意差異，沒有列入限制
- 證據：f8d2.c:99 之後 forward=0，背景輸出被丟棄。semantic.sh:17 的 SIGPIPE 測試只寫標記檔，所以 `(sleep 1; echo late) &` 的 "late" 消失並未被偵測。`(sleep 2) & | cat` 在 relay 下立即返回，原生會等待 2 秒。
- 建議：列為設計差異寫入 S2 結論與驗收；或讓 rc 後的背景輸出持續轉送到 client，直到 client 斷線。

H3S2-12 中：setsid 附帶發現，證據足以證明機制，不足以證明裝置影響
- 成立：setsid 會脫離 process group，所以 TERM 給群組本來就殺不到它。v1 5/5 存活、v2 0/10 是可重現的機制。ps 狀態排除 Z 與 X 的修正合理。
- 不足：n=5、單次、單一雲端 VM。沒有比對 starttime（pid 重用的風險極低，但未排除）。另外，v2 的 SIGQUIT 也會殺掉使用者刻意以 setsid 啟動、且在 rc 前斷線的常駐服務，這是產品語意決策，不是測試結果。裝置上 Claude Code 逾時實際送出的訊號（群組 TERM？只殺 shell？SIGKILL？）目前未知。
- 建議：在裝置上做一次逾時後殘留行程計數；在裁決中明定 setsid 常駐服務的預期行為。

H3S2-13 輕：其他小項
- setsid-test.sh 的 sleep 1.5 與 relay 的 2 秒清理上限未對齊（kill 立即送出，影響小）。
- 僵屍 handle 只在下次 accept 回收（f8d2.c:109），閒置時會殘留。

## 確認成立的項目
1. 介面 stop 計數可由 results/stops-per-command.json 重現：v1 660–667、v1.5 442–446、v2 19、inplace 32。確定性計數，不受負載影響。
2. fd 3 隔離正確：rc 管道只由 wrapper 持有，內層 bash 以 `3>&-` 啟動，所以 exec、子 shell、trap、set -e、腳本自行關閉或重導 fd 3，都不會影響 rc 回報。
3. 背景不阻塞：client 在 rc 後才結束，背景不持有 client stdout；40 ms 對 2036 ms 與程式碼一致。
4. client（f8c.c）沒有 shutdown(SHUT_WR)，POLLRDHUP 不會誤觸發。
5. 清理目標正確：SIGQUIT 送給 ch（自己 fork 的 proot），ch 在 waitpid 之前是殭屍，pid 不會被重用（H3S2-1 的 -1 情況除外）。upstream event.c:162–171 與 :312 確認 SIGQUIT 會對該 proot 實例 kill_all_tracees 後經事件迴圈正常退出。
6. 紅色對照有效：不送 SIGQUIT 時 setsid 6/6 存活（results/setsid-nq.txt）。
7. 身分閘在 fork 之前完成 SO_PEERCRED、TracerPid 與 cmdline／environ 讀取（f8d2.c:30–37 早於 :56）；偽造 T 回 125（gate-test.txt）。
8. abba.sh 的 ABBA 交錯與 EPOCHREALTIME 計時區間不含 python，方法合理。

## 需手機才能回答
- PRoot 內 guest 的 SIGPIPE 行為（H3S2-3）。
- 常駐 setsid／背景 server 的 handle 數與 RSS 累積（H3S2-2）。
- Android／Termux 的 RLIMIT_NPROC 實際值與 fork 失敗行為（H3S2-1）。
- Claude Code 逾時送出的訊號與殘留行程數（H3S2-12）。
- v1 與 v1.5 的 wakeup 成本與耗電（H3S2-9）。
- 安靜時段的絕對延遲，以及 stop 數到毫秒的對應（S1 的 null）。
- 非阻塞 stdout（Node）與 tty 行為，relay 尚未測（R01 自承）。

限制：以上除 H3S2-3 的純 bash 機制驗證與 H3S2-5 的 socket 重現外，皆為程式碼推論或既有雲端結果，沒有在手機上驗證，也沒有對 /home/user/GPU 或現役元件做任何修改。