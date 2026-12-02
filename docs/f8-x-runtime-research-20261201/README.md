# F8-X｜Experimental Runtime Research（2026-12-01）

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
| 原型凍結前雲端補件 S1–S4（裁決 §7） | **完成**：S1 v1.5 未達 1.5 倍準則；S2 relay 驗收項全過，Haiku H3 找到阻擋性缺陷，S2b 已修正並測過；S3 覆蓋導向 fuzz 修正版 0 報告、紅色對照會紅；S4 經 Haiku H2 複核後改寫為 S4b＋S4c 並合併進任務包 |
| 實機任務包 | DP-00、DP-01（S4b＋S4c 先導）、DP-CA3、DP-GITCFG、DP-EXITKILL、P-CA1(a)／(b)（`ca1/`）**全部已寫並雲端乾跑**；首輪已在手機執行（見下一列），v2／v3 修正版待第二輪 |
| proot-next 雲端量測（使用者授權） | 完成：單 tracee 1.40×（未達 1.5×），NO-GO 維持；只在多 tracee 有優勢 |
| 交付文件 03、10、11、12 | 完成 |
| 實機任務（手機首輪） | **完成**（使用者授權「全部依序跑」，手機本機會話執行；`evidence/session/f8-x/DEVICE-RUN-20261201.md`、ADR §7.1） |
| 首輪後的決定與修正 | 使用者同意（ADR §7.2）：D3 不追；D1 以新 attempt 重跑 DP-CA1B；任務包 v2 已雲端驗證（`cloud-lab-20261201c/`）；部署提案 A、B 待授權。**PR #77 手機審閱更正**：SIGPIPE 差異來自測試環境阻擋，`f8d5` 與補丁 16 撤回，提案 A 只剩 15（`rounds/OPUS-POST-VERDICT.md` P10–P11） |
| 手機第二輪與 v2 加固 | 第二輪（PR #79）：DP-CA1B A4 `GO`、補丁 15 前提滿足、GITCFG v2、ADB getprop。v2 daemon 加固 `f8d6`（ADR §7.4）：手機建置 6／6 PASS；身分閘 comm 偽造已修（PR #82）並經雲端重跑確認；client 改用 `f8c4`。手機實際啟動 daemon 與部署設計尚未做 |
| B2（Rust `f8d7`） | Fable 重新裁決改建議 B2，使用者同意（ADR §7.5）；雲端 G1–G6 PASS；DP-CA1B v3 與 DP-FCNG 雲端乾跑完成；手機步驟見交接文件 15 |

## 文件

| 編號 | 文件 | 內容 |
|---|---|---|
| 00 | [`00-CHARTER.md`](00-CHARTER.md) | 研究章程、角色、十項候選必備內容、紅線 |
| 01 | [`01-FACT-SHEET.md`](01-FACT-SHEET.md) | 既有證據濃縮（所有研究員的共同起點；H 節更正、I 節本機限制總表） |
| 02 | [`02-BLIND-SPOTS.md`](02-BLIND-SPOTS.md) | 技術盲點總表（BS-01～BS-21） |
| 03 | [`03-DEBATE-LOG.md`](03-DEBATE-LOG.md) | 三輪討論紀錄（含 R07 交叉輪、Haiku 兩輪與 Fable 的承接）；原文在 [`rounds/`](rounds/README.md) |
| 04 | [`04-HAIKU-COUNTER-EVIDENCE.md`](04-HAIKU-COUNTER-EVIDENCE.md) | Haiku 反證（第一輪、試算表特派 H5–H8、第二輪）與 Opus 處置 |
| 05 | [`05-HYPOTHESIS-DB.md`](05-HYPOTHESIS-DB.md) | 原創假說資料庫（性質標記與狀態） |
| 06 | [`06-COST-MODEL.md`](06-COST-MODEL.md) | 理論效能成本模型（含第三輪與 Haiku 後的修正） |
| 07 | [`07-CANDIDATE-MATRIX.md`](07-CANDIDATE-MATRIX.md) | 候選架構比較矩陣（七位研究員評分、Borda、關鍵量測、原創性） |
| 08 | [`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md) | **Fable 5.2 最終獨立裁決**（`ARCHITECTURE-DECISION`，待驗證架構） |
| 09 | [`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) | 正式架構決策紀錄 ADR-F8X-001 |
| 10 | [`10-MVP-AND-EXPERIMENTS.md`](10-MVP-AND-EXPERIMENTS.md) | MVP 定義與實驗計畫（V0 雲端補件、V1～V6 實機） |
| 11 | [`11-ENGINEERING-TASKS.md`](11-ENGINEERING-TASKS.md) | 工程任務與驗收標準（含授權類別） |
| 12 | [`12-REJECTED-AND-FAILURES.md`](12-REJECTED-AND-FAILURES.md) | 淘汰候選、撤回主張、工具錯誤與流程限制 |
| 13 | [`13-DEVICE-RUNBOOK.md`](13-DEVICE-RUNBOOK.md) | 手機實驗執行手冊（使用者 2026-12-01 授權「全部依序跑」；給手機本機的會話執行） |
| 14 | [`14-DEPLOYMENT-PROPOSAL.md`](14-DEPLOYMENT-PROPOSAL.md) | 部署提案（A：PRoot 補丁 15＋16；B：`core.createObject=rename`）；**只是提案，未授權、未執行** |
| 15 | [`15-HANDOFF-PHONE-20261202.md`](15-HANDOFF-PHONE-20261202.md) | 給手機 Opus 的交接：使用者 2026-12-02 的決定（B2、`libc` crate、client 溢位、DP-FCNG）、雲端已完成的部分、手機步驟與注意事項 |

其他：

- [`reports/`](reports/README.md)：七位 Sonnet 研究員的最終報告與評分；[`reports/OPUS-CHIEF-REPORT.md`](reports/OPUS-CHIEF-REPORT.md) 為 Opus 首席研究員報告（提交 Fable 前版本，§7 為第三輪後更新）
- [`rounds/`](rounds/README.md)：三輪交叉研究、R07 交叉輪、Haiku 與 Fable 簡報原文
- [`device-packs/`](device-packs/README.md)：實機任務包（首輪已在手機執行；v2 為首輪後修正版，啟動器 v3、EXITKILL v4；第二輪每項開跑前需使用者確認）
- 雲端原始資料：[`evidence/session/f8-x/cloud-lab-20261201/`](../../evidence/session/f8-x/cloud-lab-20261201/README.md)（`CLOUD-x86_64-VM`，報告引用的子集；裁決後補件在 `S3/`、`S4/`）
- 首輪後的雲端補件：[`evidence/session/f8-x/cloud-lab-20261201c/`](../../evidence/session/f8-x/cloud-lab-20261201c/README.md)（guard v2 離線測試；`PR77-VERIFY/` 為手機審閱後的核對與 EXITKILL v4 乾跑；`F8D5/`、`EXITKILL-V3/` 已撤回但保留）；手機首輪：[`evidence/session/f8-x/DEVICE-RUN-20261201.md`](../../evidence/session/f8-x/DEVICE-RUN-20261201.md)
