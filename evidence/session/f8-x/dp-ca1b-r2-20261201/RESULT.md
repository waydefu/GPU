# DP-CA1B 第二輪結果（2026-12-01～02，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` §5 第 1 項（main `7a9bdea`）。runner、`f8d4`、語意清單與首輪 A1 相同（跟 `c115fbe` 沒有差異），唯一的變更是啟動器 v3（取 PR #78 版）。
- 授權：使用者在本會話確認第二輪要跑這一項，並指示不等熱態穩定；A2 中止後，使用者指示「重跑一次，不等」，再中止就停止。紀錄見各 attempt 的 `RUN-NOTE.txt`。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。

## Attempt 一覽

| attempt | FREEZE | 結果 |
|---|---|---|
| A2 | `5798ea5a…67f8` | **INVALID（基礎設施，溫度中止）**。23:37:20 進入 daemon 請求階段時，CPU 在 2 s 內從 38.3 升到 86.5 °C；10 個 cell ok（c1–c5、sem-v1／v1b／v15／v2／v2x），判讀器沒有執行。 |
| A3 | `35881be3…` | **INVALID（基礎設施，溫度中止）**。00:07:50 跑完 6 個 cell 時，CPU 在 4 s 內從 29.7 升到 89.2 °C。開跑前 CPU 30.8 °C、電池 16.7 °C（外接散熱）。依使用者指示停止，不再重跑。 |

**DP-CA1B 第二輪沒有判決**。首輪 A1 的 `NOT_GO` 照樣保留，它的 SIGPIPE 成因已由 `dp-ca1b-20261201/CORRECTION-20261201.md` 更正。

## 啟動器 v3 的實測

兩個 attempt 的 `launch.out` 第二行都是 `SigBlk=0000000080000000 SigIgn=0000002000000001`：bit 12 已清掉，bit 31 是 Bionic 保留的。

## A2 已完成的語意資料（只作診斷，不是判決）

`A2/ca1b/semantic.tsv`：v1、v1b、v15、**v2** 的 `pipe:seq 1 1000000 | head -1` 和 `pipe:yes | head -1` 都是 **PASS**，參考端已經不再印 Broken pipe。G 類 FAIL 只剩應紅對照 v2x 的 `rc0` 與這兩項（rc 0→1），跟設計一致。這支持「首輪兩項差異來自 termux-bg-run 的 SIGPIPE 阻擋」的更正。但 A2 是 INVALID，缺 daemon 存活與 stop 數，不能據此判 GO。

## 中止的共同型態（給任務包設計者）

三次溫度中止都發生在負載突然升高的瞬間，而且是最高 CPU 感測值在 2–6 s 內從 30–40 °C 衝到 86–90 °C：首輪 DP-EXITKILL A2 是 90.3 °C，本輪 A2 是 86.5 °C，A3 是 89.2 °C。前後的平均溫度都很低，A3 開跑前只有 30.8 °C。`f8x-guard.sh` 取所有 CPU zone 的最大值，只要一個樣本 ≥ 85 °C 就中止，所以在這支手機上，只要 burst 碰到熱點感測器，結果就可能是 INVALID。這不是本次可以自行調整的門檻（必須在看到資料前凍結），要不要改成連續 N 個樣本、改用中位數感測器或其他規則，需由任務包設計者與使用者決定。

## 清理與現役

- 中止後留下的本 job 程序都依 pid 清除，紀錄在各 attempt 的 `cleanup-construction.log`：A2 是 v2x 的 `nohup sleep 600`、它的 tracer 和 f8d4 handler；A3 是 v1 的 `nohup sleep 600` 與它的 tracer。這是 `RESIDENT_TTL_S=0` 加上中止打斷收尾的結果。
- 兩個 attempt 結束後，Stable `:1` 與現役雜湊都和執行前一致。
