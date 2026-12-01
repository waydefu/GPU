# R07 pnext｜proot-next 雲端建置與量測（更新版：已完成）

標記：`CLOUD-x86_64-VM`（Firecracker VM，4 vCPU，kernel 6.18）。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`；產物在 `$F8X/work/R07/pnext/`。使用者已離開 Auto 模式並在權限提示時親自核准；授權範圍只到雲端隔離目錄建置與量測（未部署、未碰手機、未改 `/home/user/GPU`、未做系統層安裝；cargo 用使用者目錄）。所有建置與計時皆持 `flock $F8X/lab/.bench.lock`，排在 R01 之後，未搶鎖。雲端 ≠ 手機：proot-next 在 Android app UID 下能否用 USER_NOTIF＝`null`（DP-00）。

## 1. 結論（依 FREEZE 判準）

**Fable 裁決 §6 的 NO-GO 維持，且證據與其措辭一致：proot-next 的優勢來自多 tracee，不是單 tracee。**

| 凍結條件 | 結果 | 判定 |
|---|---|---|
| E1 單 tracee `git status`：ratio ≥1.5 且 ≥80% 區塊 PN 較快 | **1.40**（全樣本，凍結規則下 22 樣本）／配對 1.43（範圍 1.25–1.61）；PN 較快 11/11 | **未達 1.5** |
| E2 單一 proot 內 4 tracee：ratio ≥1.5 且 ≥80% | **1.99**／配對 2.03（1.54–2.22）；8/8 | **成立** |
| E3 四個獨立 proot 並行（次要） | 1.46／配對 1.41（1.13–1.61）；8/8 | 未達 1.5 |
| 判決規則 2：E1 不成立且 E2 成立 | → **NO-GO 維持，利益只在多 tracee（與 Fable 一致）** | 採此規則 |

**機制確認（探索性，事後，見 §6）**：`git status` 的「單 tracee」其實是多個 tracee（`core.preloadIndex` 的多執行緒 lstat）。把它關掉（`-c core.preloadIndex=false`）之後，PN 對上游的比值變成 **0.92×（PN 較慢；PN 較快區塊 2/8）**；`stat` 迴圈單行程微基準 PN 慢約 15%（46.2 vs 40.0 µs／stat，比值 0.86）。所以 1.4× 不是「單 stop 變快」，而是**執行緒池對 git 自己的 lstat 執行緒做了並行**。

**對現役 fast9+09c 的外推（偏差已先凍結）**：上游沒有 stat-at-enter、現役有，所以對上游的 1.4–2.0× **只會高估**對現役的收益；現役路徑類 syscall 已是單一 stop（FACT B），且 P1 讓 git 的 lstat 大多不陷入。結論不改變：**不建議移植 proot-next**。

## 2. 建置

- 來源：`selkies-project/proot-next` commit `b16628617cd9b5aa3f205ec55b18d13d5ce68844`（v0.3.9，2026-11-29）；rustc 1.97.0、cargo 1.97.0。
- `cargo build --release -j 4`：**22.8 s**，子行程峰值 RSS **377 MB**，二進位 6.77 MB（含 debuginfo，profile `debug=1`）；相依只有 `libc 0.2.190`（`cargo tree`）。`build.log`。
- 對照：上游 PRoot `c0b2d09`（`$F8X/lab/termux-proot/src/proot`）複製為 `proot-up`，另複製 `proot-up2`（位元組相同，作 A–A 負對照）。
- 排隊：第一次持鎖等候 110 s 逾時（flock 被我自己的 `timeout` 殺，沒有執行任何東西）；改為背景排隊，11:02:42 取得鎖。

## 3. 功能冒煙（不計時、不硬修；`smoke.txt`）

| 項目 | proot-next 結果 |
|---|---|
| `--version` | `proot-next 0.3.9`（rc 0） |
| `-r / ls /usr/bin/ls` | 通過 |
| `git status`（lab repo，乾淨） | 通過（輸出為空；與原生、上游相同——**空輸出的比對沒有鑑別力**，見下一行） |
| 額外正確性（`correctness-extra.txt`，非計時） | `git ls-files`、`find -printf`、`git diff --name-only`、**髒副本的 `git status --porcelain`（2 行）**，原生／上游／PN 的 sha256 **全部一致** |
| `python3 -c`（`import os,json`） | 通過 |
| bash 管線（`seq|sort|head`） | 通過（`sort: write failed … Broken pipe` 為管線提早關閉的正常訊息） |
| `-0`（fake root） | `id -u` → `0` |
| `-b /usr/share/doc:/mnt` | `ls /mnt` 列出內容 |
| **紅對照**：`-r /nonexistent_r07_dir /bin/ls /` | rc 127、訊息 `can't chdir … in the guest rootfs`（路徑翻譯確實在作用，應失敗而失敗） |
| 上游 `ls` | 通過 |

