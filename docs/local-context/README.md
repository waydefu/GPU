# 本機脈絡快照（給雲端／遠端代理看的）

雲端會話讀不到手機上的 `/root/.serena/memories/`、`~/.claude/`、Claude 記憶目錄，所以 `AGENTS.md` 與 `HANDOFF.md` 指到的本機檔對它們是空的。這個資料夾是那些檔案的**唯讀副本**。

- **快照日期：2026-12-03（`subagent/` 2026-12-15，其中 `global-CLAUDE.md` 的「高自主」、人工關卡第 1 類、「機器事實」第一點與「被 redline 擋下時」的放行句，以及 `agent-f8-implementer.md`、`agent-f8-reviewer.md` 的紅線句 2026-12-21，`global-CLAUDE.md` 與 `dispatch-roster.md` 裡講模型的句子與 `agent-f8-*` 五份 2026-12-22；`machine/f8-workstation.md` 2026-12-14，其中第 4 行 2026-12-21）。** 本機檔才是正本；兩邊不一致以本機為準，雲端代理遇到衝突要停下來回報，不要自行採信副本。
- 帶日期的量測值（記憶體、延遲、版本）會過時；要精確數字只能在手機上現場量。
- 副本不授權任何裝置動作。`AGENTS.md` 的 redlines（Stable `:1` 上救不回來的事不做、不重開已關閉 gate、不重跑 frozen cell）在雲端同樣適用。

| 資料夾／檔案 | 內容 | 本機來源 |
|---|---|---|
| [`../PITFALLS-LOG.md`](../PITFALLS-LOG.md) | 踩坑日誌（症狀→原因→修法→避免） | 本倉庫正本 |
| [`machine/`](machine/) | 機器紅線與事實：`f8-workstation`（Stable `:1` 紅線、PRoot、資源）、`f8-adb`、`art-jit-crash-triage`、`no-guess-search`、`hybrid2-tools`、`desktop-app-updates` | `/root/.serena/memories/global/` |
| [`subagent/`](subagent/) | 子代理規則：全域 `global-CLAUDE.md`、`dispatch-roster`、`dispatch-limits`、`completion-gate`、Hermes SOP、派工量測、`agent-f8-*`（五個角色） | `~/.claude/CLAUDE.md`、`~/.claude/agents/`、serena `shared-rules` |
| [`memory/`](memory/) | Claude 專案記憶 79 份，入口 [`INDEX.md`](memory/INDEX.md) | `~/.claude/projects/-root-projects-GPU--/memory/` |

## 讀取順序

1. 先讀 [`machine/f8-workstation.md`](machine/f8-workstation.md)（紅線）與 [`../../AGENTS.md`](../../AGENTS.md)。
2. 要做決策前查 [`memory/INDEX.md`](memory/INDEX.md) 與 [`../PITFALLS-LOG.md`](../PITFALLS-LOG.md)，避免重踩已記錄的坑。
3. 要派子代理前讀 [`subagent/global-CLAUDE.md`](subagent/global-CLAUDE.md) 與 `dispatch-limits.md`；雲端環境的資源不同，其中的記憶體檔位只在手機本機有意義。

## 刻意沒放的東西

- 個人／無關：Drive 文件與試算表連結、手錶、桌布、遊戲模式小工具的記錄。
- 私有網路位址（區網 IP 已換成 `<LAN-IP>`）、憑證、`raw-logcat`、裝置 serial。
- 同步方式：手動。本機規則改動後，重新複製上述來源並開 docs-only PR；這不是 qualification，也不會自動更新。
