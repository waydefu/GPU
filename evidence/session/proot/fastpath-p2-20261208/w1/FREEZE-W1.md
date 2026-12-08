# W1 重播凍結說明（2026-12-08 11:2x，任何 P2 效能資料產生前）

依 `docs/F8-FASTPATH-P2-DESIGN-20261208.md` §3「效能」，以下補足計算細節，之後不改。

## 樣本
- `extract.py`（sha256 `75e46c5d…`）從近 21 天 Claude Code 主會話抽 Bash 指令：單行、≤300 字元、工作目錄在 `/root/projects/` 下且存在、開頭是唯讀類指令（git 唯讀子命令、rg、grep、find、ls、wc、cat、head、tail、sed -n、stat、du、file、sort、uniq、python3 -c、tree），排除重導向、寫入類指令、命令替換、迴圈、here-doc、網路、裝置、`/data`、`/proc`、`/tmp` 等。共 797 條（`cands.json` `1ca48021…`）。
- **與設計的差異（事前記錄）**：設計寫「排除寫入 /root/projects 以外者，於拋棄式副本重播」；這裡更嚴格地只取唯讀指令，直接在原 repo 執行、不建副本。門檻不變。
- 以 `random.Random(20261208).sample(sorted, 200)` 抽 200 條：`w1-sample.json` `793ba22e…`。

## 執行
- A 與 B 用**同一份**候選 `f8-offload`、`f8c6`、測試用 `f8d7`（編入 fp）、同一個測試 daemon；唯一差別：B 的 fp 開關目錄有 `bash-enabled`。所以差異只來自 proot-fp＋預載，不含 daemon 或 client 版本差。
- 每條指令依序跑 A、B、B、A，共 20 輪（每條 A、B 各 40 次）；輪與輪之間不重排。
- 資格：第 1 輪的 A 逾時（60 s）或被訊號終止的指令剔除，剔除清單照記；正常結束但 rc≠0 的照常計時與比對。
- 正確性：同一指令所有 A 輸出彼此相同者，B 的 stdout、stderr、rc 必須與 A 相同；A 自己就不穩定的（讀會變動的檔）只計時、不比對，清單照記。任一穩定指令 B≠A → 相容性 FAIL。

## 指標與門檻
- 每條指令 i：`r_i = median(B_i) / median(A_i)`（各 40 次牆鐘）。
- **主要**：`median_i(r_i) ≤ 0.90`；**p95**：`r_i` 的第 95 百分位（最近秩）≤ 1.05。
- 兩者都達 → W1 PASS；任一未達 → W1 未達（依設計裁決為 NO-GO 無淨收益）。
- 描述性：tracer CPU 與 PSS 依設計另量，不影響上式。

## 附記（2026-12-08 11:59:16，仍在任何 W1 資料之前）
- 分析腳本 `analyze.py` sha256 `e9c362a0c71311ec61861b1dc7fa49497be63929b5c1fd3abf513fcfcba9d511`：照上文計算；以合成資料自測（全快 20% → PASS；一筆 B 輸出不同 → correctness FAIL、exit 1）。

## 附記 2（2026-12-08 12:04:35，資源與 W2 資料產生前）
- 資源判定（設計 §3「資源」）：`w2res.py`（sha256 `73d264e1dd73435d2b71b098dd19e42b1d3696bf84ebd91e539b88414bdc92a0`）6 條固定指令各 ABBA×n=10。tracer CPU 以 100 Hz tick 計，每條取 A、B 中位數；只有 A 中位數 ≥ 5 tick 的指令計算比值（太短的量不到，記 null 不記 0），**這些比值的中位數 ≤ 1.10** 才過。PSS 增量＝(B tracer PSS 中位數＋B shell PSS 中位數)−(A 同上)，**每條指令都 ≤ 8192 kB** 才過。
- W2 牆鐘倍率只描述、不判定。
