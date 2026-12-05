# 任務帳本 v2：邊界與結果欄位的定義與門檻（2026-12-05 凍結）

- 承接 [v1 結果](../task-ledger-20261205/RESULT.md)：以動作推邊界 FAIL，改由使用者訊息的文字判斷。使用者 2026-12-05 核准一次補齊，範圍只含 Claude Code。
- 本檔在任何模型判定、任何 GitHub 查詢之前提交。之後不改。

## 一、任務邊界 v2

1. **程式先濾掉不是人打的回合**，直接標「否」，不交給模型：訊息開頭（去掉空白後）是 `<system-reminder>`、`<bash-input>`、`<local-command`、`<task-notification>`、`<command-name>`，或 `This session is being continued`。
2. **其餘交給模型**：固定用 haiku，輸入只有會話代號、回合序號、時間、訊息前 160 字；提示詞固定為 [`boundary_prompt.txt`](boundary_prompt.txt)，一字不改。每個會話的第 1 回合不判。
3. **任務**：模型標「是」的回合開始一件新任務；另保留 v1 的兩條：會話結束、下一回合 `scope: "new_task"`。v1 的「`merged`／`deployed` 後關閉」取消。

**驗收**：考題是 v1 的 [`LABELS.tsv`](../task-ledger-20261205/LABELS.tsv)（214 列，「是」30 個）。模型看不到標記檔（派工時只給題目檔，並寫明不得開其他檔案；這一點無法由程式強制）。
- **門檻：precision 與 recall 都 ≥ 0.80 為 PASS**，否則 FAIL。只跑一次；輸出列數不對或格式錯誤判 `INVALID`，可重派一次並留下第一次的輸出。
- PASS 才套用到全部歷史。FAIL 就不切任務，記分板以回合與會話為單位，不調門檻、不改標記、不換提示詞重試。
- 已知弱點：標記者只有 Claude 一位；出題者與考生是同一家模型，可能有共同偏好。

## 二、結果欄位（以 PR 為單位，只讀 GitHub）

PR 與會話的對應取自會話檔的 `pr-link` 紀錄（PR 編號、repo、時間）。

| 欄位 | 定義 |
|---|---|
| `merged` | PR 已合併 |
| `ci_never_failed` | 該 PR 所有 commit 的 check run 沒有任何一個結論是 `failure`／`timed_out`／`cancelled`／`action_required`。完全沒有 check run 為 `null`。取代 v1 的 `ci_first_pass`（「第一次推送」從 API 判不出來） |
| `reverted` | 合併後 7 天內，同 repo 有標題以 `Revert` 開頭且內文或標題提到這個 PR 編號或其 merge commit 的 PR 或 commit |
| `fixed_after` | 合併後 7 天內，同 repo 另一個已合併 PR 同時滿足：標題符合 `^(fix|hotfix)\b`（不分大小寫）或含「修正」「修復」「勘誤」「erratum」；且與本 PR 至少共同改到一個**非樞紐檔** |
| `reworked` | `reverted` 或 `fixed_after`。合併未滿 7 天為 `null`；未合併為 `null` |

**樞紐檔**：在該 repo 納入分析的已合併 PR 中，被 ≥ 20% 的 PR 改到的檔案（例如 `HANDOFF.md`）。門檻 20% 先定，不看結果調整。

`fixed_after` 是啟發式，沒有人工標記可驗證正確率；報告必須寫明「未驗證」，並列出命中的 PR 對數供人工抽看。單元測試要有應紅對照：只共同改到樞紐檔不算；超過 7 天不算；標題不符不算。

查不到（權限、repo 不存在、API 失敗）一律 `null` 並記原因，不寫 `false`。私有 repo 的內容不進 repo，只發布彙總數字。

## 三、資源取樣

`core-src/claude-hooks/f8-resource-sample.sh`：在 `UserPromptSubmit` 與 `Stop` 各寫一列到 `~/.local/share/f8-ledger/resources.jsonl`（時間、會話、可用記憶體、CPU 與 GPU 溫度區最大值、loadavg）。電量非 root 讀不到，固定 `null`。PRoot 內的 loadavg 與 `/proc/stat` 可能不是實機值，使用前要另行查證。

## 四、其他三項沒有門檻

每會話固定成本拆解、題庫整理是盤點性質，照實報數字與來源；找不到就寫找不到。