未驗證：PN 在此 VM 選用的是「ptrace＋notify」或「無 ptrace」計畫（`PROOT_NO_PTRACE` 未試）；`null`。

## 4. 量測結果（ABBA；每案例 12 區塊＝每臂 24 次；逐次 CSV 在 `*.csv`）

統計：`analysis-frozen-rule.txt`（凍結規則：區塊起點 `loadavg1>1.0` 且等待 120 s 未降者標 FLAGGED 並排除）與 `analysis-all-blocks.txt`（敏感度：全部區塊）。單位 ms，中位數；`比值＝UP/PN`（>1 表 PN 較快）。

| 案例 | UP 中位 | PN 中位 | 比值（凍結規則） | 比值（全部區塊） | PN 較快區塊 | 用／FLAGGED 區塊 | CPU（user+sys）UP→PN |
|---|---|---|---|---|---|---|---|
| `git1` | 355.4 | 253.6 | 1.402（配對 1.428） | 1.402（1.438） | 11/11（全 12/12） | 11／1 | 410→479 ms |
| `git4s`（一個 proot、4 tracee） | 1237.6 | 622.5 | **1.988（2.026）** | 1.957（1.985） | 8/8（12/12） | 8／4 | 1552→1647 ms |
| `git4p`（4 個獨立 proot） | 579.2 | 396.1 | 1.462（1.412） | 1.407（1.366） | 8/8（12/12） | 8／4 | 1649→1161 ms |
| `stat1`（100k stat） | 3957 | 4608 | **0.859** | 0.866 | 0/4（0/12） | 4／8 | 3393→5475 ms |
| `stat4`（4 行程各 100k） | — | — | （凍結規則下可用區塊＝0） | 1.135（8566→7548） | 12/12 | 0／12 | **10038→20520 ms（PN 的 CPU 約 2×）** |
| `git1np`（preloadIndex=false，探索） | 587.0 | 633.7 | **0.926（0.921）** | 同 | 2/8 | 8／0 | 506→598 ms |
| A–A（UP vs UP2，負對照） | 369.8 | 364.1 | **1.016（0.985）** | 0.999 | 2/6 | 6／2 | — |

- **A–A 負對照有效**：比值 1.016／0.999 在凍結的 [0.95, 1.05] 內，量測噪音可接受。
- **輸出等價**：所有 `git*` 案例的 stdout sha 在兩臂皆為 `e3b0c44298fc`（空輸出，lab repo 乾淨）；因為空輸出沒有鑑別力，另以 §3 的髒副本與 `ls-files`／`find` 補驗，三者一致。`rc≠0`：0 次。
- **RSS／執行緒**（supervisor 峰值 VmHWM，取樣約 4 ms，可能漏掉極短峰值）：UP 2.4–2.5 MB、1 執行緒；**PN 3.1–3.4 MB、5 執行緒**。
- **CPU 成本**：PN 在單行程微基準與 `stat4` 明顯更耗 CPU（stat1 +61%、stat4 約 +104%，疑為 supervisor 執行緒空轉輪詢，`PROOT_SPIN_US` 預設；**未驗證原因**）；在 `git4p` 反而較省（−30%）。手機上這是電池／熱的疑慮，`null`。
- `stat4` 的 wall 優勢只有 1.135×（4 tracee、4 vCPU 被 supervisor＋tracee 共用，已被 vCPU 數封頂）；聚合每次 stat：UP 21.4 µs、PN 18.8 µs。
- `loadavg1` 區塊旗標：`git4s`／`git4p`／`stat*` 的並行工作會自己把 `loadavg1` 推過 1.0（見 §7 設計弱點），所以凍結規則排除了許多區塊；全部區塊的敏感度結論與凍結規則下一致（無一案例的判決因此翻轉）。

## 5. 偏差與限制（凍結前已寫；結果後再確認）

1. 上游無 stat-at-enter、現役有 → 對上游的倍率高估對現役；本件未對 fast9+09c 補量（需裝置）。
2. 雲端 x86_64 VM、無 Android app seccomp／SELinux、無 Gunyah；USER_NOTIF 在此可用不代表 Android app UID 下可用（`null`）。
3. 預設執行緒池（`PROOT_THREADS`、`PROOT_SPIN_US` 未調）；單一版本、單一機器、4 vCPU 會封頂並行度。
4. 與 R06 的雲端池實驗一致：單 tracee ≈一次 ptrace stop、池只利於多 tracee；本件在**真的 proot-next** 上重現了這個結論，不再只是原型推論。
5. GUI 共存 p99（R04 的判準）**未量**。

