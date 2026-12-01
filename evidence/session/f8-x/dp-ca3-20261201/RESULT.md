# DP-CA3 link vs rename 結果（V5／ADR D2，2026-12-01，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` 第 5b 步（PR #75 `449317b`）；任務包 `device-packs/dp-ca3-*`、`ca3-*`（`main` `3ce4fa4`）。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。attempt A1，FREEZE `0f84aa44…9f46`，執行條件見 FREEZE §E：電池換算檔、排除 `cpu-hw-trip-*`、外接散熱、不等熱態穩定。拋棄式 repo 與 job 私有 L2S 目錄都在 job 內；現役 L2S 目錄（`<rootfs>/.l2s`）沒有寫入。

## 判決

**`D2 INCONCLUSIVE`**：PRoot 臂 `git add`＋`commit` 的 link/rename 中位數是 **1.178**，落在灰區 1.10 ≤ 中位數 < 1.20。現在不採用 `core.createObject=rename`，也不淘汰它。依 FREEZE §B，INCONCLUSIVE 不得重跑；要再量必須是新 attempt 並重新授權。

| 項目 | 值 | 規則 |
|---|---|---|
| 完整對數 | 8／8（28 格全 ok） | ≥ `CA3_PAIRS` 8 |
| 陽性對照：link 次的 `l2s_delta` | 每次都是 1054 | 全部 > 0，否則 INVALID：**通過** |
| rename 次的 `l2s_delta` | 8 次全 0 | 任一 > 0 → ELIMINATED |
| rename 次 `git fsck --strict` | 8 次全 0 | 任一非 0 → ELIMINATED |
| link 次 fsck（只記錄） | 8 次全 0 | — |
| 各對 link/rename（git_ms） | 0.623、1.202、1.126、1.153、1.273、1.304、1.402、1.122 | 中位數 1.178 |
| 原生對照中位數 link/rename | 1.202 | 超出 1±0.10，只作診斷 |

## 觀察（不改判決）

- 第 1 對的 rename 次是 1224 ms，明顯是離群值（其他 rename 在 627–759 ms），而這一對的比值 0.623 把中位數往下拉。依凍結規則照算，不剔除。
- 原生對照（Termux git、沒有 PRoot、沒有 link2symlink）也呈現 1.20 倍。這表示有一部分差異來自 git 自己 link 與 rename 兩條路徑的成本，跟 PRoot 的 link2symlink 無關；或者是環境噪音（不等熱態穩定）。
- rename 不會產生 `.l2s`（8/8），這個機制面的好處已經確認；沒定論的只有速度門檻。

## Stable 與現役

`A1/snap-end.txt` 與執行前一致。
