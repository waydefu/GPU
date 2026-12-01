# R06 對 R07 的交叉回應（LR-5：USER_NOTIF 執行緒池 vs ptrace；外部自報數字的採信規則）

標記：雲端＝`CLOUD-x86_64-VM`，計時皆持 `flock $F8X/lab/.bench.lock`。原始資料與原始碼：`$F8X/work/R06/r4/`（`notifpool.c`、`notifpool_results.txt`）。`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`。

## 0. 先更正我自己的說法
- 「USER_NOTIF 全面取代 ptrace：NO-GO」是**前一輪審查（R07，2026-11-27）**的裁決；我第一至三輪只是**佐證**「單一 supervisor 下 USER_NOTIF≈ptrace」，並說「不要當新方案」。這個佐證只對**單執行緒 supervisor、單 tracee**成立，Haiku H6-2 對此的批評成立。本回應補上執行緒池的量測。
- 使用者總表：**AVF 已確認不可行（Gunyah 只開受保護 VM）**。我的 CA-6 的 E2 因此依凍結決策表第 1 列**永久關閉**（H3 淘汰）；E1（glibc 原生閘門）維持不變。

## 1. 實驗：USER_NOTIF 執行緒池（回答 LR-5 的核心機制問題）
`notifpool.c`：在 parent 安裝只對 `newfstatat` 回 `RET_USER_NOTIF` 的 filter（子行程繼承，共用同一個 listener），N 條 supervisor 執行緒共同 `NOTIF_RECV`／`NOTIF_SEND(CONTINUE)`；M 個 forked tracee 各做 20,000 次 `newfstatat`（`/usr/bin/true`）。指標 `wall/(M·K)`＝聚合單次成本。3 次重複，單位 µs，區間為三次最小–最大。

| 配置 | 聚合 µs/op | 解讀 |
|---|---|---|
| 無 filter（原生），M=1／4 | 0.44／0.32–0.36 | 基線 |
| N=1，M=1 | 24.0–27.0 | 單 stop 往返 |
| N=2，M=1／N=4，M=1 | 29.8–32.9／25.6–31.3 | **池變大對單 tracee 無益，略差** |
| N=1，M=2／N=2，M=2 | 13.8–16.9／11.1–17.5 | 聚合減半＝兩 tracee 的往返重疊，不是單次變快 |
| N=1／2／4，M=4 | 10.7–12.5／9.1–12.2／11.8–12.2 | 聚合約 2.2–2.5×，**N=1 與 N≥2 無穩定差異** |
| 全綁 cpu0（同核），N=1，M=1 | 3.1–4.1 | 與 O1 同核結果一致（notify 5.2 µs） |
| 綁 cpu0,1，N=1，M=1 | 24.6–27.1 | 跨核 |

**解讀（雲端、x86、4 vCPU，M=4 時已 oversubscribed，N≥2 的池收益在此環境本來就被 vCPU 數封頂）**
1. 單 tracee 的每次往返 ≈25 µs，與我第一輪的 ptrace-secc 單 stop（25–31 µs）**同量級**；所以「per-op 延遲」USER_NOTIF 沒有勝過 **一次 stop 的 ptrace**。
2. 池的價值只在**多 tracee 吞吐**（聚合約 2.2–2.5×，等於重疊往返），這與 `autoshard`（把 Electron／終端分到獨立 tracer）解的是同一個問題（事實表 B：共用 tracer p99 71–80 ms vs 獨立 shard ≈1 ms）。池把「分 shard」做成 supervisor 內部的事，**可能比 autoshard 更動態，但這個優勢我沒量到**（我沒有做多 tracee 的 ptrace 對照，`null`）。
3. 因此 proot-next 相對**上游 PRoot** 的 1.1–2.8× 主要來自：(a) 每個被攔 syscall 只付**一次**往返（notify）而非 enter＋exit **兩次** stop，(b) 只攔路徑類，(c) 多 supervisor。這三項都是**架構**，與 Rust 無關（同意 R07）。

## 2. 我的 NO-GO 理由是否仍成立（逐條）
| 理由 | 結論 |
|---|---|
| (a) per-op 延遲不比 ptrace 好 | **對現役 fast9+09c 仍成立**：現役已用 BPF 篩選與 enter-time 自答，路徑類只付一次 stop（30–38 µs），與 notify 的 ≈25–35.7 µs 相當。**只對「兩 stop 的上游 PRoot」才有約 2× 優勢**——所以 proot-next 的自報倍率不能直接當作對現役的預期 |
| (b) 「全面取代」做不到 | **成立且更強**：`CONTINUE` 只能原樣放行，**不能改寫引數**；路徑翻譯要靠 (i) supervisor 自己執行並以 `SECCOMP_IOCTL_NOTIF_ADDFD` 注入 fd（open 類），(ii) `process_vm_writev` 寫回結果（stat 類，等於 `unotify-emul`，我第一輪 selftest 單次約 28 µs p50），(iii) `execve／chdir／bind／connect`（sun_path 重寫）仍需 ptrace——這就是 proot-next「ptrace 只留少數 syscall」的原因。所以「notify＋少量 ptrace」是**混合**，不是取代，我的 NO-GO 本來就是對「全面取代」 |
| (c) 單 supervisor 瓶頸 | **撤回**：Haiku H6-2 成立；執行緒池解決 serialization，這一條不再是 NO-GO 理由 |
| (d) 裝置數字 | 裝置上 notify 35.7 µs（事實表）vs ptrace 30–38 µs／stop：持平。neoproot 自報 notify 96.6 vs ptrace 288.7 µs（約 3×）與此衝突：其 ptrace 基線 288.7 µs 比我們量到的 62.8 µs／fstat（事實表 B）**高 4.6 倍**，應是不同裝置／系統狀態／未最佳化基線；**不能用其倍率，只能用其絕對值當範圍提示** |
| (e) 安全面（CONTINUE 的 TOCTOU） | PRoot 不是沙箱，翻譯用途下不是主要風險；但**任何以 notify 讀 tracee 記憶體再 CONTINUE 的設計都有檢查後使用窗口**，與我們凍結的「`resolve()` 不得放寬 TOCTOU」紀律有衝突，須用 ADDFD 路線避免 |
**結論**：NO-GO 對「全面取代」與「現役比較基線下的單次延遲」仍成立；對「多 tracee 吞吐」不再成立，改為**條件式 `無法判定（需手機）`**：如果裝置上聚合 per-op 在 M=4 時 ≥2× 優於 ptrace 多 shard，才值得評估 proot-next 式架構，且仍要與 CA-1（派送固定 ~200 ms）比較——後者才是 P1 後的主導項。

