# 調度核心：現況基準與規劃（2026-12-05）

- 前提：[`VISION.md`](../VISION.md)。範圍只含 Claude Code，優先只為這支手機。
- 依據：[盤點](../evidence/session/agent-config/ledger-inventory-20261205/INVENTORY.md)、[帳本 v1](../evidence/session/agent-config/task-ledger-20261205/RESULT.md)、[帳本 v2](../evidence/session/agent-config/task-ledger-v2-20261205/RESULT.md)。本檔的數字都出自這三份，量測期間 2026-11-10 至 12-05，皆非凍結量測。
- 本檔是規劃，不是授權：每個實驗與每次改現役設定都要另外經使用者同意。

## 一、現況基準

| 目標 | 指標 | 現況 | 可信度 |
|---|---|---|---|
| Token 轉化率 | 每次 API 呼叫帶的上下文 | 主會話約 375 k、子代理約 178 k | 量測 |
| | 主會話開場 | 83.7 k–96.5 k | 量測，4 個樣本 |
| | 子代理開場 | 限定工具 19–22 k；`general-purpose` 56 k | 量測，3 個樣本 |
| | 輸入側組成 | 快取讀取占 98% 以上 | 量測 |
| 工作效率 | 人類回合 | 1,123 個；其中 16% 是「少於 20 字、回答上一輪提問」 | 量測；後者是純核准的上限估計 |
| | 工具結果出錯 | 3.2% | 量測 |
| 工程品質 | CI 從未失敗（waydefu/GPU，有 CI 的 46 個 PR） | 43／46 | 量測 |
| | 被 revert | 130 個 PR 中 0 個 | 量測 |
| | 事後修正 | 量不準（啟發式有誤判） | 不可引用 |
| 執行精確度 | 沒有指標 | — | 缺 |
| 調度 | 思考程度 | opus 子代理 99.8% 在 `high` 以上；`low` 共 6 次 | 量測 |
| | 要求與實際模型 | 30 種組合全部一致 | 量測 |

兩個缺口決定了下面的順序：**「做對了沒」沒有指標**，以及**歷史裡幾乎沒有便宜配置的資料**。

## 二、槓桿，依量到的大小排列

| # | 槓桿 | 量到的規模 | 現在知道多少 |
|---|---|---|---|
| L1 | 每次呼叫的上下文長度（會話多長才壓縮或換新） | 主會話快取讀取 5,451 M，占全部的三分之二 | 不知道縮短後品質變不變 |
| L2 | 思考程度與模型 | opus `xhigh` 約 15,000 次呼叫 | 設定怎麼生效已由官方文件確定（三之一）；降一級會不會過關仍不知道 |
| L3 | 子代理的類型與大小 | 開場差 3.5 萬；13 個 opus `xhigh` 實作代理占子代理總量約 34% | 類型的差距已量到；大代理該不該拆不知道 |
| L4 | 開場固定成本 | 可調的部分約 40–55 k（MCP 工具、技能清單、規則檔、連接器） | 哪些連接器與技能實際有用到，還沒對照使用紀錄 |
| L5 | 人工核准的回合 | 上限 16% | 哪些核准是必要關卡，由使用者定 |

L1、L2 最大，但都要實驗才知道能動多少；L3、L4 小一些，但現在就能動。

## 三、調度核心的形狀

原則 1 決定分工：能算的用程式算，模型只做程式做不到的判斷，而且每個模型判斷都要有量得出來的正確率。

| 決策 | 誰決定 | 依據 |
|---|---|---|
| 並行上限、能不能派外部 CLI | 程式 | 即時記憶體與溫度（資源取樣）、現有分檔表 |
| 子代理類型 | 程式 | 工作需不需要寫入、需不需要 MCP；工具白名單越小越省 |
| 模型與思考程度 | 查表 | 初始值依官方文件（三之一）；之後換成「工作類別 × 配置」的實測過關率與成本，由帳本定期更新 |
| 工作類別（類型、大小、是否寫入） | 模型 | 37 題題庫可量正確率 |
| 風險與品質治理 | 程式 | 事後看碰了哪些路徑、diff 多大、有沒有發布；不用模型自評（實測 opus 漏判 11／14） |
| 何時壓縮、換會話、中止代理 | 程式 | 上下文長度、呼叫次數、資源變化的門檻；門檻由實驗定 |
| 任務怎麼拆 | 模型 | 沒有確定性做法；先不自動化，只記錄結果 |

