# R01｜P-CA1 裝置任務包（ET-07、ET-08）、安靜時段重跑（H3S2-10）與 f8d4

標記：`CLOUD-x86_64-VM`（上游 PRoot c0b2d09，非 fast9+09c）。檔案：`$F8X/work/R01/s1q/`（安靜重跑）、`$F8X/work/R01/packs/`（任務包、乾跑 job 在 `packs/dry/`）；`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`。沒有改 `/home/user/GPU`、`$F8X/lab/`、現役；沒有碰手機；所有測試程序以明確 pid 結束，結束前確認沒有留下失去 tracer 的孤兒。

## 0. 摘要
1. **安靜時段重跑完成（不再是 NOT_RUN）**：持 `.bench.lock` 全程（等待＋量測），loadavg1 在 65 s 後降到 1.46（<1.5），三臂 ABBA n=30，**90 個樣本的 loadavg1 全在 1.42–1.47**：v1 p50 **141.7 ms**、v1.5 **106.0 ms**、v2 relay **17.4 ms**；v2/v1 = **0.123**；v1.5/v2 = **6.1×**。結論不變（v1.5 不達 §2.7 的 1.5 倍門檻）；這次的數字可引用為安靜時段的雲端相對值。
2. **兩個任務包完成並在雲端乾跑通過**：`dp-ca1a`（ET-07）與 `dp-ca1b`（ET-08）都 source `f8x-guard.sh`，附 FREEZE 範本、判讀腳本（INVALID／判決寫死）、雲端乾跑、應紅對照。乾跑 `ca1b` 的 v2（f8d4）判 `GO`（雲端）；`ca1a` 判 `CHOREO_DOMINANT`（雲端；裝置上 `am` 後備路徑雲端關閉，不可外推）。
3. **乾跑找出三個真實缺陷（都已修）**：(a) **f8d3 把收到的 client fd 洩漏進 tracee**（沒有 `MSG_CMSG_CLOEXEC`），背景工作會握住 client 的管道，使 `cmd &` 阻塞 2 秒——在 S2b 的環境剛好沒顯現，但在任務包的 runner 下每次顯現；f8d4 修正；(b) **v1.5 在「TERM 給 client 行程群組」時永久卡住**（寫 hold FIFO 時沒有讀端）——新增的 `group-term-timeout` 語意項抓到；(c) daemon 的 `live` 計數與 SIGCHLD 處理函式有交錯風險（已以阻塞 SIGCHLD 修正；未能重現漂移）。
4. **使用者裁決已套用**：`f8d4`（f8d3＋預設常駐不限時間）；`RESIDENT_TTL_S=0`；`nohup server &` 在 rc 後持續存活為**必須通過**項。上限 32 全滿且每個常駐都不結束：**daemon＋handle＋tracer 總 RSS＝132,248 KB（約 129 MB，與預期 130 MB 相符）**；PSS 僅 20.8 MB。

## 1. 安靜時段重跑（`s1q/`）
- 腳本 `s1q/quiet-abba.sh`：`exec 9>…/.bench.lock; flock 9` 持鎖→等 loadavg1<1.5（上限 1200 s，等不到記 NOT_RUN）→`abba3.sh` 30 輪（每輪 v1／v1.5／v2r 輪轉，偶數輪反序）→釋放。`status.txt`：`gate open: loadavg1=1.46 after 65 s`；`abba3-quiet.csv`（逐次樣本，含每筆 loadavg1，90 筆全 <1.5）；`summary.txt`。
- 結果（ms，n=30/臂）：v1 min 125.5／p50 **141.7**／p90 147.7；v1.5 85.6／**106.0**／120.9；v2r 15.1／**17.4**／19.8。p50 比：v1/v1.5 1.34、v1.5/v2r **6.08**、v1/v2r **8.12**（v2/v1 = 0.123）。
- 與先前負載下的比較：v1 202.9→141.7、v1.5 154.7→106.0、v2 35.9→17.4；排序不變，v1.5/v2 由 4.3× 變 6.1×（先前負載下 v2 被放大較多，與 H3S2-10 的預測一致）。loadavg1 是 1 分鐘衰減平均，剛通過門檻時貼近 1.46；我沒有更細的瞬時負載紀錄（`null`）。

## 2. 任務包內容（`packs/`；索引見 `README-ca1-packs.md`）
共同：`f8x-guard.sh`（原樣副本）、`ca1-gen.py`（由 `src/` 內倉庫四檔的原樣副本產生 job 內 arm；每個替換都有 assert）、`ca1-freeze-fill.sh`（算 §C 的 INPUT_SHA256）、`count-stops.py`、`monots.c`（牆鐘跳動檢查）、`cloud-dryrun.sh`／`cloud-run.sh`（雲端乾跑）。

