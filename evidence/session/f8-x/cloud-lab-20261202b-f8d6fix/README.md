# F8-X 雲端實驗室：`f8d6` TracerPid 修正後的重跑（2026-12-02，Opus，`CLOUD-x86_64-VM`）

> 全部在雲端 x86_64 進行，**不是手機實測**。受測的是 main `0b67254`（PR #82 之後）的 `f8d6.c`，加上本次新增的 client `f8c4.c`。沒有部署。

## 背景
PR #81 在手機上證實，`f8d6` 的身分閘可被 comm 偽造；PR #82 修正。修正後要在雲端重跑語意清單與 fuzz。上一批的更正說明見 `../cloud-lab-20261202-hardening/CORRECTION-20261202.md`。

## `BEHAVIOUR/`：建置、語意、冒充、拒絕路徑
| 項目 | 結果 |
|---|---|
| `build-f8d6.sh`（PR #82 版，gcc 13.3／clang 18.1） | 兩者都 0 警告，6／6 PASS；去掉硬化旗標的應紅對照 6／6 FAIL、rc=5 |
| `test-f8d6-gate.c`（原生與 guest 內） | 都 PASS：新解析讀到真實 TracerPid（0／454），舊解析被騙成 12345（應紅），exe 清單判定正確 |
| **端到端冒充**（`spoof.c`）：未被追蹤的原生程序把自己命名為 `TracerPid:<T>`（T＝一個執行中、在允許清單內的 tracer），直接連 daemon | 修正前（`2a288b9`）：回 `pid N` 與 `rc 0`，**冒充者的指令被執行**。修正後：回 `rc 125`，指令沒有執行 |
| 語意清單（22 項 G 類） | 修正後 `f8d6` 搭配 `f8c3` 或 `f8c4`：22／22 PASS，兩者逐列相同 |
| 允許清單不含 caller 的 tracer | 拒絕，client 原地執行（guest 的 TracerPid 等於 caller 的） |
| **拒絕路徑的 client 競爭**（`race.sh`） | 記憶體閘（1 GB）：`f8c3` 40 次中 36 次 rc 141、指令沒有執行；`f8c4` 40／40 原地執行，每次剛好一次。並行上限（max_active=1）：`f8c3` 19／20 失敗，`f8c4` 20／20。強制競爭（connect 後延遲 0.2 s）：不加 `MSG_NOSIGNAL` 的應紅版 40／40 rc 141，`f8c4` 40／40 成功 |

`functional.txt` 的記憶體閘那兩行（rc=141）就是這個競爭第一次露面的地方。

## `ET04B-FUZZ/`：fuzz 第二次重跑
`FREEZE.md` 先寫入並在本機提交（`3cf71e7`，03:02:58 UTC）後才開跑（03:03:05–03:10:10 UTC）。Harness v4 讓 fuzz 控制 comm（取自 client 訊息第 2 欄），並加上身分檢查：解析走完時，若 T 不是真正的 tracer，就 abort。

| 判準 | 結果 |
|---|---|
| 1．記憶體 harness 有效（redC） | **MET**：3 個種子都找到 `split0` 讀取越界與 `handle` 寫入越界 |
| 2．身分檢查有效（修正前 `f8d6`） | **MET**：3／3 種子都自行找到繞過，例如 comm=`/tmTracerPid:99` 搭配 T=99。輸入見 `unfixed-bypass-inputs/` |
| 3．修正後 `f8d6`（3 種子 × 120 s） | **PASS**：0 記憶體錯誤、0 次繞過、0 crash／timeout／OOM；`reached_end` 109,119–235,543 |
| 4．允許清單會擋 | **MET**：380 萬次輸入，`reached_end` = 0 |

工具錯誤留痕：分析腳本 v1 在重放時，遇到 oracle 印出的非 UTF-8 comm 位元組就崩潰（`analyze-v1-unicode-error.py`）。v2 只把解碼改成 `errors="replace"`，判準不變。界限同前：只到解析層，0 報告不等於沒有缺陷，沒用 MSan。

## 還沒做（部署前）
- 手機上重建 `f8d6`＋`f8c4`，並實際啟動 daemon 跑一輪語意清單（需授權）。
- 部署設計：`f8-offload` 怎麼改走 `f8c4`、daemon 由誰啟動與重啟、怎麼回退。
- 使用者對原生 daemon 殘餘風險表態，以及部署授權。
