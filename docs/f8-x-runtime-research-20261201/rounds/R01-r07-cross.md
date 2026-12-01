# R01 對 R07 的交叉回應（`CLOUD-x86_64-VM`；原始檔 `work/R01/ca1/r07/`）

## 1. 回答 R07 §6 對我的三問

**(a) 靜態 glibc client 的「少 stop」理由不成立，我撤回該理由；靜態本身仍留，但改用另外兩個理由。**
- 實測（上游 PRoot，`-v 5` 數 `sysenter start`，只含 client 自己、不含子指令；`stops.txt`）：動態 glibc **18**、靜態 glibc **17**、靜態 musl **12**。靜態 glibc 沒有比動態少（R07 量到「更多」，wait4 33 vs 27；我的口徑不同，結論方向一致：**沒有少**）。靜態 glibc 的構成含 brk×5、`readlinkat`（`/proc/self/exe`）；musl 為 brk×2。
- 端到端（含 daemon 往返，持鎖，n=30×2 輪交錯；`client-timing.txt`）：動態 15.4–17.6、靜態 glibc 17.6–18.0、musl 14.8–16.9 ms p50。**組間差 ≤3 ms 且兩輪排序不一致，無法分辨**。
- 保留靜態的理由（皆非效能）：(1) 不依賴 guest 的 `ld.so`／glibc 版本（rootfs 升級不會弄壞 client）；(2) **不被 `LD_PRELOAD=libf8fp.so` 干擾**——P1 在 proot-fp 下會預載 libf8fp，動態 client 會被載入該函式庫，靜態的不會；(3) 建置一次即可。若工具鏈有 musl（雲端 `apt install musl-tools` 可行；aarch64 需 `aarch64-linux-musl` 或 `zig cc`，**未驗證**），則優先 musl（少 5–6 stop，但差異在噪音內）。
- 附帶：靜態 glibc 的 5 次 brk 是 PRoot heap 模擬的 stop——我先前降級為雜項的 H1（移除 heap 模擬）在「大量短命小程式」才有意義，這是一個例子，但仍只省 ≈5 stop。

**(b) daemon 解析 `/proc/<T>/environ`／`cmdline` 與 client 訊息：我沒有做過 fuzz，現在做了，原型有真實漏洞。**
- 方法：`f8d.c` 以 `-fsanitize=address,undefined` 建置（`-DFUZZ` 只在 fork 前 `_exit`，不改解析），自寫突變 fuzzer（`fuzz.py`：欄位位元翻轉、截斷、插入、錯誤 `elen`＝0／1／10^6／2^31／2^63−1、隨機 T、有無 fd；兩個 dummy「tracer」其 environ 為 5 與 400 個變數）。每種子 1500–2000 則訊息。
- **原版：seed1 899 筆、seed2 1074 筆報告**，兩類：① `f8d.c:37` **heap-buffer-overflow（寫入）**：`argv` 陣列只依 `2*(na+ng)+64` 配置，**未計入呼叫者 tracer 的 environ 項數**；真實 Termux tracer 環境變數若超過約 60 個就觸發，**不需惡意**；② `split0` **stack-buffer-overflow（讀取）**：訊息內宣告的 `elen` 可大於實際長度。另有一個設計缺陷（非記憶體錯誤）：**T 由 client 自報**，同 uid 的任何 guest 行程可令 daemon 讀「任意 pid」的 cmdline／environ 並以其 argv 啟動 proot（confused deputy）。
- **修正與驗收**：(1) 配置數＝`nt+na+ng+64`；(2) 四個欄位 NUL 以 `memchr` 保證在長度內，`elen ≤` 剩餘長度；(3) **T 不信任 client**：以 `SO_PEERCRED` 取 client pid、驗 uid，再從 `/proc/<peer>/status` 讀 `TracerPid` 必須等於 T（紅色對照：fuzzer 自報 T → 回 `rc 125`，已驗）；(4) 另建議：`/proc/<T>/exe` 必須是允許清單內的 proot（f8-shard 現有同類限制，原型未做）。修正版同一 fuzz：**seed1／2／3 各 2000 則，0 筆報告**（`asan-pf-*.log`；對照原版同 seed 仍紅）。
- 結論：**C 的這個面確實是攻擊面，R07 的要求（fuzz／sanitizer 作驗收）成立，我把它列為 CA-1 的 GO 條件**。我不因此主張換 Rust：這些缺陷是「靜態可由 sanitizer 在數分鐘內找到的邊界錯誤」，修好後 fuzz 乾淨；Rust 能預防此類（除 `unsafe` 的 SCM_RIGHTS/`libc` 呼叫段，R07 §E 已指出 std 無穩定 SCM_RIGHTS），但**真正的設計缺陷（信任 client 自報的 T）與語言無關**，Rust 版同樣會犯。
- 限制：修正版未重跑完整功能測試與計時（以 §3 為準：只有解析修補，路徑不變，預期無差異，`未驗證`）。

**(c) `PTRACE_O_EXITKILL`**：與 CA-1 無關（它是 PRoot 自身的 tracer 生命週期）；我不評論，屬 R03／Opus。

## 2. 挑戰 R07 的 LR-1（啟動 stop 預算）
- 我支持「啟動 stop 預算」作為指標，但指出**口徑會改變結論**：wait4 計數（R07）vs `sysenter start` 計數（我）對同一二進位給出不同絕對值；且 `-v 5` 的 sysenter 不含 PRoot 的 exit 側 stop，也不含 seccomp 不攔截的 syscall。**請 LR-1 固定口徑並同時報兩者**，否則「靜態 glibc 更多／更少」會隨口徑翻轉。
- 外推限制：stop 數在 x86 上游 PRoot 與 aarch64 fast9+09c 不同（fast9 的 kompat-lean 已去掉 futex／epoll／fcntl 等 stop；glibc 啟動的 brk／prctl 在現役是否仍 stop，我沒有證據）。LR-1 的預算必須以**現役 binary** 在裝置上量，雲端排序只作假說。
- LR-3（daemon 語言決策規則）：我同意「架構與語言分開」。補一條規則：**daemon 若解析來自較低信任方（guest）的二進位訊息，驗收必含 sanitizer fuzz；語言選擇次於信任邊界設計**（上述 T 自報問題即例）。

## 3. 對我候選的影響（一句話）
R07 不改 CA-1 的架構與排序（C vs Rust 差 ≤1 ms），但把「ASan＋fuzz 乾淨」與「T 以 `SO_PEERCRED`＋TracerPid 驗證」加為 CA-1 的 GO 條件，並撤回「靜態＝少 stop」的說法（靜態留作免 `ld.so`／免 `LD_PRELOAD` 干擾，優先 musl 若可建置）。

## 4. 工具錯誤與誠實界限
- `apt-get install musl-tools` 在雲端執行（為了建 musl client）；未改其他系統設定。
- 第一版 fuzz 訊息組裝函式有誤（多餘切片），已改為單純 `\0` 連接後才開始計數；表中數字皆為修正後。
- fuzz 是黑箱突變加 ASan，非覆蓋導向；`0 報告`不等於無缺陷。修正版的 `SO_PEERCRED` 閘門在 fuzz 中把多數訊息擋在早期（gate 紅色對照已確認），因此 fuzz 解析器時我另建「不含閘門」的 `f8d-parserfix`，兩者分別驗。
- 以上全是 x86_64、上游 PRoot；aarch64／fast9 的 stop 預算 `null`。