落地方式沿用 [#95](https://github.com/waydefu/GPU/issues/95) 的薄層：一支本機指令，輸入請求與現況，輸出一份簡短的建議配置。它只給建議，不取代紅線 hook。發布安全（[#99](https://github.com/waydefu/GPU/issues/99)）併入品質治理那一列，改用精簡做法：`pre-push` 掃描擋外洩，審查放在部署到現役工具之前。

## 三之一、官方文件已定的規則（2026-12-05 查證，不需實驗）

來源：[sub-agents](https://code.claude.com/docs/en/sub-agents)、[model-config](https://code.claude.com/docs/en/model-config)、[effort](https://platform.claude.com/docs/en/build-with-claude/effort)。前兩頁的下列各條已逐條對過原文；第三頁只經一個代理讀過，未複核。

| 規則 | 對本機的意思 |
|---|---|
| 子代理 frontmatter 可設 `effort:`；未設時依序取 `CLAUDE_CODE_EFFORT_LEVEL`、派生者的 effort、`CLAUDE_CODE_SUBAGENT_EFFORT`、會話 effort，而會話 effort 換模型時不沿用 | 四個 `f8-*` 代理都沒設 `effort:`，所以 opus 代理的 `high`／`xhigh` 是繼承來的，不是逐工作決定的 |
| 子代理模型依序取：每次呼叫的參數、frontmatter `model:`、`CLAUDE_CODE_SUBAGENT_MODEL`、主會話模型 | 查表的結果要落在「每次呼叫的參數」這一層才蓋得過定義檔 |
| 5.5 系列與 Fable 5.2 在 Claude Code 的預設是 `medium`；使用者設定的頂層 `effortLevel` 對這些模型無效，思考程度按模型存在 `modelSettings` | 要改主會話預設得改 `modelSettings`；頁面沒有給這個鍵的 effort 寫法範例，動手前先在本機用 `/effort` 設一次再看檔案怎麼存 |
| Haiku 5.5 的 prompt 超過 100K 時單價較高；effort 頁說它在 `low` 容易跳過搜尋與檢查 | 大上下文的工作不假設 haiku 最省；要做檢查的 haiku 工作從 `medium` 起 |
| 1M 模型預設在約 400K 壓縮（實際約 367K 動手）；子代理可設 `autoCompactWindow`（100K 以上） | 與量到的主會話平均 375 k 一致；L1 有現成的設定入口，不必自己做壓縮機制 |
| `skillOverrides` 不影響插件技能 | 本機 17 項 `name-only` 沒生效，可能是這個原因（推論，未在本機驗證） |

官方沒有思考程度對品質、token、延遲的數字，也沒有 haiku 對 sonnet 子代理的品質比較；社群只找到一篇小樣本實測，只能當假說。所以 E1 仍要做，但範圍縮小：不必再測設定怎麼生效，只測「哪一類工作降一級還過關」。

## 三之二、外部研究對照（2026-12-05）

七個倉庫只經 GitHub API 讀過，沒有 clone、沒有執行；論文只讀 arXiv 摘要頁。標「已複核」的程式碼位置我親自對過原文，其餘是代理的回報。效果數字全是作者自述，量測的模型與基準和本機不同，只當方向。

| 專案 | 做法 | 能用的 | 不能用的 |
|---|---|---|---|
| [Ares](https://github.com/UCSB-NLP-Chang/Ares) | 每一步由訓練過的小模型在 `low`／`medium`／`high` 間選 | 標籤法：每題每檔各取樣數次、由判定器評分，取最低還達標的一檔（`sft/label_efforts.py` 的 `choose_label`，已複核）。直接當 E1 的做法 | 路由器本身要 GPU 訓練 |
| [FlowCompile](https://github.com/UMass-Embodied-AGI/FlowCompile) | 離線量出每個子代理的「模型 × 思考預算」表，剪成 Pareto 集，部署時依約束查表 | 「離線建表、執行時查表」與第三節的形狀相同；Pareto 剪枝可用 | 以截斷 logits 控制思考預算 |
| [BAMAS](https://github.com/chunfenri/BAMAS) | 預算內用整數規劃選模型等級與數量 | 用帳本擬合成本模型 | 它的成功率是手填常數，不是量測 |
| [ToolOrchestra](https://github.com/NVlabs/ToolOrchestra) | 訓練 8B 模型每回合選工具與模型 | 把品質、成本、延遲合成一個數的寫法：答對才扣成本與延遲，且扣分封頂（`generation_quick3.py:1407-1415`，已複核） | RL 訓練、16 張 GPU |
| [DAAO](https://github.com/AutoAgents-ai/DAAO) | 學一個難度值，決定追加幾層 | 「難度只決定追加多少審查」的形狀，改用確定性規則 | 難度估計沒有準確度量測；倉庫無效果數字；效用是 `score - 3*cost`（`benchmark.py`，已複核） |
| [SkillRouter](https://github.com/zhengyanzhao1997/SkillRouter) | 約 8 萬個技能的檢索與重排 | 一個警訊：摘要稱隱藏技能全文會讓路由準確率掉 37–44 點，所以把技能改成只列名稱之前要先量 | 本機只有 40–55 個技能，問題不同；模型要 GPU |
| [AgentSkillOS](https://github.com/ynulihao/AgentSkillOS) | LLM 產生計畫，程式做環偵測與排序 | 「模型提案、程式驗證」的分工 | 逐層呼叫 LLM 的檢索 |

五篇沒有程式碼的論文，編號都存在且與名稱相符：Aragog（arXiv:2511.20975）與 Dyserve（arXiv:2607.02942）是離線選出品質夠的幾組配置、執行時用規則依負載切換，對應「程式依記憶體與溫度選檔位」；Topaz（arXiv:2604.03527）每次路由留一筆可稽核紀錄；MASA（arXiv:2611.40631）的搜尋太重；EdgeAgent（arXiv:2610.03394）改的是本機推理引擎，用不上。

對本規劃的影響：

1. 形狀不變。能用的做法都是「離線量表、執行時由程式查表」；凡是學出來的決策器都要訓練資源，也都要同一份我們沒有的資料——同一題在不同配置下的成敗。E0 仍是第一步。
2. E1 改用 Ares 的標籤法：每題每檔跑數次，取最低達標檔，結果直接就是查表的內容。
3. 記分板（M1）的綜合分數採「達標才計成本」的寫法，不讓便宜但做錯的配置得分。
4. E4 關技能之前，先量「只列名稱」對選技能準確度的影響。

## 四、要先做的實驗

共同規則：門檻先凍結、每個實驗有應紅對照、量不到寫 `null`、FAIL 不重跑到過。

| # | 問題 | 做法 | 回答哪個槓桿 | 成本 |
|---|---|---|---|---|
| E0 | 怎麼判定「做對了」 | 從本 repo 歷史挑 10–15 個有測試的已合併變更，做成「在拋棄式工作樹裡重做、以測試通過為準」的題目 | 全部 | 一次性，中 |
| E3 | 限定工具的代理做唯讀查詢，結果是否與 `general-purpose` 相同 | 同一批查詢兩種類型各跑一次，比答案與 token | L3 | 低 |
| E4 | 關掉沒用到的連接器與技能後，判讀準確度是否不變 | 先用帳本列出 26 天內實際呼叫過的 MCP 與技能；再用 37 題比較前後 | L4 | 低 |
| E1 | 降一級思考程度或模型，E0 的題目還過不過 | 每題在 3–4 種配置各跑數次，取最低達標的一檔（三之二，Ares 的標籤法）；次數與達標門檻先凍結 | L2 | 高（每題每配置數個代理） |
| E2 | 短會話與長會話做同一題，結果與成本差多少 | 同題分別從新會話與長上下文開始 | L1 | 高 |

順序：E0 → E3、E4 → E1 → E2。E3、E4 便宜且結果可以立刻套用；E1、E2 貴，先用 E0 的少量題目試一輪再決定要不要擴大。

## 四之一、已做實驗的結果（2026-12-05）

紀錄與凍結原文：[E0／E1／E3／E4](../evidence/session/agent-config/e1-pilot-20261205/RESULT.md)。

| 實驗 | 結果 | 用在哪 |
|---|---|---|
| E0 | 15 題（另 23 題備用），每題實跑過「改之前必紅、改之後必綠」；判定 1–5 秒 | 之後所有配置比較的題庫 |
| E1 第一輪（測試隱藏） | 通過 2／9；7 次失敗都是需求沒寫明的介面細節（錯誤訊息用字、匯出名稱、函式簽名） | 這種出題法效度不足，不再使用 |
| E1 第二輪（測試可見） | 通過 9／9；opus `high`、opus `medium`、sonnet `medium` 沒有品質差異，token 相差約 14%，耗時 sonnet 約為 opus `high` 的一半 | 規格明確、有測試、300 行內的實作：sonnet `medium` 夠用 |
| E3 | 唯讀查詢兩種代理都全對；全工具代理的 token 是限定工具的 2.85 倍 | 唯讀工作一律派限定工具代理 |
| E4（只做使用統計） | Figma、Gmail、Slides、`claude-artifacts` 等 26 天內 0 次呼叫；技能共 21 次 | 可關的清單；關閉前後的比較未做 |

兩輪 E1 合計 845,711 token（核定上限 500 萬）。最大的一個發現不在配置：**規格寫不寫清楚（介面、驗收條件）對過關率的影響，遠大於換模型或調思考程度。** 派工時把介面與驗收條件寫明，比派更貴的模型有用。

沒量到的：每格只 1 次；更難的工作（跨檔重構、根因診斷、需求模糊）與審查類工作。審查維持 `high`。

## 五、里程碑

| | 內容 | 狀態 |
|---|---|---|
| M0 | 帳本（回合、會話、PR）、資源取樣（含電量）、題庫 | 完成 |
| M1 | 記分板：`scripts/f8_scoreboard.py --weeks N` | 完成 |
| M2 | E0、E3 完成；E4 只完成使用統計 | 部分 |
| M3 | 調度核心 v0：`scripts/f8_dispatch.py --kind K [--failed N]` 現場量記憶體，輸出模型、思考程度、代理類型與並行上限（查表，只給建議、不強制）；記分板加 `dispatches`／`ladder`／`ladder_fit_frac`（以代理類型代替工作類別判斷是否照階梯） | v0 完成 |
| M4 | 用日常工作累積「工作類別 × 配置」的成敗，找出開始失敗的邊界；定壓縮與中止門檻 | 部分（2026-12-08，使用者決定不等資料累積）：`scripts/f8_dispatch_analyze.py` 直接分析既有子代理紀錄與資源取樣；調度核心的所有數值移到 `scripts/f8_dispatch_params.json`，並加上 CPU 溫度門檻（只會降低上限）與各配置的實測成本。成敗邊界仍未量：紀錄裡沒有每次派工的驗收結果 |
| M5 | 回饋：帳本定期重算那張表；品質治理 | `core-src/git-hooks/f8-prepush-scan` 已入庫，未安裝 |

## 六、使用者已決定（2026-12-05）

1. 實驗預算：試跑上限 500 萬 token；之後靠日常工作累積，不另外開大實驗。E2（長短會話）不另外跑，改用帳本既有資料。
2. 人工關卡：日常工作全由代理執行，使用者只驗收與決策。只留四類先問：Stable 紅線、部署或改動現役工具、花錢或不可逆刪除、對外新增公開內容。只適用 Claude Code，正文在手機的 `~/.claude/CLAUDE.md`。
3. 子代理思考程度依官方文件設定：scout、implementer `medium`；reviewer、visual-qa `high`。frontmatter 是否生效要在新會話確認；確認前審查類派工每次都帶 `effort: high`。
4. E0 的題目來源用一個私有 repo，不用 e2e。

- 同日追加：`f8-prepush-scan` 裝在 `waydefu/GPU` 本機 clone 的 `.git/hooks/pre-push`（複本，移除刪該檔）；不堵 `--no-verify` 等繞過路徑；D1 補啟鏈不專門測，等 Termux 自然重啟時觀察；Figma、Gmail、Slides、`claude-artifacts` 四個連接器由使用者在 App 關閉；`fixed_after` 不投入人工標記。
- 階梯符合度基準（11-30 那週，新階梯生效前）：428 次派工，其中 233 次在 ultracode 期間（另計為 `ultra_dispatches`，不拿階梯評）；其餘 195 次中可判定的 189 次符合 32%，主要偏離是 `f8-reviewer` 用 `xhigh`（48 次）與 `general-purpose`（48 次）。ultracode 期間依會話紀錄的 `ultra_effort_enter`／`ultra_effort_exit` 與 `workflow_keyword_request` 判定。

## 已知限制

- 只有 Claude Code；Codex、Hermes、AGY 不在內。
- 量測單位是回合、會話、PR；「任務」兩次驗證都 FAIL，本規劃不使用。
- 資源資料從 2026-12-05 才開始累積；電量自同日晚間起由 `termux-battery-status` 取得。
- 平台天花板：執行中改派、子代理中途降級，受 Claude Code 能力限制，沒有逐項查證。

## 2026-12-08 補記：參數檔與第一次分析

- **資料**：12-05 起 315 個子代理、2,153 筆資源取樣（`python3 scripts/f8_dispatch_analyze.py --since 2026-12-05`）。
- **各配置的實測成本（中位數）**：`f8-reviewer`／opus／high 405 秒、輸出 30,913 token（87 次）；`f8-scout`／sonnet／medium 184 秒、16,266 token（54 次）；`f8-implementer`／sonnet／medium 185 秒、11,437 token（50 次）。調度核心現在會在建議裡附上這組數字（`expected`；沒量過的配置是 `null`）。
- **記憶體不是派工的實際限制**：同時跑 0、1、2、3、4 個以上子代理時，`MemAvailable` 的第 10 百分位是 2,966／2,892／2,998／3,387／3,796 MB，沒有隨數量下降（斜率 +146 MB／個，r² 0.054）。所以「每個子代理吃多少記憶體」從這批資料量不出來，`per_agent_mb` 維持 0（關閉）。原因之一是選擇偏差：記憶體高的時候才會派。
- **並行很少用到上限**：子代理存活時間的 91% 落在同時 3 個以內，峰值 8。
- **溫度**：CPU 最高 96.1 °C；取樣中 2% 在 85 °C 以上、0.2% 在 95 °C 以上。新門檻：85 °C 起上限減半，95 °C 起不派（依據寫在參數檔的 `_provenance`）。
- **沒量到的**：每次派工的驗收結果（通過或失敗）不在紀錄裡，所以「哪一級開始失敗」仍然沒有資料；`handed_back`（82.5%）只表示子代理有正常交回，不代表成果通過。

## 2026-12-10 補記：S3 已實作

- **S3（#153 的調度決策核心）已實作，名稱 `f8-route`**。設計與裁決：`docs/F8-ROUTE-DESIGN-20261210.md`。程式在：`scripts/f8_route.py`（決策程式，`f8_dispatch.py` 照舊被它引用）、`scripts/f8_dispatch_params.json`（所有數值）、`core-src/claude-mods/f8-route/`（在派出當下套用決策的 Claude Code mod 與思考程度變體）、`core-src/claude-hooks/f8-redline.py` 與 `f8-redline-rs/`（規則 17 `heavy-direct`）、`core-src/f8-tools/f8-deploy` 與 `release.json`（部署與版本同步）、`core-src/f8-tools/local-bin/f8-rules`（新檢查）、`core-src/claude-agents/`（四個基礎代理檔，改由倉庫管理）。
- 切片 A、B、C、G 已合併，A、B、C 已部署在本機；切片 D（規則段落、`dispatch-table` 共用段、審查者結論行、`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`、`f8-rules check` 的新檢查）在分支 `feat/f8-route-rules`，部署依設計第 12 節第 3、4 步由使用者決定。
- M3 的查表（`f8_dispatch.py --kind`）在 Claude Code 上改由 mod 在派出當下套用，不再要模型自己查；Codex、Hermes、AGY 照 `dispatch-table` 共用段的表。
- 使用者 2026-12-10 決定打開 `implement`、`test` 兩個隨機分派（第 2 級對第 4 級，四分之一）；`policy.switch.auto` 仍是 `false`，歷史資料還不會改變起始級別（S5 才開）。
