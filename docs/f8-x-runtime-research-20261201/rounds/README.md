# F8-X 三輪交叉研究紀錄

代理之間沒有原生通訊。每輪由 Opus 把簡報、各研究員原文與交叉意見以檔案轉交；本目錄保存原文，不改寫、不虛構代理間對話。

- [`ROUND1-BRIEF.md`](ROUND1-BRIEF.md)：第一輪（獨立探索）共用簡報，六位 Sonnet 研究員收到的原文
- [`LAB-MANUAL.md`](LAB-MANUAL.md)：雲端實驗室手冊（含量測鎖規則）
- [`OPUS-ROUND1.md`](OPUS-ROUND1.md)：首席研究員第一輪發現（第二輪交給所有研究員攻擊）
- `R01-round1.md`～`R06-round1.md`：六位 Sonnet 研究員第一輪原文（[R01](R01-round1.md)、[R02](R02-round1.md)、[R03](R03-round1.md)、[R04](R04-round1.md)、[R05](R05-round1.md)、[R06](R06-round1.md)）
- [`ROUND2-BRIEF.md`](ROUND2-BRIEF.md)：第二輪（交叉辯論）共用簡報與攻擊分派原文
- 第二輪原文：[R01](R01-round2.md)、[R02](R02-round2.md)、[R03](R03-round2.md)、[R04](R04-round2.md)、[R05](R05-round2.md)、[R06](R06-round2.md)
- [`OPUS-ROUND2.md`](OPUS-ROUND2.md)：Opus 對攻擊的回應、O7（Claude Code git 環境）與 O8（Gunyah／EL2 IPI 假說）

已知的獨立性限制：Opus 在第一輪開始前做的 t1–t3 雲端實驗檔放在共用 `lab/` 目錄，研究員可以看到（R05 報告明確引用 `lab/t2`）。因此第一輪中與 Opus 結果相同的發現，只能算「可能的獨立重現」，不能算完全獨立。
- [`HAIKU-BRIEF.md`](HAIKU-BRIEF.md)：Haiku 反證團隊共用簡報
- [`ROUND3-BRIEF.md`](ROUND3-BRIEF.md)：第三輪（架構競爭）共用簡報：第二輪後局勢、八個候選架構層（CA-1～CA-8）與主筆分派
- [`HAIKU-H3-round1.md`](HAIKU-H3-round1.md)：Haiku H3（邊界條件與紅線）第一輪原文（H1、H2、H4 寫檔被工具拒絕，原文以訊息交付，將整理進 `04-HAIKU-COUNTER-EVIDENCE.md`）
- [`OPUS-ROUND3.md`](OPUS-ROUND3.md)：Opus 第三輪後紀錄：O9（git 2.55 內建 fsmonitor 跨 PRoot 邊界）、O10（tracer 死法與 `PTRACE_O_EXITKILL`）、對 Haiku 第一輪的部分反駁
- [`R07-BRIEF.md`](R07-BRIEF.md)：使用者追加的第七位研究員 R07（Rust 適用性與原創技術潛力）簡報原文；R07 與既有研究員另行三輪交叉研究
- [`R07-round1.md`](R07-round1.md)：R07 第一輪原文（語言×架構分離、LR-1～LR-5）
- [`R07-CROSS-BRIEF.md`](R07-CROSS-BRIEF.md)：R07 交叉研究簡報（六位既有研究員回應 R07）
- 既有研究員對 R07 的回應：[R01](R01-r07-cross.md)（CA-1 daemon fuzz 找出記憶體錯誤與 confused deputy）、[R02](R02-r07-cross.md)、[R03](R03-r07-cross.md)、[R04](R04-r07-cross.md)、[R05](R05-r07-cross.md)、[R06](R06-r07-cross.md)（USER_NOTIF 執行緒池原型）
- [`R07-round2.md`](R07-round2.md)：R07 第二輪（Rust 版解析層 fuzz、LR-1 降級、LR-2／LR-3／LR-4 修正）；Opus 裁決 LR-2 入場判準採「實際工具、雙方硬化後、扣除啟動基線的端到端比值」
- [`HAIKU-R2-BRIEF.md`](HAIKU-R2-BRIEF.md)：Haiku 反證第二輪簡報（複核 Opus 處置、O9／O10、R07）
- [`HAIKU-H3-round2.md`](HAIKU-H3-round2.md)：Haiku H3 第二輪原文（H1、H2、H4 第二輪以訊息交付，濃縮於 `04-HAIKU-COUNTER-EVIDENCE.md`）
- [`FABLE-BRIEF.md`](FABLE-BRIEF.md)：交給 Fable 5.2 的最終獨立裁決簡報原文
- [`HAIKU-H2-S4-review.md`](HAIKU-H2-S4-review.md)：Haiku H2 對補件 S4（DP-01 自旋臂、頻率、門檻統一）的複核原文（H2S4-1～18）
- [`HAIKU-H3-S2-review.md`](HAIKU-H3-S2-review.md)：Haiku H3 對補件 S1／S2 的複核原文（H3S2-1～13；H3S2-1 `fork` 失敗→`kill(-1)` 為阻擋性缺陷）
- [`OPUS-POST-VERDICT.md`](OPUS-POST-VERDICT.md)：Opus 裁決後紀錄：O9 更正（daemon 自動重啟）、Claude 的 git 設定層雲端觀察、CA-3 計數方法在裝置失效、共用守護函式庫
