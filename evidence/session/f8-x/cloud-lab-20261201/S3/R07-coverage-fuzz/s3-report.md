# R07 補件 S3｜CA-1 daemon 解析層的覆蓋導向 fuzz（libFuzzer＋ASan＋UBSan）與紅色對照

標記：`CLOUD-x86_64-VM`（雲端實測；本件是**正確性／安全驗證，不是計時實驗，不主張任何牆鐘**，所以未持 `.bench.lock`；單核、三條串流並行）。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`；全部產物在 `$F8X/work/R07/s3/`。沒有碰手機、沒有改 `/home/user/GPU`、`$F8X/lab/` 或現役元件。

## 1. 結論（對應 Fable 裁決 §3 閘門第 3 條）

| 項目 | 結果 |
|---|---|
| 紅色對照（修正前版本）在凍結預算內報錯 | **成立**：修正前版本 12 組全部報錯（ASan），且在**乾淨語料**下覆蓋導向 fuzz 自己找到兩類缺陷（見 §4） |
| 修正版（解析修補）0 報告 | **成立**：3 種子×120 s×2 種語料＝6 次，ASan／UBSan 錯誤 0、crash／timeout／OOM 0、`rc=0` |
| 修正版（解析修補＋`SO_PEERCRED`／`TracerPid` 閘）0 報告 | **成立**：3 種子×120 s，0 報告，且 fuzz 確實穿過身分閘（`reached_end` 72k–85k） |
| 有效性（fuzz 真的走到組 argv 之後） | **成立**：修正版 A `reached_end` 68,656–206,249（門檻 ≥1,000） |
| 輸出存檔 | **完成**：stdout／stderr、`-print_final_stats`、`cov:`／`ft:`、crash 輸入、覆蓋率報告皆在 `logs/`、`artifacts/` |

**限定**：0 報告僅代表「在 120 s×3 種子×本 harness（只含解析層）」之內；不是無缺陷證明（§6）。**我承認兩項過程缺失並已留痕**：(1) v1 的修正版 9 次全部因我的 harness 洩漏記憶體而 OOM，判 INVALID，修正 harness 後以 v2 全部重跑；(2) 增補 A 是看到首批紅對照後才加的（事後增補）。

## 2. 凍結（先於任何執行寫入；`FREEZE.md`，SHA-256 見 `corpus.sha256`、`src.sha256`）

- 工具：clang 18.1.3；`-g -O1 -fno-omit-frame-pointer -fsanitize=fuzzer,address,undefined -fno-sanitize-recover=undefined`（需先 `apt-get install libclang-rt-18-dev` 才有 libFuzzer／ASan 執行期；已裝）。
- 受測：紅對照 `src/red_f8d-original.c`（R01 `f8d-fuzz.c`＝`v2/f8d.c`＋解析後 `_exit` 出口）；修正版 A `src/fixed_f8d-parserfix.c`（解析修補）；修正版 B `src/gate_f8d-fixed.c`（再加 `SO_PEERCRED`＋`TracerPid` 閘）。
- Harness（`harness.tmpl.c`＋`gen.py`）：**不改解析邏輯**，只把 `recvmsg`、`/proc/<T>/{cmdline,environ,status}`、`_exit`、`dprintf`、`getsockopt(SO_PEERCRED)` 換成 fuzz 可控的版本，並在原 `FUZZ` 出口加計數器。輸入第 0 位元組選 tracer 環境變數數量 {5, 70, 400, 4000}（缺陷 ① 需 >約 60 個），其餘為 client 訊息。
- 語料：`corpus/` 13 個種子（含 `elen_big`、`elen_max` 兩個觸發缺陷 ② 的種子）；`corpus_clean/` 11 個（移除前述兩個，增補 A）；字典 `f8d.dict`。
- 預算：種子 S∈{1,2,3}；每次 `-max_total_time=120 -max_len=2048 -use_value_profile=1 -detect_leaks=0 -dict=f8d.dict`；紅對照 A（完整選擇器）、B（`FZ_ONLY_SMALL=1` 隔離缺陷 ②）、C（乾淨語料、`-fork=1 -ignore_crashes=1`）；修正版跑滿 120 s。
- 判準（凍結）：紅對照必須報錯，否則 harness INVALID；修正版 0 錯誤／crash／timeout／OOM；`reached_end ≥ 1000`；閘版 `reached_end=0` 則該格 INVALID。

## 3. 過程缺失與增補（誠實紀錄）

1. **增補 A（事後）**：首批紅對照 A／B 各 3 次都在 **7 個輸入內**報錯，因為凍結語料裡的 `elen_big`／`elen_max` 種子本身就含缺陷 ② 的觸發輸入——這證明 harness 能報錯，**不證明覆蓋導向 fuzz 自己找得到**，也沒展現缺陷 ①。故在看到結果後加入「乾淨語料紅對照 C」與「乾淨語料修正版 `fixedC`」（寫在 `FREEZE.md` 增補 A，執行前）。
2. **增補 B（harness 缺陷，工具錯誤留痕）**：v1 的 `fixedA`／`fixedC`／`gateB` 共 9 次全在 11–24 s 以 `rc=71`（libFuzzer `out-of-memory`，RSS >2048 MB）終止，**沒有一次跑滿**。原因是原版 `handle()` 每次呼叫配置 64 KB＋128 KB 緩衝與 `calloc` 陣列而不釋放（真 daemon 每連線 fork 後 `_exit`，故不是 daemon 缺陷），harness 在單一行程重複呼叫而累積。依判準這 9 次 **INVALID**，既不算通過也不算失敗。修法：包裝 `malloc/calloc/realloc/free`，每次輸入結束（含 `longjmp` 提前離開）全部釋放，仍使用 ASan 配置器；不改受測原始碼。v1 全部輸出保留在 `v1/`（含 `v1/analysis-v1.txt`）。**v2 把全部 12 組重跑**，下面所有數字皆為 v2。
3. 一次 8 秒的煙霧測試（seed 9，不計入結果）用來確認 v2 不再 OOM（`calls=24434 reached_end=17535`）。
4. `analyze.py` 第一版把每個 crash 檔重放 3 次，在約 260 個檔下逾時，改為每檔重放 1 次後才完成；沒有改變任何數據。我曾以 `pkill -f analyze.py` 停掉自己啟動的該逾時程序（明確只匹配我自己的腳本名；僅此一次）。

## 4. 紅色對照結果（修正前版本；v2；`analysis.txt`）

| 階段 | 種子 | 時間 | 結果 |
|---|---|---|---|
| A（完整選擇器，凍結語料 13 檔） | 1／2／3 | 0.3／0.3／0.2 s、7 個輸入 | 皆 `stack-buffer-overflow READ in split0 ← handle`（缺陷 ②） |
| B（`FZ_ONLY_SMALL=1`） | 1／2／3 | 0.2／0.3／0.3 s、7 個輸入 | 同上 3/3 |
| **C（乾淨語料 11 檔、fork 模式持續 120 s）** | 1 | 120.1 s | crash 檔 241：**`heap-buffer-overflow WRITE in handle`（缺陷 ①，argv 陣列溢位）193**、`stack-buffer-overflow READ in split0`（缺陷 ②）48 |
| | 2 | 120.7 s | 237：① 204、② 32、無法重放 1 |
| | 3 | 120.4 s | 262：① 235、② 23、無法重放 4 |

判讀：
- **判準 1 與 1C 成立**：三個種子在**不含任何觸發種子的乾淨語料**下，覆蓋導向 fuzz 於 120 s 內自行找到缺陷 ① 與 ②，與 R01 手寫突變 fuzzer 找到的兩類相同（R01 報告 899／1074 筆）。缺陷 ① 的觸發來自輸入首位元組選擇的 70／400／4000 個 tracer 環境變數——即**非惡意、僅需環境變數多**即可觸發，與 R01 的描述一致。
- `無法重放` 的 1–4 個 crash 檔／種子（約 0.4–1.5%）在單獨重放時不再報錯（`FZ_STATS calls=1`、無 ASan 輸出）。我**沒有查明原因**（可能與 fork 模式的累積狀態或 ASan 隔離區有關）；它們不影響結論，但我不宣稱已分類全部 crash 檔。
- 與 R01 的 ASan 結論一致，且本件由**不同的 harness、不同的 fuzzer（覆蓋導向）**獨立重現，唯 harness 由我改寫自 R01 原始碼，並非完全獨立於 R01 的程式碼。

## 5. 修正版結果（v2，皆 `rc=0`、跑滿約 121 s；`analysis.txt`）

| 版本／語料 | 種子 | 執行次數 | `cov` | `ft` | 語料 | `reached_end` | ASan／UBSan／crash／timeout／OOM |
|---|---|---|---|---|---|---|---|
| 修正 A／13 檔 | 1 | 125,132 | 50 | 1870 | 400 | 86,528 | 0 |
| | 2 | 98,188 | 50 | 1826 | 383 | 68,656 | 0 |
| | 3 | 119,387 | 50 | 1859 | 369 | 84,821 | 0 |
| 修正 A／11 檔（乾淨） | 1 | 301,974 | 50 | 1871 | 378 | 206,249 | 0 |
| | 2 | 183,860 | 50 | 1862 | 395 | 131,959 | 0 |
| | 3 | 248,858 | 50 | 1908 | 414 | 169,430 | 0 |
| 修正 B（含身分閘）／13 檔 | 1 | 214,335 | 53 | 2009 | 461 | 84,573 | 0 |
| | 2 | 194,358 | 53 | 2008 | 461 | 72,316 | 0 |
| | 3 | 214,281 | 53 | 2019 | 433 | 78,463 | 0 |

- **判準 2 成立**：修正 A 兩種語料 6 次、修正 B 3 次，全部 0 報告。**判準 3（有效性）成立**：`reached_end` 遠大於 1,000；修正 B 的 fuzz 以 `-use_value_profile=1` 猜中 `T=1234` 而穿過身分閘（`reached_end` 約為執行次數的 36–40%）。
- 覆蓋率：`cov`（邊覆蓋）在 6 次修正 A 皆為 **50**、修正 B 皆為 **53**，**早期即飽和**；`-print_coverage=1` 重放最終語料（`logs/coverage-fixedA-s1.txt`、`coverage-gateB-s1.txt`）：`handle` 23／87 邊、`split0` 13／28、`slurp`（假）7／29、`LLVMFuzzerTestOneInput` 7／13；未覆蓋者包含 `main`、`chld`（FUZZ 出口之後的 fork／exec／ppoll 迴圈，**不在範圍**）與 harness 自己的分支。**我沒有逐行把「範圍內未覆蓋」與「範圍外」拆開量化**，所以不給「範圍內覆蓋百分比」。
- 修正 B 每秒執行數與修正 A 不同（1,600–1,770 vs 810–1,030 或 2,000–2,500）受三條串流並行與語料長度影響，**不可比較、不是效能數據**。

## 6. 界限

1. **只覆蓋解析層**（`recvmsg` 之後到 argv 組裝完成）；不含 `fork`／`execv`／`ppoll`／`waitpid`、`main` 的 accept 迴圈、`cmsghdr`／SCM_RIGHTS 解析（harness 令 `msg_controllen=0`）、aarch64／Bionic ABI、真正的 `/proc` 讀取。
2. **覆蓋導向仍是 120 s×3 種子**；`cov` 早期飽和說明這個小解析器的輸入空間在本 harness 下被迅速窮盡，但不能排除需要更長、更結構化輸入的缺陷。
3. ASan 對「棧上 `buf[1<<17]` 內、讀過有效長度 n 但未越過整個陣列」的未初始化讀取**不報**；未使用 MSan。
4. harness 把 tracer 的 cmdline／environ 合成為固定模板（環境變數內容固定為 `Vn=yyyyyyyyyy`）；真實 tracer 的 argv／environ 的變化（超長值、無 `=`、內含非 UTF-8）**未被 fuzz**（由輸入控制的只有 client 訊息與環境變數數量）。
5. 修正版 B 只驗「閘的實作無記憶體錯誤、可被穿過」，**不驗閘的語意**（confused deputy 是否被擋）；語意驗證仍靠 R01 的紅對照（偽造 T → `rc 125`）。
6. 受測原始碼來自 R01 的**修正版副本**；我未重建 R01 的功能測試或計時（R01 自述未重跑，`未驗證`）。
7. 無法重放的 crash 檔（§4）未查明。
8. 非計時；未持 `.bench.lock`；結論不含任何效能主張。

## 7. 補存：Rust 版 fuzz 的 panic 計數（回應 Haiku H1R2-7）

`s3/rust/`：`f8parse.rs`（約 35 行，解析＋組 argv 的 Rust 移植，不 fork／exec）、`fuzz.py`（R01 的突變 fuzzer 複本）、`dummy.c`、`rust.sha256`；輸出 `summary.txt`、`stat-{idiom,naive}-s{1,2,3}.txt`、`stderr-*.log`（含 panic 訊息位置 `f8parse.rs:16:39`＝直譯 C 的 `&rest[..elen]`）、`fuzzer-stdout-*.log`。這次重跑（2002 則／種子）：

| 版本 | 種子 1 | 種子 2 | 種子 3 |
|---|---|---|---|
| 慣用（`.get(..elen)`） | ok 1086／err 916／**panic 0** | 1063／939／**0** | 1107／895／**0** |
| 直譯 C（`&rest[..elen]`） | 1086／776／**140** | 1040／852／**110** | 1076／794／**132** |

與第二輪未存檔的結果（146／110／132）**接近但不完全相同**：`fuzz.py` 的 `mutate` 內含 `os.urandom` 且 dummy tracer 的 pid 每次不同，所以不可逐位元重現；結論（慣用 0、直譯 C 約 110–146 次／2002）不變。stderr 中 `panicked` 行數可核對（seed 1 直譯版 140 行）。

## 8. 重現指令

```
cd $F8X/work/R07/s3
apt-get install -y libclang-rt-18-dev          # 一次性
python3 gen.py
for n in red fixed gate; do clang -g -O1 -fno-omit-frame-pointer -fsanitize=fuzzer,address,undefined \
   -fno-sanitize-recover=undefined -DFUZZ -o fz_$n h_$n.c; done
./run2.sh red & ./run2.sh fixed & ./run2.sh gate &     # 約 7 分鐘；輸出在 logs/、artifacts/
python3 analyze.py > analysis.txt                      # crash 分類與統計
./fz_fixed -runs=0 -print_coverage=1 -detect_leaks=0 artifacts/fixedA-s1/corpus
```
v1（作廢的 OOM 批次）：`v1/logs`、`v1/artifacts`、`v1/analysis-v1.txt`；舊腳本 `runall.sh`、`runC.sh` 為 v1 所用，保留供稽核。

## 9. 對 CA-1 GO 條件的意見

Fable 裁決的第 3 條（覆蓋導向 fuzz 在凍結語料與時間下 0 報告，且紅對照必須報、輸出存檔）**在上述界限內滿足**。建議把 `s3/` 的做法固定為 CA-1 每次修改解析層前後必跑的 CI 步驟（雲端 x86 即可，不需手機），並在解析面增加欄位時**重新凍結語料與預算**；若解析面新增不可信格式（JSON 控制訊息等），依 LP-2 重開 Rust 的評估。
