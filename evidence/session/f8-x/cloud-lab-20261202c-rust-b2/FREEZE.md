# B2 雲端驗證凍結文件：Rust daemon `f8d7`（先於任何判決用的執行寫入，2026-12-02，Opus，`CLOUD-x86_64-VM`）

使用者 2026-12-02 同意 Fable 重新裁決的 B2（整支 Rust、允許固定版本 `libc` crate）、client 溢位修正，以及 fake-chroot-ng 任務包。本文件凍結 **雲端**部分（Fable 閘門 G1–G6 加上其審查的 f8d6 問題 F1–F4）的方法與判準。G0（手機工具鏈）、G2 的手機部分與 G7（手機新 attempt）屬手機，見交接文件。

受測：`docs/.../device-packs/ca1/f8d7/`（雜湊見 `inputs/sources.sha256`）；client `f8c4.c`（含本次溢位修正）；C 對照 `f8d6.c`（main `0b67254` 版）與修正前 `2a288b9` 版。腳本與 harness 見 `inputs/`（雜湊 `inputs/harness.sha256`）。開跑前的冒煙檢查（不屬判決）：單元測試 8/8、`build-f8d7.sh` 7/7、G2 雲端比對、各 fuzz 目標與紅對照的手工輸入、差分 harness 的 11 檔冒煙；已在 commit 訊息與 README 記錄。

## 判準（全部二元；任一 FAIL → B2 雲端驗證 FAIL）
- **G1 unsafe 範圍**：`build-f8d7.sh` 第 7 項 PASS；`g1g6-red.sh`：在 `proto`／`ident`／`daemon`／`main` 各加一個 `unsafe {}`，4／4 必須編譯失敗。
- **G2 佈局（雲端部分）**：`cargo test layout -- --nocapture` 與 `layout.c` 的輸出逐行相同；`-DLAYOUT_RED` 必須不同。
- **G3 差分**：同一批輸入餵 `cdiff`（C，`f8d6.c`，relay 模式）與 `difftest`（Rust，`f8d7` 的 `proto.rs`／`ident.rs` 原檔），逐檔比較「接受／拒絕」與正規化後的 envp＋argv。允許的差異只有一類，事先列出：**D1**，T 欄的數字超過 int 範圍時，C 的 `atoi` 截斷（未定義行為），f8d7 拒絕。其他任何差異 → FAIL。輸入集：(A) S3 乾淨語料 11 檔；(B) ET04B `fixed-s1..3` 的最終語料；(C) ET04B `unfixed` 找到的 4 個繞過輸入；(D) 本批 G4 `pipeline-s1..3` 的最終語料。
- **G3b 行為**（`drive3.sh`）：B1 冒充：`f8d7` 回 `rc 125` 且指令未執行，同批修正前 C 版必須執行（應紅）；B2 語意清單 22／22 G PASS，且 test／class／status 與 `f8d6`＋`f8c4` 那次（`../cloud-lab-20261202b-f8d6fix/BEHAVIOUR/sem-f8d6-fixed-f8c4.tsv`）逐列相同；B3 允許清單不含 caller → 原地執行；B4 記憶體閘 high → 經 daemon，low／missing → 原地執行；B5 拒絕路徑 f8c4：記憶體閘 40／40 rc 0 且 runs=40，並行上限 20／20 且 runs=20。
- **G4 fuzz**（`g4-run.sh`，與 ET04B 同語料格式與 harness v4 語意：comm 由 fuzz 控制＋身分檢查）：
  - `pipeline` 3 種子 × 120 s：0 panic／crash／timeout／OOM，每格 `reached_end ≥ 1000`。
  - 應紅 `red_unanchored` 3 種子 × 120 s（fork 模式）：每個種子都要找到 `FZ IDENTITY BYPASS`（3／3 MET、1–2 PARTIAL、0 NOT MET；NOT MET 時身分閘結論改以 B1 為準）。
  - 應紅 `red_naive` 3 種子 × 60 s（fork 模式）：每個種子都要找到越界 panic；任一種子沒找到 → 本批 G4 INVALID。
  - `wrongexe` 60 s：`reached_end` = 0。
  - `rcacc`、`options` 各 3 種子 × 60 s：0 panic。
- **G5 SIGPIPE**（B6）：daemon 啟動的新 tracer 其 `SigIgn` 第 12 位元：`f8d7` 為 0；應紅 `red_keep_sigpipe` 為 1。語意清單中的兩項管線測試必須 PASS（已含於 B2）。
- **G6 建置**：`build-f8d7.sh` 7／7 PASS（PIE、RELRO、BIND_NOW、不可執行堆疊、release profile `panic=abort`＋`overflow-checks`、`libc =0.2.191` 有 checksum、`unsafe` 只在 `sys.rs`）；應紅（`g1g6-red.sh` 的 g6 副本：全部性質都破壞）必須 rc=5 且 7 個 FAIL。
- **F1** 呼叫端以 `-r / -w <dir>` 分開寫法啟動：`f8d7` 拒絕（`tracer options`）並原地執行，指令成功；C `f8d6` 對照記錄其行為（預期組出錯誤指令、指令失敗）。
- **F2** 3 條只連線不送資料的連線，4 s 後：`f8d7`（逾時 2 s 的測試建置）handler 數為 0；C 對照記錄（預期 3）。
- **F3** 以 SIGSEGV 結束一個 handler 後：`f8d7` 日誌記錄「ended by signal 11」；C 對照記錄（預期無紀錄）。
- **F4** 呼叫端 argv[0] 為裸名稱、PATH 前置含假 `proot-fast8` 的目錄：`f8d7` 不執行假程式、指令經 daemon 成功；C 對照記錄（預期執行假程式）。
- **F5** client 溢位：已在凍結前完成並記錄（`f8c4-fix-test.txt`，ASan 紅綠），不重跑。

不在範圍：手機（G0、G2 手機、G7）、效能（G7 在手機以原門檻做）、MSan、`sys.rs` 的 fuzz（只有系統呼叫，無解析）。