## 6. 過程與工具錯誤留痕

- **增補 1**（`FREEZE-AMENDMENT-1.md`）：`bench.py` 缺 `git4p` 分支（`TypeError`，首次無資料）→ 只改一行（`case in ('git1','git4p')`）；舊版 `bench.py.orig-frozen` 保留；`FREEZE.sha256` 附加新雜湊（舊行保留，因此 `sha256sum -c` 對 `bench.py` 舊行會報不符，這是預期）。
- **鎖持有超時**：`stat4a`（6 區塊）持鎖約 10 分鐘（11:13→11:23 UTC），**違反「單次 ≤5 分鐘」**，延遲後面的 R01；之後改為每次 2 區塊（`stat4b/c/d`，各約 2–4 分鐘），總區塊仍 12。我以明確 pid（31514、19913）終止尚在排隊的原 `runall.sh` 與其 flock。
- **增補 2**（探索性，事後）：`git1np`（`bench_np.py`，`bench.py` 的複本，只改命令）用於解釋機制；不入判決。首次執行因我忘了在該 shell 匯出 `F8X`（`KeyError`）而失敗，未產生資料，重跑成功。
- **設計弱點**：`loadavg1>1.0` 旗標規則被並行案例自己的負載污染（`stat1` 8/12、`stat4` 12/12 被標記）。判決用凍結規則，並以全部區塊敏感度補充；`stat4` 在凍結規則下無可用區塊，只能報敏感度數字（不入判決，E4 本就只作機制解釋）。

## 7. 程序衛生（硬性要求）

- 我啟動的程序全部由 `bench.py`（`Popen` 明確 pid；逾時只殺自己的 process group）或明確 pid 管理；**未使用 `pkill`／`killall`**。
- 檢查工具 `hygiene.sh`：用 `mapfile -d '' -t A < /proc/<pid>/cmdline` 讀完整 argv，列出 cmdline／cwd 屬 R07 工作目錄的程序，以及 `TracerPid=0 且 Seccomp=2` 者。
- 結果：`hygiene-before.txt`（量測前）、`hygiene-after.txt`（`run2.sh` 結束當下：只有我的工具 shell／`sleep` 輪詢與一個仍在結束中的 `run2.sh`，皆 `Seccomp=0`，無 tracee）、**`hygiene-final3.txt`（所有量測結束後）：只列出 `sbx-telemetry-collector`（pid 92，沙箱自帶，`TracerPid=0` `Seccomp=2`，cwd=`/`，不是 proot 的 tracee，未動）；屬於我的程序＝0；proot／statloop／bench／flock 殘留＝0。**
- 沒有任何失去 tracer 且仍帶 seccomp 的孤兒 tracee（我的 proot 皆正常結束；`ps` 檢查 `proot-up|src-pn/target|statloop|bench` 為空）。
- 我的臨時檔：`/tmp/r07-dirty`（髒副本）已刪除；`/tmp/` 下舊的 `r07-*.sock`、`r07t*` 等是先前輪次的小檔，與本件無關，未動。

## 8. 檔案

`FREEZE.md`、`FREEZE.sha256`、`FREEZE-AMENDMENT-1.md`、`bench.py`（＋`.orig-frozen`）、`bench_np.py`、`statloop.c`／`statloop`、`hygiene.sh`、`build.sh`／`build.log`、`smoke.txt`、`correctness-extra.txt`、`git1.csv`、`git4s.csv`、`git4p.csv`、`stat1.csv`、`stat4{a,b,c,d}.csv`、`aa.csv`、`git1np.csv`、`analyze.py`、`analysis-frozen-rule.txt`、`analysis-all-blocks.txt`、`runall.sh`／`run2.sh`／`run.log`、`hygiene-{before,after,final,final2,final3}.txt`。

## 9. 對 Fable §6 的建議用語

「USER_NOTIF 全面取代 ptrace、proot-next 移植：維持 NO-GO。雲端以真正的 proot-next v0.3.9（commit b166286）對上游 PRoot c0b2d09 量測：單 tracee（關閉 preloadIndex）0.92×，stat 迴圈 0.86×；`git status` 1.40×（來自 git 自己的 lstat 執行緒），單一 supervisor 下 4 tracee 的 `git status` 1.99×；對現役 fast9+09c 的收益預期更小（上游無 stat-at-enter）。proot-next 的 CPU 成本在 stat 密集負載約為 2×。手機上能否使用：`null`。」
