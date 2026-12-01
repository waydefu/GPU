# DP-01 FREEZE（S4 修訂範本；取代 `dp01-FREEZE.template.md`）
# 填寫規則同原範本：在看到任何 DP-01 資料之前填好、計算 sha256、把雜湊記錄在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。
# 本版把成本模型（>0.6）、假說庫（>0.85）、R03 舊版（<1.25×）三處不一致的門檻合併成單一版本（Fable 裁決 §2.6）。

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：電源模式＝平衡；螢幕亮、未鎖；Stable `:1` PID＝（記錄，結束時再核對不變）

## A. 唯一判決門檻（dp01-run.s4.sh 檢查下列每個 key 是否存在）
# 判決量只有一個：實驗副本 fast9+09c 的 git status 牆鐘，同核(S2) 對 未綁(U)。
E2E_GAIN_MIN=1.25            # 每輪比值 R_i = wall(U)/wall(S2)；等價於 S2/U <= 0.8
E2E_GAIN_ROUNDS_MIN=3        # ROUNDS=4 中至少 3 輪 R_i >= E2E_GAIN_MIN，且 4 輪 R_i 的中位數 >= E2E_GAIN_MIN
POS_BURN_SLOWDOWN_MIN=1.2    # 陽性對照 wall(wl-pos-burn)/wall(S2) >= 1.2，否則整包 INVALID（harness 看不到退化）
CROSS_CLUSTER_RED_MIN=1.0    # 應紅：wall(X26)/wall(U) >= 1.0；不成立 → 綁核疑未生效，相關格 INVALID
NATIVE_CONTROL_TOLERANCE=0.10 # 不應變：原生 git status 三配置差異 <= 0.10；超過 → 記「綁核本身改變原生成本」並扣除

## B. 判讀（先寫死，二元，無灰區）
- D3 進入 DP-E2E：A 的前兩列成立且陽性對照有效、應紅成立。
- D3 永久關閉：E2E_GAIN 不成立（任何 INVALID 不重判、不補跑；整包最多一次授權重跑）。
- 舊的 0.6–0.85「弱」灰區刪除；它不是門檻而是敘述。
- GUI 延遲退步 >5%、5 分鐘持續單核 >85 °C 或頻率被砍 >20% → 否決（維持 ADR V4）。

## C. 診斷量（不決定 D3；只報告，不得用來推翻 A 的判決）
- C1 stop 比值：mechbench `ptrace-secc` 同核 p50 ÷ 未綁 p50（原 SAME_VS_UNPINNED_STOP_RATIO_MAX 降為診斷）。
- C2 W：`pipepp` 跨核 p50；≥10 µs / ≤4 µs / 其間，僅作 H-O8 旁證。
- C3 自旋重現（Fable §2.5）：r_spin = p50(`ptrace-secc-spin`) ÷ p50(`ptrace-secc`)，於 (2,3) 與 (2,6) 兩個跨核放置，每輪各一。
SPIN_EFFECTIVE_MAX=0.70      # r_spin <= 0.70（≥3/4 輪）→ 自旋有效（DroidDeck 型：只省一次喚醒，理論 ≈0.5–0.6）
SPIN_INEFFECTIVE_MIN=0.95    # r_spin >= 0.95（≥3/4 輪）→ 自旋無效（SPIN-01 型）；其間＝部分
  兩者同時記錄 `scaling_cur_freq`，不以任何一方為真。
- C4 H-FREQ 判別（Fable §2.5）：
FREQ_RATIO_MIN=1.15          # r_freq = mean(cpu2 freq @S2) ÷ mean(cpu2,cpu3 freq @X23) >= 1.15 → 同核確實被調得更高
BURN_RECOVER_MAX=0.85        # r_burn = wall(wl-x23-burn) ÷ wall(X23)（兩核各放 nice-19 燒核維持高頻）<= 0.85
BURN_NORECOVER_MIN=0.95      # r_burn >= 0.95
  H-FREQ 支持：r_freq >= FREQ_RATIO_MIN 且 r_burn <= BURN_RECOVER_MAX；
  H-FREQ 否決：r_burn >= BURN_NORECOVER_MIN（高頻維持下跨核仍慢＝與調頻無關）；其餘不確定。
  若 H-FREQ 支持：同核的收益含調頻成分，且調頻成分可由「保持兩核高頻」取得，記入 ADR；不改 A 的判決。
- 單位／來源：頻率來自 `freq.tsv`（`dp01-freq.sh`），讀不到寫 `null`，null 不算 0；wall 取 `bench.py` 的 git status 項目逐輪中位數。
- 原生對照以 18 輪 × 3 配置的中位數與 bootstrap 95% 信賴區間判讀；區間跨越 ±NATIVE_CONTROL_TOLERANCE 時記「不確定」，不記「不變」。

## D. 與舊範本的差異（供 Haiku H2 複核）
| 項目 | 舊 | S4 |
|---|---|---|
| 主判準 | 同核 stop p50 ≤0.6 且 git status S2/U ≤0.8；推翻 >0.85；0.6–0.85 弱 | 僅 git status wall(U)/wall(S2) ≥1.25（≡ S2/U ≤0.8），≥3/4 輪且中位數成立；二元 |
| STOP_RATIO | 門檻 | 診斷 C1 |
| WALL_RATIO_MAX=0.8 | 門檻 | 改寫為 E2E_GAIN_MIN=1.25（同義） |
| 陽性對照 | 在判讀段落（1.2×） | 升為 key POS_BURN_SLOWDOWN_MIN |
| 自旋、頻率 | 無 | C3、C4（診斷） |
| 新增格 | — | X23（跨核同叢集、雙綁）、wl-x23-burn |
