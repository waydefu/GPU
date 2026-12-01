# DP-01 同核配置：先導結果（V4，2026-12-01，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` 第 4a 步（PR #75 `449317b`）；任務包 `device-packs/dp01-*`（`main` `3ce4fa4`）；`bench.py` 取自 `evidence/session/proot/ptrace-step0-20261201/`。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。先導 attempt P1，FREEZE `1c8b1d94…bae3`（`PILOT=1`、`ROUNDS=6`、`ROUNDS_CAP=12`），執行條件見 FREEZE §E：電池換算檔、排除 `cpu-hw-trip-*`、外接散熱、不等熱態穩定、螢幕狀態 null。
- 離線判讀：`python3 -I dp01-judge.py --pilot <job>`（判讀器 sha256 見 `P1/judge.sha256`）。

## 判讀

**`UNDERPOWERED`：DP-01 統計力不足，D3 維持預設關閉。** 依手冊不開 4b 正式 attempt。先導本身不產生 D3 判決（`d3_verdict: null`）；要再量 DP-01，需使用者另外授權更長的量測。

| 項目 | 值 |
|---|---|
| 有效 A/A 輪數 | 6／6（18 格全 ok） |
| σ_AA（ln U/U2，跨輪） | 0.228 |
| σ_NAT（原生 `git status` 單次，18×3 次） | 0.202 |
| 灰區半寬 h = ln(1.25/1.10)/2 | 0.064 |
| n_needed = ceil((1.96·σ/h)²) | **50**（> `ROUNDS_CAP` 12） |
| 取樣器 A/B：median \|ln(U/U0)\| | **0.216**（> `SAMPLER_EFFECT_MAX` 0.05；正式 attempt 的 GO/NO 會被降為 INCONCLUSIVE） |

U／U2／U0 的 `git status` 中位數在各輪落在 594–1055 ms，同一輪內兩個「未綁」格最多差到 1.56 倍。這台手機在這種條件下（散熱剛裝上、桌面與本會話照常運作），工具層牆鐘的噪音太大，無法在 12 輪內分辨 1.10 與 1.25 倍。

## 為什麼噪音這麼大（只是推測，沒有驗證）

- 跑之前沒有等熱態穩定，外接散熱剛裝上，溫度還在變動。guard 每 2 s 的紀錄：CPU 41.7–78.7 °C，電池 30.9–37.2 °C，都在停機門檻內。
- 量測對象是常駐 clone `waydefu-GPU`（119 MB），桌面與本會話同時在運作。
- 頻率取樣器本身的擾動也超限（0.216），表示取樣器開或關會明顯改變 `git status` 的牆鐘。

要重量的話，必須是新的 attempt 並重新授權，`ROUNDS` 依 n_needed 至少 50，每輪約 2.3 分鐘，總共約 2 小時，超過 `MAX_SECONDS` 7200 s，FREEZE 也得跟著調整。

## Stable 與現役

`P1/snap-end.txt` 與執行前一致。
