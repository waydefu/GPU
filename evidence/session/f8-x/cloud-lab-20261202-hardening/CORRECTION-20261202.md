# 更正（2026-12-02，Opus）

本目錄已發布，原檔不改。以下兩點更正 `README.md` 的結論範圍：

1. **身分閘**：這裡測的 `f8d6`（`2a288b9`）有一個 TracerPid 解析缺陷：解析沒有錨定行首，peer 把 comm 設成 `TracerPid:<pid>` 就能騙過身分閘（`f8d4` 起就有）。PR #81 在手機實證，PR #82 修正。
   - `ET04-FUZZ/` 的「0 報告」只代表沒有記憶體錯誤。harness 的假 status 只有 `Name:\tx`，comm 不受 fuzz 控制，也沒有判斷「閘被繞過」，所以不涵蓋這類問題。
   - `HARDENING/` 的允許清單對照有效，但它測的是「tracer 不在清單」，不是「peer 冒充被追蹤」。
2. **記憶體閘**：`HARDENING/functional.txt` 的「1 GB → 拒絕、原地執行」只跑了 1 次，碰巧成功。重跑 40 次後發現，`f8c3` 在拒絕路徑有 SIGPIPE 競爭（36/40 以 rc 141 結束，指令沒有執行），並行上限的拒絕路徑也一樣。已由 `f8c4` 修正。

修正後的重跑與新測試見 `../cloud-lab-20261202b-f8d6fix/`。
