# DP-CA1B 新 attempt：v2 臂改用 `f8d7`＋`f8c4`（2026-12-02，手機本機）

- 依據：`15-HANDOFF-PHONE-20261202.md` 步驟 2（Fable 閘門 G7）；任務包取 main `d20f438`（`A5/source-commit.txt`），runner 為 `dp-ca1b-run.sh` v3，FREEZE 設 `V2_DAEMON=f8d7`。
- 授權：使用者 2026-12-02 在本會話：「效能模式關了，可以跑步驟 2」。只在 job 內執行；**不是部署**。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。
- attempt 編號接續第二輪（A1–A4 在 `dp-ca1b-20261201/`、`dp-ca1b-r2-20261201/`），本次為 **A5**，FREEZE `17b40fc8…2767e`（雜湊先記在 job 目錄外）。

## 判讀（`A5/ca1b-judge.json`；FREEZE §A、§B 門檻與第二輪相同）

**`GO`**：`f8d7` 同時通過 p50、stop 數與語意三道門檻。`f8d4` 的 A4 `GO` 沒有轉移，這是 `f8d7` 自己的判決。

| 項目 | v1 | v1b | v1.5 | v2（`f8d7`） | 門檻 |
|---|---|---|---|---|---|
| 樣本（rc≠0） | 30（0） | 30（0） | 30（0） | 30（0） | ≥ 24 |
| 派送 p50 | 252.41 ms | 258.78 ms | 178.43 ms | **38.60 ms** | v2/v1 = **0.153** ≤ 0.40 |
| 介面 tracer stop 數中位數 | 1284.5 | | 815.5 | **19** | v2/v1 = **0.015** ≤ 0.10 |
| v1.5/v2 p50 | | | 4.62 | | ≤ 1.5 才選 v1.5 ✘ |
| G 類語意 FAIL | 0 | | 0 | **0**（22 項 G 全過） | v2 必須全 PASS |
| daemon 死亡（每 100 次請求） | | | | 0 | ≤ 1 |

- A/A：v1/v1b = 0.975（容許 ±0.10）。
- 應紅對照 v2x（`f8c4` 以 `-DF8C_TEST_BREAK_RC` 建置）：G 類 `rc0` FAIL（got 1, want 0），**有紅**。
- 孤兒 0；`f8d7` 的 log 為空（沒有 handler 被訊號結束的紀錄）。
- 和 `f8d4`（A4）比：v2 p50 38.43 → 38.60 ms，stop 中位數 19 → 19，語意一樣全過。改寫成 Rust 沒有可觀測的效能差。

## 條件

- 「效能模式」由使用者確認已關閉；開跑前 `burst-probe.py preflight 2` 兩次峰值都是 60.2 °C（`cpu-1-1-1`），電池 34.9 °C（`A5/preflight.txt`）。使用者 12-01 指示不等熱態穩定。
- 執行期間（`A5/thermal.log`，177 個樣本）：CPU 最高 72.6 °C、電池最高 34.6 °C、MemAvailable 最低 2356 MB；guard 沒有中止。
- 啟動器 v3：runner `SigBlk=0000000080000000 SigIgn=0000002000000001`（bit 12 已清）。

## job 準備（與 A4 的差異）

- `out8/` 是 A4 的 job 副本，三個檔案依 `deployed.sha256` 核對通過；`proot-fast8` 仍是 `4a6bc677…`。
- `run-copy-l2s.sh` 由 A4 那份只把 job 路徑換成 A5（`PROOT_L2S_DIR`、`PROOT_LOADER`、tracer 路徑），其餘相同；不發布。
- `f8d7` 以 `build-f8d7.sh` 重建，允許清單是 `readlink -f <J>/out8/bin/proot-fast8`（runner 有核對）：7／7 PASS，`cargo test` 9／9（`A5/build-launch.out`、`A5/ca1/f8d7.hardening.txt`）。原始碼、工具鏈與 `f8d7-device-build-20261202` 相同，離線建置。
- 只有允許清單和步驟 1 那支不同，所以兩支執行檔的雜湊不同（`acd21d1e…` vs `8bd16677…`）。

## 清理與現役

- runner 收尾以 TERM 結束自己登記的 4 個 daemon（`shard-daemon` v1／v1b／v15、`f8d7`），pid 記在 `A5/dp-ca1b.log`；沒有其他 kill。
- `snap-start.txt` 與 `snap-end.txt` 相同：Stable `:1` 與 6 個現役雜湊沒變。

**GO 只是實驗判決，不是部署授權。** 下一步（步驟 4 的部署設計、殘餘風險表態、部署授權）都要使用者另行決定。
