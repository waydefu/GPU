---
name: master-plan-version-authority
description: V1-Core master plan 現行版是 Downloads 裡的 V2.3，不是檔名叫 V2.md 的 V2.1，也不是 V2.2
metadata:
  type: project
---

`~/Downloads/` 有三份：`…-V2.md`（內文其實是 **V2.1**）、`…-V2.2.md`、`…-V2.3.md`。
**現行是 V2.3**，檔名沒有反映版本關係。

V2.3 是 2026-09-21 的 measurement pass，相對前版的關鍵差異：

- **R8 = 10/10 PASS，`V2-R8-AGG` = PASS**（12 項重驗、554 個證據檔 hash 相符）。
  前版說 R8 0/10、C1 不可達，全部過時。
- 新增 **`V2-P009-JUDGE-FIXTURE-CONTRACT-MATRIX`** 為 §25 的**常設閘門**（不是一次性 packet）：
  每次 grant 前必跑、judge 或 fixture 變更後必跑，exit 1 即不得 grant。
- V-7 被 **V-7R** 推翻（`-L` 沒壞，三種 adb client 形式功能等效；選 `-P` 是為 provenance）。
- 新增 R-27（`-P` auto-start 讓死 lane 偽裝成活 lane）、R-29（EPHEMERAL 值被當常數）、
  V-23（preflight 必須斷言 SERIAL 逐字出現）。
- GAP-5/6/7/9 CLOSED；GAP-8 仍 OPEN（產品的 R8_OBS 重複鍵，已在 tooling 端收容，未重建產品）。

**Production Gate A 仍 BLOCKED，V1-Core 仍 NOT QUALIFIED** —— R8 只是 P2 closure 的一個輸入。

**Why:** 讀錯版本會得到「R8 還沒開始」「C1 結構上不可達」等完全相反的結論。

**How to apply:** 被問到 master plan 或進度時先確認讀的是 V2.3。
repo 側權威仍是專案的 `AGENTS.md` / `HANDOFF.md`，與計畫書分開看。
相關：[[gatea-only-accelerates-pictopover]]
