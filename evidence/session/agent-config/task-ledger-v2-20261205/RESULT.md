# 任務帳本 v2：結果（2026-12-05）

- 定義與門檻：[`FREEZE.md`](FREEZE.md)（`16cd9a7`，在模型判定與 GitHub 查詢之前提交）。
- **結論：邊界 v2 FAIL，不切任務；量測單位定為回合、會話、PR。PR 結果欄位可用，其中 `fixed_after` 已知有誤判。資源取樣已上線。**

## 一、任務邊界 v2：FAIL

haiku 依固定提示詞判 202 題（另 12 題由程式直接標「否」），只跑一次，輸出格式正確。答案 [`boundary-answers-haiku.tsv`](boundary-answers-haiku.tsv)，計分 [`boundary-validation.txt`](boundary-validation.txt)。

| 指標 | 結果 | 門檻 |
|---|---|---|
| precision | 0.818（11 個「是」中 9 個對） | 0.80 |
| recall | **0.300**（30 個人工邊界抓到 9 個） | 0.80 |

依凍結規則不調門檻、不換提示詞重試。提示詞裡「拿不準時標 N」可能壓低了 recall，這是事後推測，沒有驗證。兩種方法（動作、文字）都對不上人工標記，且人工標記只有一位標記者，所以也不能排除是標記本身不穩；「任務」在這裡不是可靠的量測單位。

## 二、PR 結果欄位

程式 [`scripts/f8_ledger_outcomes.py`](../../../../scripts/f8_ledger_outcomes.py)（sonnet 子代理實作，`3ad29ba`），測試 28／28，含三項應紅對照。主代理複核：重跑測試通過；程式只發 `GET`；彙總數字與逐列輸出一致。沒有另派獨立審查。

實跑：5 個 repo、130 個 PR，約 14 分鐘，無 API 錯誤。私有 repo 只列代稱。

| repo | PR | 已合併 | CI 從未失敗（是／否／無 CI） | 被 revert | `reworked`（是／否／未滿 7 天或未合併） |
|---|---|---|---|---|---|
| waydefu/GPU | 75 | 73 | 43／3／29 | 0 | 3／30／42 |
| private-1 | 4 | 4 | 4／0／0 | 0 | 0／2／2 |
| private-2 | 2 | 2 | 0／2／0 | 0 | 0／2／0 |
| private-3 | 3 | 3 | 2／1／0 | 0 | 0／0／3 |
| private-4 | 46 | 43 | 17／29／0 | 0 | 0／0／46 |

**`fixed_after` 不可直接引用。** 抽看 waydefu/GPU 的命中對，#76→#83 是誤判：#83 的標題含「修正」二字，但它是同一系列的後續工作，不是修 #76 的缺陷。16 對裡有 12 對集中在 #76–#83 這一串。另外樣本小的 repo 幾乎每個檔案都達到 20% 而被當成樞紐檔（private-3 有 119 個）。這個欄位照凍結定義實作了，但沒有人工標記可算正確率，目前只能當「待人工抽看的候選」。

可用的是 `merged`、`ci_never_failed`、`reverted`。

## 三、資源取樣

`core-src/claude-hooks/f8-resource-sample.sh`，離線測試 8／8。2026-12-05 18:40 依使用者授權裝進 `~/.claude/settings.json` 的 `UserPromptSubmit` 與 `Stop`（備份 `settings.json.pre-resource-hook-20261205`）。hook 約 0.1 秒返回，取樣在背景完成；已確認實際觸發並寫入。電量非 root 讀不到，固定 `null`；PRoot 內的 loadavg 是否為實機值未查證。

## 四、第一次呼叫的固定成本

sonnet 子代理的唯讀盤點，全文 [`first-call-breakdown.md`](first-call-breakdown.md)。各類別 token 是字元數擬合的估算（擬合與驗收同一批樣本），合計與實測輸入相差 5% 內；樣本只有 4 個主會話、3 個子代理。

- 主會話開場 83.7k–96.5k（實測）。最大的幾塊：已載入的 MCP 工具定義 16–22k、內建工具 13–16k、內建系統提示 11–13k、技能清單 7.6–10.3k、使用者的規則檔與記憶 9–14k。
- 子代理開場：限定工具的 `f8-implementer`／`f8-reviewer` 19.0k、22.1k；`general-purpose` 56.4k。差距來自完整的 MCP 工具定義與技能清單。
- `settings.json` 已有 17 項 `skillOverrides: name-only`，但取樣會話的開場仍帶完整描述；原因未查。

## 五、固定考題

研究用的 37 題（含當時凍結的標準答案與評分程式）與 25 題保留題都找到了，原件在會話暫存區，已複製到手機本機 `~/.local/share/f8-ledger/exam/`。題目是使用者的真實請求，不進 repo。

這份題庫測的是「模型把請求判讀成類型、風險、大小、是否寫入」的準確度，**不能測任務有沒有做對**。

## 本次派工實測

| 工作 | 模型／類型 | token | 時間 |
|---|---|---|---|
| 邊界判定 | haiku／general-purpose | 90.8k | 79 s |
| 題庫整理 | sonnet／general-purpose | 88.6k | 69 s |
| 固定成本拆解 | sonnet／general-purpose | 147.1k | 275 s |
| 結果欄位程式 | sonnet／f8-implementer | 57.8k | 1,030 s（其中約 14 分鐘是實跑查 GitHub） |

三個唯讀工作用了 `general-purpose`，依第四節每個開場多帶約 3.5 萬 token；這是主代理選錯類型。