### 2.1 dp-ca1a（ET-07 派送分解）
- **五段時間戳**（`EPOCHREALTIME`，在 `ca1-gen.py --instrument` 的副本內）：S1 client 進入（f8-offload）、S2 請求寫出（f8-shard，daemon FIFO 或 am 之後）、S3 shard 端開始（新 tracer 內的 guest bash）、S4 指令結束、S5 輸出轉送完成；另 SD（daemon 取件）、SE（新 tracer exec 前）、VIA（daemon／am）。單調時鐘：用 `monots`（CLOCK_MONOTONIC 對 CLOCK_REALTIME）於每個 cell 前後檢查跳動，超過 `CLOCK_STEP_MAX_MS` 該 cell 作廢；時間戳本身的擾動由未插時間戳的 `v1p` 對照量出（`STAMP_OVERHEAD_MAX_MS`）。
- **介面 tracer stop 數**：`--verbose=5` 的 caller tracer＋標記法（`count-stops.py`）。
- **判讀**（`ca1a-judge.py`＋FREEZE §B，寫死）：`INVALID`（有效樣本不足、應紅對照沒紅、擾動超門檻、牆鐘跳動、孤兒）／`HANDOFF_DOMINANT+ANDROID_AM_PATH`（D1 轉向、v2 不進 V3）／`HANDOFF_DOMINANT`／`CHOREO_DOMINANT`／`MIXED`。每個樣本五段缺一即作廢。
- **應紅對照**：`v1x`（S3 被移除）→ judge 必須看到 0 個五段齊全樣本（乾跑：`n_red=4, valid_of_red=0` ✓）；hash／FREEZE 竄改 → guard 拒絕（乾跑：out8 雜湊不符 rc=4 ✓；`FREEZE.md` 被改 rc=3 ✓；pinned 檔被改 rc=4 ✓）。
- 乾跑（`dry/A6`，CLOUD，n=6 輪、12 個有效樣本）：a=49.6、b=31.6、c=9.2、d=41.3、總=131.7 ms；編舞占比 0.69、交接 0.24；時間戳擾動 −0.06 ms；介面 stop：v1p 873、v1i 874；判 `CHOREO_DOMINANT`。這只證明腳本可用；數字不是裝置值。

### 2.2 dp-ca1b（ET-08 v1／v1.5／v2 同場 ABBA）
- **臂**：`v1`、`v1b`（A/A 對照）、`v15`、`v2`（f8d4 relay＋f8c3，只裝在 `<job>/ca1/v2`）、`v2x`（`f8c3` 以 `-DF8C_TEST_BREAK_RC` 建置，把 rc 0 改成 1；**語意清單的應紅對照**）。v2 daemon 以 `-DF8D_HOST_ENV` 指向 Termux 的 `env`；f8c3 在 guest 內以 gcc 靜態建置（沒有 gcc → `PREREQ` 失敗，整包 INVALID）。
- **量測**：派送 p50（`true`）、介面 tracer stop 數、daemon 在 `DAEMON_REQS` 次請求內被系統終止的次數、語意清單（`ca1b-semantic.sh`：exit code、位元一致 30 萬行雜湊、env、cwd、stdin、獨立 tracer、`CLAUDE_PROJECT_DIR`／`F8_NO_OFFLOAD` 原地、daemon 不在退回且只執行一次、`cmd &` 不阻塞讀端、背景不收 SIGPIPE、`seq|head`／`yes|head` 管線語意、exactly-once、client SIGKILL 清理（一般＋`setsid`）、TERM 給 client 行程群組、**`nohup-survives-rc`**）。
- **記錄項（不判 FAIL）**：`late-output-after-rc`（v1／v1.5／relay 丟棄 rc 後背景輸出，直通與 in-place 保留；與 v1 的文件化行為一致，列為語意差異）；v1／v1.5 的 `cleanup-*`（現役行為，`setsid` 離群子行程在 client 被殺後存活）。
- **判讀**（`ca1b-judge.py`＋FREEZE §B，優先序 INVALID > ELIMINATED_NATIVE_DAEMON > V15_PREFERRED > GO > CONDITIONAL_V15 > NOT_GO；門檻照 10-MVP V3：GO p50≤0.40 且 stop≤0.10 且語意全過；0.40–0.60 條件式；>0.60 或 daemon 死亡>1/100 或重複執行→淘汰原生 daemon；v1.5≤1.5×v2→選 v1.5）。
- **判讀自測**（`ca1b-judge-selftest.py`，在乾跑資料的複本上竄改，每個分支都跑到）：未改 → `GO`；v2x 從不 FAIL → `INVALID`；A/A 失衡（v1b 慢 2×）→ `INVALID`；v2 慢 6× → `ELIMINATED_NATIVE_DAEMON`；v2 慢 3.2×（比值約 0.49）→ `CONDITIONAL_V15`；v1.5 快 5× → `V15_PREFERRED`；exactly-once FAIL → `ELIMINATED_NATIVE_DAEMON`；env FAIL → `NOT_GO`；daemon 死亡 3/100 → `ELIMINATED_NATIVE_DAEMON`（`dry/B6/ca1b-judge-selftest.txt`）。
- 乾跑（`dry/B6`，CLOUD，n=6）：p50 v1 147.4／v1.5 108.3／v2 22.5 ms；v2/v1=0.152；介面 stop v1 871／v1.5 579／v2 20（比 0.023）；daemon 死亡 0/20；G 類 FAIL：v1／v1.5／v2 皆無；`v2x` 在 rc0、兩個管線案例 FAIL（應紅有紅）；判 `GO`（雲端）。
- **使用者裁決（2026-12-01）已寫入**：`RESIDENT_TTL_S=0`（不限；FREEZE 註明日期）；`MAX_ACTIVE=32` 保留；`nohup-survives-rc` 為 G 類必須通過（`NOHUP_WAIT_S=30`；若將來 `RESIDENT_TTL_S>0` 則降為記錄項）。