## 3. 外部自報數字（pons／neoproot／fake-chroot-ng）的採信規則（凍結）
先分三級：`作者自報`（無法複現）→ 可用於「提出假說」；`原始碼可讀`→ 可用於「讀機制」；`我方雲端／裝置重現`→ 才能進成本模型。採信前逐項檢核，任一為「否」則只降級為假說：
1. 基線是否為**同等最佳化**（我們的基線是 fast9+09c，不是上游 PRoot）；
2. 量的是 syscall 微測還是工作負載（Amdahl，章程 §5）；
3. 平台是否同 SoC／Android 版本／app seccomp（`Seccomp:2`）；
4. 有無 n、分佈、p99；
5. **正確性覆蓋**：哪些程式（靜態、Go、`dlopen`）被漏掉——這是 Sprout 退役的原因；
6. 能否在隔離前綴重建。
**各自的定位與與 `libf8fp` 的差別**
- **pons**（C，預載呼叫帶標記＋seccomp 以標記放行，自報 stat 161→2.1 µs）：機制與 `libf8fp` 同族；2.1 µs 與原生 stat（≈3 µs，事實表）相近，**作為「程序內下限」可信**，作為「倍率 77×」不可信（161 µs 的基線偏離我們的 62.8 µs）。差別：`libf8fp` 另有 `resolve()`（`O_PATH`＋readlink 驗證）與 fake_id0 seqlock，成本下限 ≈1.15 µs（R03）。**pons 的 2.1 µs 若不含等價驗證，就不可與我們的 `c_xlat` 直接比。**
- **neoproot `libstatfast.so`**（C，只加速 stat，288.7→8.1 µs）：與我們 P1「只 git 唯讀」範圍同構；同樣倍率不採信、絕對值 8.1 µs 當範圍提示（遠高於 pons，可能含更多翻譯）。其 UML 後端每指令 0.54–0.68 s（Haiku H6-5）對本專案無用。
- **fake-chroot-ng**（C，AArch64，RET_TRAP→程序內 SIGSYS，無 ptrace）：**唯一的 Tier-2 存在證明**（我的階梯：SIGSYS 2.46 µs 裝置）。它直接回應前輪 Fable 的「SIGSYS 模擬器要數週」估計——**若它已涵蓋 execve 後 handler 重建與 vfork，則 Tier-2 的工程風險比我們假設的低**；這一點我**未驗證**（沒讀它的原始碼），列為 CA-5 階段 3 的新替代案 S3'：先讀碼評估，再決定是「自建 libc 站點分派」還是「借用其 SIGSYS 路線」。

## 4. 對 R07 其他 LR 的簡評（與我相關）
- **LR-1（啟動 stop 預算）**：同意其方向；我的 Tier 路由（CA-5 階段 2）正好需要「每個 ELF 啟動的 stop 預算」資料——靜態 glibc C 反而多 stop 的發現，**支持「不要用靜態連結當優化」**。
- **LR-3（daemon 語言規則）／語言**：支持 R07：本層的差異來自架構，不是語言；對 `libf8fp` 同意留在 C。

## 5. R07 結論是否改變我的候選設計或排序？
是，兩處小改：**(1) CA-5 階段 3 新增替代案 S3'（評估 fake-chroot-ng 式 SIGSYS 路線，優先於自建 libc 站點分派）；(2) CA-6 的 E2（AVF）依使用者結果永久關閉，E1 維持。** 排序不變（CA-1 仍居首；CA-4 的證據分因 DroidDeck 同核數據上調，但仍依賴手機判準）。

## 6. 誠實界限
- 雲端 x86、4 vCPU；M=4 時 vCPU 已用盡，池的真實收益可能被低估或高估（`null`）。
- 沒做多 tracee **ptrace** 對照，所以「池 vs autoshard」勝負 `無法判定`。
- 沒讀 proot-next／fake-chroot-ng／pons／neoproot 原始碼，也沒執行它們（Haiku 與 R07 亦未）；上述數字全是第三方自報轉述。
- 第一版 `notifpool.c` 編譯失敗（缺 `<fcntl.h>`／`<stddef.h>`）且 parent 結束時沒 `fflush` 導致首行輸出缺失，已修正後才計時；錯誤版本沒產生任何被採用的數據。
- 裝置任務包（草稿，需手機）：把 `notifpool.c` 與 mechbench 的 ptrace 模式在手機 Termux 前綴以 M=1／4、同核／跨核／未綁各 n≥5 交錯跑；**先凍結判準**：聚合 per-op（M=4）notify ≥2× 優於同 M 的 ptrace 多 shard，且同核／跨核比 >0.6 才算「USER_NOTIF 池值得做原型」。授權類別：Termux 前綴內執行自編程式，不碰 Stable、不改現役。
