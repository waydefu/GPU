# 2026-12-15 收斂決定（使用者核准的十項）

> 記錄文件：當天的決定、狀態與驗收方法。現況以 [`HANDOFF.md`](../HANDOFF.md) 與 [#153](https://github.com/waydefu/GPU/issues/153) 為準；規則本文在 [`AGENTS.md`](../AGENTS.md)「建設期規則」。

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
| 9 | 夜間工作改做產品，先試三晚 | 阻塞：等使用者指定專案 | — |
| 10 | #118 總表重寫、#153 記錄決定 | 見 [#118](https://github.com/waydefu/GPU/issues/118)、[#153](https://github.com/waydefu/GPU/issues/153) | — |

**已部署、尚未驗收（依決定 4，排在新工作之前）**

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