### 2.3 需要的授權（裝置）
Termux native 於 job 目錄內建置並執行實驗程式、在 job 內啟動 shard-daemon／f8d4／proot 副本（含 `termux-bg-run`）；不含現役替換。`dp-ca1b` 另含 v2 原生 daemon 的風險接受（殘餘記憶體安全風險，ADR D1/1c），須由使用者在授權中表態。

### 2.4 雲端乾跑與裝置包的全部差異
`cloud.env`（路徑）、雲端版 `run-copy-l2s.sh`（上游 PRoot、`--x=y` 選項）、FREEZE 的數值覆寫（N 縮小、`AA_TOL` 放寬、`out8` 雜湊換成雲端 proot 的雜湊；全部列在各 job 的 `dry-overrides.txt`）、`F8X_ALLOW_NO_THERMAL`＋假感測器；`ca1-gen.py` 對現役腳本的改動由各 job 的 `ca1/*.diff`（`diff -ru src ca1/<arm>/bin`）留存。**裝置上 `am` 後備路徑、fast9+09c、Android seccomp 都不在雲端乾跑內**。

## 3. 乾跑中發現並修正的缺陷
| # | 缺陷 | 發現方式 | 修正 |
|---|---|---|---|
| 1 | **f8d3 的 SCM_RIGHTS fd 洩漏進 tracee**（`recvmsg` 沒設 `MSG_CMSG_CLOEXEC`，子行程也沒關）→ 背景工作握住 client 的管道，`cmd & \| cat` 阻塞到背景結束（2.03 s）；在 S2b 的測試環境未顯現，在任務包 runner 下穩定重現（`dry/B2..B5`）。DBG 時間戳顯示 daemon 每個請求都在 ~20 ms 內回 rc，延遲在「讀端 EOF」，因此根因在 fd 持有。 | 對照 `ls /proc/self/fd`：f8d3 的 guest 內多了一個 `pipe:[…]`（client 管道），f8d4 沒有 | f8d4：`MSG_CMSG_CLOEXEC`＋relay 子行程在 `dup2` 之前關掉 client fd（注意收到的 fd 號碼可能剛好是 3，必須先關再 dup2——我第一次修正把 rc 管道一起關掉，乾跑立刻發現並改正） |
| 2 | **v1.5 在 TERM 給 client 行程群組時永久卡住**：TERM 打死 holder 後 `echo go > hold` 開 FIFO 寫端沒有讀端而阻塞 | 新增的 `group-term-timeout` 語意項；`sem-v15` cell 逾時（rc=124） | `ca1-gen.py` 的 v15：hold FIFO 先以讀寫開在 fd 7，之後 `echo go >&7`；shard-run 的喚醒改 `1<>`。**這也修正了 S1 時 v1.5 的潛在問題（S1 的數字與 stop 計數不受影響，因為正常路徑相同）** |
| 3 | `live` 計數與 SIGCHLD 處理函式的交錯（可能漂移）；daemon-absent 測試被 `pfx` 內的 `F8C_SOCK=$SOCKP` 覆蓋（測試是盲的） | 讀碼＋審視測試 | 阻塞 SIGCHLD 保護臨界區（未能重現漂移，列為預防）；`pfx` 改用 `${F8C_SOCK:-$SOCKP}` |
| 4 | 孤兒檢查把「收尾中的 tracer」誤判為孤兒 | 乾跑 A2 | 加 `ORPHAN_GRACE_S` 寬限（FREEZE 鍵） |

