# F8-X｜Experimental Runtime Research（2026-12-01，進行中）

> 研究、討論與架構裁決紀錄。**不是部署授權、不是閘門驗收、不是手機實測**；雲端結果一律標 `CLOUD-x86_64-VM`。現況與紅線仍以 [`HANDOFF.md`](../../HANDOFF.md) 與 [`AGENTS.md`](../../AGENTS.md) 為準。

## 狀態

| 階段 | 狀態 |
|---|---|
| 章程、共用事實表、雲端實驗室 | 完成 |
| Sonnet R01–R06 第一輪（獨立探索） | 完成 |
| 第二輪（交叉辯論） | 完成 |
| 第三輪（架構競爭） | 完成 |
| R07（Rust，使用者追加）三輪交叉研究 | 完成 |
| Haiku 反證 | 第一輪完成（4 位）；使用者試算表特派研究 H5–H8 完成；第二輪完成 |
| Fable 最終裁決與 ADR | **完成：`ARCHITECTURE-DECISION`（待驗證架構）** |
| 原型凍結前雲端補件 S1–S4（裁決 §7） | 進行中 |

## 文件

- [`00-CHARTER.md`](00-CHARTER.md)：研究章程、角色、十項候選必備內容、紅線
- [`01-FACT-SHEET.md`](01-FACT-SHEET.md)：既有證據濃縮（所有研究員的共同起點）
- [`02-BLIND-SPOTS.md`](02-BLIND-SPOTS.md)：技術盲點總表（v1，第一輪後）
- [`04-HAIKU-COUNTER-EVIDENCE.md`](04-HAIKU-COUNTER-EVIDENCE.md)：Haiku 反證第一輪（逐條反證與 Opus 處置）
- [`05-HYPOTHESIS-DB.md`](05-HYPOTHESIS-DB.md)：原創假說資料庫（性質標記與狀態）
- [`06-COST-MODEL.md`](06-COST-MODEL.md)：理論效能成本模型（含第三輪與 Haiku 後的修正）
- [`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md)：**Fable 5.2 最終獨立裁決**（`ARCHITECTURE-DECISION`，待驗證架構）
- [`09-ADR-F8X-001.md`](09-ADR-F8X-001.md)：正式架構決策紀錄 ADR-F8X-001
- [`07-CANDIDATE-MATRIX.md`](07-CANDIDATE-MATRIX.md)：候選架構比較矩陣（六位研究員評分彙整、Borda 排序、關鍵量測）
- [`rounds/`](rounds/README.md)：三輪交叉研究原文紀錄
- [`reports/`](reports/README.md)：六位 Sonnet 研究員的獨立研究報告最終版與評分
- [`reports/OPUS-CHIEF-REPORT.md`](reports/OPUS-CHIEF-REPORT.md)：Opus 首席研究員報告（提交 Fable 前版本）
- [`device-packs/`](device-packs/README.md)：實機任務包（尚未執行）
- 雲端原始資料：[`evidence/session/f8-x/cloud-lab-20261201/`](../../evidence/session/f8-x/cloud-lab-20261201/README.md)（`CLOUD-x86_64-VM`，報告引用的子集）
- 其餘交付物（技術盲點總表、六份研究報告、Opus 首席報告、三輪討論紀錄、Haiku 反證、假說資料庫、比較矩陣、Fable 裁決、ADR、原型與實驗規劃、工程任務、淘汰紀錄）完成後依序加入本目錄。
