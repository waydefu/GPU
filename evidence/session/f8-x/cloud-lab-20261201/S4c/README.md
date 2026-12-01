# S4c：DP-01 先導 attempt（估 σ 後才凍結 `ROUNDS`）（2026-12-01，`CLOUD-x86_64-VM`）

R03 依 Opus 裁定加入：`PILOT=1` 時 runner 只跑 U、U0、U2 與原生對照（看不到判決量 S2 及任何診斷格）；`dp01-judge.py --pilot` 輸出 σ_AA、σ_NAT、`n_needed` 與建議 `ROUNDS=max(4, n_needed)`，超過 `ROUNDS_CAP`（建議 12）時輸出「DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測」，先導本身的 D3 判決恆為 `null`。正式 attempt 的 FREEZE 必須記 `PILOT_JOB`、`PILOT_SHA256`、`PILOT_ROUNDS_REC`，缺項或 `ROUNDS` 低於建議值即中止。

| 檔 | 內容 |
|---|---|
| `R03/s4c-report.md` | 報告原文 |
| `R03/s4c.patch` | 對 `device-packs/` 合併版 `dp01-run.sh`、`dp01-judge.py`、`dp01-FREEZE.template.md` 的 `diff -u`；Opus 已套用，套用後檔案與 R03 的 `b/` 版本逐位元相同 |
| `R03/test-*.{py,sh}`、`test-*-out.txt` | 判讀器 38 項、執行期 9 項、先導乾跑 14 項，全過（含應紅：先導 job 出現 S2／X23B／POSB／X26／mech／pipepp 任一格 → 拒絕；正式 FREEZE 缺 `PILOT_SHA256` 或 `ROUNDS` 低於建議 → 中止）。Opus 對正式檔重跑，結果相同 |

限制：`PILOT_SHA256` 只驗存在與格式，無法證明它對應某個真實的先導 job；σ_NAT 偏大時先導常得到「統計力不足」。未在 Termux 實跑。