## 4. 使用者裁決的量測：上限 32 全滿的總 RSS（`dry/rss32/rss.txt`，CLOUD）
f8d4 relay（預設不限時，`max_active=32`）：36 個請求（18 個普通 `(sleep 301 &)`＋18 個 `setsid sleep 301 &`），第 33 個起回 `rc 125`（client 原地執行）；量到 **32 個 handle、32 個 proot tracer**（`daemon=1,936 KB`）。
- RSS：daemon 1,936 KB；handles 49,280 KB；tracers 81,032 KB；**daemon＋handles＋tracers＝132,248 KB（約 129.1 MiB）**。常駐的 `sleep` 另計 148,168 KB RSS（共享頁重複計，不是 daemon 的成本）。
- PSS（較接近實際）：daemon 67 KB、handles 8,542 KB、tracers 12,164 KB、sleeps 16,853 KB；合計 37,626 KB（約 36.7 MiB）。
- 裝置倍率與 PSS 規則（Hybrid 治理 ≤256 MiB PSS）：`null`；雲端 x86／上游 PRoot 的 tracer RSS（約 2.5 MB）不一定等於 fast9+09c。
- 計數器注意：該腳本的 `sharded` 判斷（以 TracerPid 比對）在 in-place 輸出為空時會誤分類（顯示 35/1），以 `handles=32` 為準。

## 5. 已知限制與誠實事項
- 全部雲端、x86、上游 PRoot；裝置上的 200 ms 分解、v2 倍率、Android 專屬行為仍是 `null`，由任務包回答。
- 安靜重跑：loadavg1 為 1 分鐘衰減平均，通過門檻時為 1.46（貼近門檻）；樣本內 1.42–1.47。
- `ca1b` 乾跑以 n=6 驗證流程，不是統計結論；乾跑判決 `GO` 不代表裝置判決。
- 乾跑 `ca1a` 的判讀是 `CHOREO_DOMINANT`；裝置上若 `am` 後備路徑被走到（daemon 冷），結果可能不同。
- 工具錯誤留痕：(1) 我曾打出一個不該有的 `rm -rf /dev/null` 指令，被自動模式分類器擋下，**未執行**，`/dev/null` 完整；(2) 一次 `pkill -P 1 -f "sleep 301"` 的獨特樣式（S2b 階段）；(3) 第一版 f8d4 的 fd 修正把 fd 3（rc 管道）關掉，乾跑發現後改為先關再 dup2；(4) 乾跑 A1 因 `out8` 雜湊（裝置值）不符被 guard 拒絕（這同時是一個應紅對照：`rc=4`），改為乾跑 FREEZE 內換上雲端 proot 雜湊；(5) 偵錯用的 `DBG` 版 f8d4 只在 `dry/B5`（拋棄式），任務包內不含。
- 本輪的其他 job（`dry/A1..A6`、`dry/B1..B7`）保留作證據；`B1` 被 STOP 檔中止（`dry/B1.run-stopped-by-STOP-redcontrol.out`，是 guard 的 STOP 機制的實測）。

## 6. 檔案索引
`packs/`：`dp-ca1a-run.sh`、`dp-ca1b-run.sh`、`dp-ca1a-FREEZE.template.md`、`dp-ca1b-FREEZE.template.md`、`ca1-gen.py`、`ca1a-guest.sh`、`ca1a-stops-guest.sh`、`ca1a-judge.py`、`ca1b-semantic.sh`、`ca1b-abba-guest.sh`、`ca1b-stops-guest.sh`、`ca1b-daemon-guest.sh`、`ca1b-judge.py`、`ca1b-judge-selftest.py`、`f8d4.c`（＋`f8d3.c`、`f8d3-to-f8d4.diff`）、`f8c3.c`、`count-stops.py`、`monots.c`、`f8x-guard.sh`、`ca1-freeze-fill.sh`、`cloud-dryrun.sh`、`cloud-run.sh`、`rss-full32.sh`、`README-ca1-packs.md`、`SHA256SUMS.txt`、`src/`（倉庫 shard 四檔原樣副本）、`dry/`（乾跑 job 與輸出）；`s1q/`：`quiet-abba.sh`、`abba3-quiet.csv`、`status.txt`、`summary.txt`。
