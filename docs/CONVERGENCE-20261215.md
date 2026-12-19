# 2026-12-15 收斂決定（使用者核准的十項）

> 記錄文件：當天的決定、狀態與驗收方法。現況以 [`HANDOFF.md`](../HANDOFF.md) 與 [#153](https://github.com/waydefu/GPU/issues/153) 為準；規則本文當時在 [`AGENTS.md`](../AGENTS.md)「建設期規則」，2026-12-19 起該節改為「工作方式」。
> 2026-12-19 更新：使用者移除了「只修不加」。第 6 項（只修不加）取消，第 4 項改成「仍要驗收，但不再排在新工作之前」；其餘八項與驗收清單仍有效（見 [`AGENTS.md`](../AGENTS.md)「工作方式」與 [`WORKSTATION-PLAN-20261219.md`](WORKSTATION-PLAN-20261219.md)）。

**為什麼收斂**：代理系統自己花掉的額度，12/01–05 占 27.8%、12/06–10 占 50.9%、12/11–15 占 42.8%（`python3 scripts/f8_cost_share.py --days 5 --trend 3`；長期上限 15%，`VISION.md` 原則 10）。使用者決定：系統停止擴充，先把已部署的驗收完，產能轉回產品。規則適用到 2027-01-31。

| # | 決定 | 狀態（2026-12-15） | 位置 |
|---|---|---|---|
| 1 | CI 會跑的整套檢查不在本機跑（全域鐵律） | **已部署**，部署當天實測 10／10；尚未驗收 | [PR #224](https://github.com/waydefu/GPU/pull/224)：`f8-heavy` 以 exit 76 拒絕；列管倉庫寫在 `~/.config/f8-heavy/ci-only.tsv`（目前只有 `waydefu/clinic`）；全域規則「任務完成判定」「資源與安全上限」已同步五家客戶端 |
| 2 | 技能改成照角色預載：`f8-implementer` 由定義檔預載兩個技能，`f8-route` 不再逐次發建議 | **已驗收**（2026-12-15，使用者確認；部署後實測的紀錄在 [#153](https://github.com/waydefu/GPU/issues/153#issuecomment-7729180192)） | `core-src/claude-agents/f8-implementer.md`、`scripts/f8_dispatch_params.json`（`skills.apply_types` 清空）、[`docs/F8-ROUTE-DESIGN-20261210.md`](F8-ROUTE-DESIGN-20261210.md) 8.4 |
| 3 | 系統自耗的唯一算法與期限 | 已測試（21 個測試；已接進 CI） | `scripts/f8_cost_share.py`；建設期到 2027-01-31 |
| 4 | 已部署未驗收的排在新工作之前 | 規則生效 | `AGENTS.md`；清單見下 |
| 5 | redline 加保護 `.git/hooks`、`.git/config` | **不做，結案** | 規則 18（#214–#218）已擋住主要路徑；剩下的是「直接改設定檔」與「把指令包進腳本檔」，守門只看指令文字、擋不住；`f8-ship` 會再掃一次，GitHub 推送保護是最後一道 |
| 6 | 系統倉庫（`waydefu/GPU` 的 `core-src/`、`scripts/` 與 `waydefu/agent-skills`）只修不加 | 規則生效 | `AGENTS.md` |
| 7 | `f8-ship` 改成先審再合併 | **已驗收**（2026-12-15，使用者確認）：[PR #225](https://github.com/waydefu/GPU/pull/225) 同日合併（合併前審查 BLOCK 一次、修正後 APPROVE，CI 通過）；先裝審查 hook、再裝 `f8-ship`（`f8-ship` 受守門 `scan-off` 規則保護，由使用者放行後安裝） | [PR #225](https://github.com/waydefu/GPU/pull/225)；設計 [`REVIEW-GOVERNANCE-DESIGN`](REVIEW-GOVERNANCE-DESIGN-20261210.md) 4.1.2 |
| 8 | GPU 兩條線結案；規則檔整併 | 已部署（全域規則 12-15 套用，`f8-rules check` 64 項通過；紅線與人工關卡經獨立逐條比對，文意不變） | `HANDOFF.md` 總表的 Gate A 與主線 #3 兩列改 CLOSED，重開條件在 `AGENTS.md`；GPU 細則搬到 `.claude/rules/gpu-gates.md`（碰到相關路徑才載入）；舊檔備份在 `~/.local/state/f8-rules/backup-20261215/` |
| 9 | 夜間工作改做產品，先試三晚 | 已規劃（2026-12-16 使用者指定 `waydefu/clinic`）：12/16、12/17、12/18 三晚，由 clinic 會話照它自己的 12/25 交付計畫執行；本倉庫不另排夜間工作。評估方法見文末「12-16 補記」 | [clinic#696](https://github.com/waydefu/clinic/issues/696) J 段 |
| 10 | #118 總表重寫、#153 記錄決定 | 見 [#118](https://github.com/waydefu/GPU/issues/118)、[#153](https://github.com/waydefu/GPU/issues/153) | — |

**已部署、尚未驗收（仍要驗收；2026-12-19 起不再排在新工作之前）**

- `f8-heavy` 的 CI 鐵律：驗收＝診所下一個改程式的會話裡，整套檢查被擋（`~/.local/state/f8-heavy/queue.tsv` 出現 `ci-only` 行），代理改跑指定的測試檔並以 CI 結果收尾，沒有用 `F8_HEAVY_LOCAL` 硬跑。
- 規則檔整併：沒有自動檢查能代替；驗收＝幾個新會話照新規則行事，使用者沒有再遇到「規則互相打架」。
- 12-15 之前部署的項目（redline v2 與規則 18、`f8-route`、`f8-adb` 等）的驗收狀態以 [#153](https://github.com/waydefu/GPU/issues/153) 為準。

**已驗收**

- 技能預載（2026-12-15）：部署後派出的 `f8-implementer`，紀錄檔在任務說明之前就有 `agent-skills:ponytail` 與 `agent-skills:verification-integrity` 的全文，沒有任何工具呼叫；同一個會話就生效，不必等新會話。
- `f8-ship` 先審再合併（2026-12-15）：部署後需要審查的 PR（本倉庫 #226、#227，`waydefu/agent-skills` #100，以及其他會話的四個 PR），帳本都依序是 `requested` → `pre_approve` → `approve`（`phase: pre`），沒有再出現 `pending`；審查者改過 commit 的 PR 每個新 head 都重新審過。

**已知限制與順手發現（沒有動）**

- `f8-heavy` CI 判斷的兩個小限制（審查編號 Q1、Q2）：迴圈裡用變數指定測試檔（`for f in …; do … $f; done`）會被誤擋；布林旗標後面接 glob、同時又指定了測試檔（`--coverage apps/* a.test.ts`）會被放行。紀錄裡這兩種寫法都是 0 次。反引號、`xargs`、`env -S` 包起來的整套檢查看不到，檔頭已列為 shortcut。
- ADB 文件不一致：現役入口是 `f8-adb`（自動啟 server、重探端點；它的說明寫「別的會話也在用時不要 kill-server」），但 `.claude/rules/gpu-structure.md` 與 `mem:global/f8-adb`、`f8-workstation` 仍寫舊做法（`f8-adb-port` 重探、測完 `kill-server`）。這次整併照舊文保留，沒有改裝置操作規則；要改請另案決定。
- 其他客戶端的規則檔（Codex、Gemini、Hermes）只同步了共用區塊，並各改一句與鐵律衝突的話；手寫段沒有整併。

**同一天另做（使用者 12-15 追加要求）**

- 手機通知寫清楚：標題改成聊天名稱、內文改成這一輪結論的第一句，等使用者決定時寫「等你決定：<問題>」。回覆的第一句因此會出現在通知列與鎖定畫面；`settings.json` 的 `env` 設 `F8_NOTIFY_PLAIN=1` 就退回固定文字。程式 `core-src/claude-hooks/f8-notify.py`，評估記在 `HOOK-LANGUAGE.md`。驗收＝部署後的下一則通知標題是聊天名稱、內文是結論第一句。

## 12-16 補記

**夜間試行（決定 9）**

- clinic 會話本來就把多代理的重工作排在使用者睡覺時（clinic 的 12/25 交付計畫：12/15 夜做稽核與介面復審，12/16 夜做交付前的攻擊者檢查，12/16～12/18 開始核心工作塊）。所以試行的三晚就是 clinic 會話自己排的 12/16、12/17、12/18 夜。本倉庫不另外排一件 S6 工作：兩邊同時跑會搶記憶體和工作目錄，也會跟 clinic 的計畫重疊。12/15 夜那晚在使用者決定之前，只當成對照。
- 每晚隔天早上記五件事：clinic 計畫寫的當晚完成條件有沒有達成；停在確認框幾次；留給使用者的動作；系統自耗與 clinic 的用量（`python3 scripts/f8_cost_share.py --days 1 --trend 3`）；電量變化。三晚以後由使用者決定要不要繼續，以及要不要讓 clinic 的夜間工作改用 S6 的格式（工作單、驗收腳本、紀錄、待決清單，見 [`S6-UNATTENDED-DESIGN-20261211.md`](S6-UNATTENDED-DESIGN-20261211.md)）。

**量測（2026-12-16 17:30 讀，非凍結）**

| 項目 | 數值 | 來源 |
|---|---|---|
| 系統自耗 | 12/01–05 27.8%、12/06–10 50.9%、12/11–15 47.1%；單日 12/13 79.1%、12/14 42.0%、12/15 39.8%（上限 15%） | `scripts/f8_cost_share.py`。12-15 記下的 42.8% 是當天中午讀的 |
| 派工照階梯的比例 | 12/07 那週 0.88（444 次派工）、12/14 起 0.80（182 次，週未完）；12/08 記下的 0.93 是當時那 120 次派工的數字 | `scripts/f8_scoreboard.py --weeks 2` |
| 回覆語言 | 12/11 起一般回覆 1/560 是英文（0.2%），壓縮後 0/44；12/09 部署前的基準是 5.8% 與 23.5% | `core-src/claude-hooks/lang-scan.py --since 2026-12-11` |
| `f8-heavy` 排隊 | 12/11 起放行 676、記憶體不足拒絕 5、CI 鐵律擋下 5、本機強制 1。擋下的 5 次與強制的 1 次都是 12-15 14:59 部署當下的自我測試，還沒有真的會話被擋過 | `~/.local/state/f8-heavy/queue.tsv` |
| `f8-ship` 審查 | 12/11 起 82 個 PR。合併後才審的時期（到 12/14）BLOCK 5 次，5 次都還原了；先審再合併的時期（12/15 起）`pre_approve` 46 次、`pre_block` 9 次，其中 6 次是本倉庫 PR #232 的 6 個 head | `~/.local/state/f8-ship/ledger.jsonl` |
| 守門擋下 | 12/11 起 2,219 次，其中 `scan-off` 2,160 次，集中在 12-14 21:00～12-15 02:30（規則 18 開發與審查，#214–#218）；扣掉這段約 70 次 | `~/.local/state/f8-redline/decisions.jsonl` |

- 守門的那一段（12-16 查證）：不是代理真的被擋，而是開發與審查規則 18 時，臨時寫的測試腳本直接呼叫守門程式（`f8-redline.py`，或剛編好的 Rust 版），又沒有設 `F8_REDLINE_LOG`，`HOME` 還是 `/root`，紀錄就寫進了正式的 `decisions.jsonl`。紀錄裡標成 `codex` 的行，是腳本裡自己標的測試案例，不是 Codex 真的在跑。依會話紀錄的指令時間逐段歸屬，2,183 行裡有 2,129 行對得上：

  | 時間（台灣） | 誰 | 腳本 | 行數 |
  |---|---|---|---|
  | 12-14 21:00–21:40 | 規則 18 的主會話（修 #214、#215 的審查意見） | `minors.py`（指定 `HOME=/root`、沒有導開紀錄） | 144 |
  | 12-14 22:38–22:57 | 同上（修 #216 的審查意見、部署檢查） | `minors.py` | 195 |
  | 12-15 00:44–00:57 | 審查 #217 的子代理 | `j.py`、`jr.py` | 306 |
  | 12-15 01:14 | 主會話 | `red.py` | 13 |
  | 12-15 01:49–02:04 | 審查 #218 的子代理 | `fuzz.py`、`lead.py`、`chain.py`、`par.py` | 1,464 |
  | 12-15 02:18 | 主會話（部署後檢查） | 對現役程式跑測試 | 7 |

  其餘 54 行沒有逐行歸屬。旁證：其中 75 行的 `cmd_sha` 算出來和 `f8-redline.cases.tsv` 的案例一模一樣（client `claude`，cwd 為空，也就是腳本餵的輸入沒帶 cwd）。同一晚另一支腳本 `h.py` 有設 `HOME=/tmp`，就沒有寫進正式紀錄。正式測試 `f8-redline.test.sh`、`f8-redline.client-test.sh`、`f8-redline-rs/diff.py` 都有導開紀錄，不是來源。這份紀錄從 12-10 開始，在這之前沒有發生過同樣的事。之後用它算擋下次數，要排除這段時間。

## 12-16 收工（晚間修正）

- 守門紀錄的根治：每筆決策紀錄最後多一欄 `via`，正式 hook 呼叫寫 `hook`，腳本直接呼叫寫 `direct`（[#242](https://github.com/waydefu/GPU/pull/242)，12-16 部署 `6274f4f`）。之後統計守門擋下次數只算 `via != "direct"`；12-16 以前的列沒有 `via`，照上表扣除。Claude Code 的新 hook 字串要開新會話才載入。
- 審查紀錄 hook：任務派去審的待審 sha 漏寫結論時退回一次；只是順帶提到的 sha 不追問（[#240](https://github.com/waydefu/GPU/pull/240)，已部署）。`f8-update` 測試補驗中途補回（同 PR）。
- `/root/fpt.*` 36 個資料夾（12-08 fastpath 測試殘留，mount 案例讓 `rm -rf` 刪錯邊）已刪；`g-review.sh` 改放在 `/root/.cache/f8fp-review/<工作目錄 cksum>`，每次開跑先清（[#241](https://github.com/waydefu/GPU/pull/241)）。預設工作目錄 `job/` 裡的舊副本沒換（`stage-work.sh` 不寫那裡）。
- Hermes：D1 驗收通過（`TracerPid`）；手機外掛升 2.0.3；firebase 的過時 `connect_timeout` 拿掉；`compression.codex_responses_native` 依使用者決定維持 `false`（要看得到 Hermes 自己的摘要）。
- `mcp__ccd_pr__set_monitor` 由使用者加進允許清單（12-16），開 PR 後的 Auto-fix 不再被自動模式擋。
- 刻意不修（只在刻意製造的輸入下出現）：`F8FP_TMP` 含空白時 fptests 會寫到 base 外；`F8_REDLINE_VIA` 含 U+10F800..U+10FFFF 時 Python 與 Rust 的標籤不同。
