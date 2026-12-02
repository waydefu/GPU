# F8-X 雲端實驗室：Rust daemon `f8d7`（B2）與 client 溢位修正（2026-12-02，Opus，`CLOUD-x86_64-VM`）

> 全部在雲端 x86_64，**不是手機實測**。手機上的 G0（工具鏈）、G2（手機佈局）與 G7（效能新 attempt）尚未做。沒有部署。

## 背景
- Fable 重新裁決後，建議部署版改為 B2：整支用 Rust 重寫（對話紀錄；要點見 ADR §7.5）。
- 使用者 2026-12-02 同意 B2，並同意兩件事：允許使用一個固定版本的 `libc` crate，以及先修 client 的溢位。
- `f8d7` 的程式在 `docs/.../device-packs/ca1/f8d7/`：
  - `unsafe` 只在 `src/sys.rs`。
  - 解析模組 `proto.rs`、`ident.rs` 與流程模組 `daemon.rs` 都用 `#![forbid(unsafe_code)]`，`main.rs` 用 `deny`。
  - `libc =0.2.191`，`Cargo.lock` 內有 checksum。
- `FREEZE.md` 先於任何判決用的執行提交（`9272274`，04:02:59 UTC）。

## 結果（依 `FREEZE.md`）
| 閘門 | 結果 | 檔案 |
|---|---|---|
| G1 unsafe 範圍 | **PASS**：建置檢查第 7 項通過。應紅對照：在 `proto`／`ident`／`daemon`／`main` 各加一個 `unsafe {}`，4／4 都編譯失敗 | `g1g2g6/g1g6-red.txt` |
| G2 佈局（雲端） | **PASS**：`cargo test layout` 與 `layout.c` 的 60 行逐行相同；`-DLAYOUT_RED` 會不同 | `g1g2g6/g2*.txt` |
| G3 差分 | **PASS**：A 11、B 1,646、C 4、D 2,637，共 4,298 個輸入，C（`f8d6`）與 Rust（`f8d7`）的接受／拒絕與正規化 argv＋envp **零差異**（事先允許的 D1 類也沒出現） | `g3/` |
| G3b 行為 | **PASS**：冒充回 `rc 125` 且未執行（同批修正前 C 版會執行）；語意 22／22，與 `f8d6`＋`f8c4` 逐列相同；允許清單、記憶體閘照預期；拒絕路徑 40／40、20／20，每次剛好一次 | `behaviour/behaviour.txt` |
| G4 fuzz | **PASS**（身分檢查 MET）：`pipeline` 3 種子 × 120 s，每格約 880 萬次輸入、0 panic，`reached_end` 78–89 萬；`red_unanchored` 3／3 種子找到繞過；`red_naive` 3／3 找到越界 panic；`wrongexe` 的 `reached_end` = 0；`rcacc` 約 1,250 萬次／種子、`options` 約 420 萬次／種子，皆 0 panic | `g4/analysis.txt` |
| G5 SIGPIPE | **PASS**（第三次量測工具，見下方工具錯誤）：以 strace 當 tracer 時，guest 的 SIGPIPE 在 `f8d7` 為預設、在應紅 `red_keep_sigpipe` 為忽略 | `behaviour/behaviour-c.txt` |
| G6 建置 | **PASS**：7／7；應紅副本（全部性質破壞）rc=5、7 個 FAIL | `g1g2g6/` |
| F1 分開寫法的選項 | `f8d7` 拒絕（`tracer options: SeparateValue`），原地執行成功；C `f8d6` 組出 rootfs=`/usr/bin/env` 的錯誤指令，指令失敗（rc 1） | `behaviour/behaviour.txt` |
| F2 閒置連線 | `f8d7`（測試建置逾時 2 s）4 s 後 0 個 handler；C 仍有 3 個 | 同上 |
| F3 handler 被訊號結束 | 以 SIGABRT（`panic=abort` 的實際當掉方式）：`f8d7` 記錄「ended by signal 6」，C 沒有紀錄 | `behaviour/behaviour-b.txt` |
| F4 假的同名 tracer | C 執行了 PATH 上的假 `proot-fast8`；`f8d7` 執行驗證過的執行檔，假程式沒有執行 | `behaviour/behaviour.txt` |
| F5 client 溢位 | `f8c4` 修正前 ASan 報 `global-buffer-overflow`；修正後放不下就原地執行，daemon 收到 0 位元組 | `f8c4-fix-test.txt` |

## 工具錯誤（留痕，判準未改）
- **G5 第 1 次**（`drive3.sh` B6）：指令結束後才讀新 tracer 的 `/proc` 狀態，tracer 已經不在，讀不到，兩版都顯示 0。判 INVALID。
- **G5 第 2 次**（`drive3b.sh`）：改在指令執行中讀 tracer 的 `SigIgn`，但 PRoot 自己會忽略一大串訊號（兩版都是 `7ffffffe7fc0d053`），看不出 daemon 傳了什麼。判 INVALID。
- **G5 第 3 次**（`drive3c.sh`）：先在原生端確認 strace 會原樣傳遞訊號處置，再改用 strace 當呼叫端 tracer。這次有效。
- **F3 第 1 次**：`kill -SEGV` 對 Rust 程式無效。Rust 執行期裝了 SIGSEGV 處理器（偵測堆疊溢位），不是 guard page 引起的 SIGSEGV 不會結束程序。第 2 次改用 SIGABRT 才有效；SIGSEGV 的情形照實記錄。
- 這幾次無效量測的原始輸出都保留在 `behaviour/`。

## 觀察（不在判準內，列入部署設計）
- `f8d7` 和 `f8d6` 一樣，只在 exec 前重設 SIGPIPE。daemon 自己被忽略的其他訊號會一路傳給 guest：G5 第 3 次量測中，daemon 從背景啟動，SIGINT、SIGQUIT 都被忽略。
- 部署時，daemon 應以乾淨的訊號狀態啟動，例如沿用啟動器 v3 的做法；或在下一版把所有訊號都重設回預設。

## 未發布
執行檔與 fuzz 語料不發布，只列雜湊：`binaries-not-published.sha256`、`g4/NOT-PUBLISHED.tsv`。
