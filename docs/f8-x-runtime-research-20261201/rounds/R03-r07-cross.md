# R03 對 R07 的交叉回應（`CLOUD-x86_64-VM`，計時持 `.bench.lock`；原始檔 `$F8X/work/R03/r07/`）

## 1. 回答 R07 §6：「stop 數差 7」＝ 7×c_rdv，還是更大的 runtime 效應？
**結論：成立（≈ 7×c_rdv），沒有更大的 runtime 效應，但它小到接近量測解析度。** 我用 R07 同款 PRoot（上游 `c0b2d09`、`-r /`）做受控微程式（`r07/a.c`、`b.c`、`c.c`）：
- `a`：空 `main`；`b`：`open+read+close /proc/self/maps`（Rust glibc 的 main 前動作）；`c`：7 次 `stat`（人為製造 +7 個路徑類 stop）。`strace -e trace=wait4`（與 R07 同法，**不加 -f**）：a=22、b=23、c=29。
- 牆鐘（`hyperfine -N -w20 -r600`，3 輪交錯，四組含 `a` 重複為負對照 `a2`；`hf-big{1,2,3}.json`）中位數 ms：a 5.43/5.57/5.11；a2 5.58/5.22/5.35；c 5.83/5.77/5.42；b 5.54/5.69/5.55。平均差：**c−a ≈ +0.31 ms ≈ 44 µs／wait4**（與 VM 未綁 c_rdv 30–60 µs 一致）；a2−a ≈ +0.01 ms（負對照乾淨）；b−a ≈ +0.2 ms，其中原生就 +0.1 ms（核心產生 maps 文字），所以 stop 項僅約 0.05–0.1 ms。
- 加註：**b 只多 1 個 wait4**（open+read+close），而 **R07 說 Rust 比 C 多約 7 個 wait4**，所以 Rust 的 +7 不是來自 `/proc/self/maps` 這一個動作本身，而是 Rust runtime 的其他初始化路徑（stack guard、`std::rt` 等）；歸因「`/proc/self/maps` 是唯一結構性原因」證據不足（`strace` 看到的是 syscall 存在，不等於這 7 個 wait4 的來源）。
- 以 R07 自己的表回歸「PRoot 額外牆鐘 vs wait4」：musl 4.19 ms/15、C 動態 4.41/22、dash 4.78/28、Rust glibc 4.95/29、bash 5.58/63、python -I -S 9.52/121、python 13.68/182。各段斜率：C vs musl ≈31 µs/stop、Rust vs musl ≈54、bash vs dash ≈23、Python vs bash ≈68。即每 wait4 約 23–68 µs，**沒有超線性的 runtime 項**；Python 偏高（≈68）是路徑類 stop 比例高＋讀檔，不是額外機制。

## 2. 挑戰 LR-1「啟動 stop 預算」（量測方法與外推）
1. **統計力不足**：E1 以 n=60、σ 0.5–1.2 ms 去分辨 0.2–0.3 ms 的差距（R07 自己寫「接近雜訊」）。我的 a/a2 負對照顯示「同一程式」區塊間漂移 0.1–0.35 ms。要驗 LR-1 至少 n≥600、ABBA 交錯、含 a2 型負對照；否則 `C vs Rust glibc 差 0.5–0.8 ms` 不能當證據。**部分成立（方向對、效果大小無法判定）**。
2. **wait4 不是固定單價的 stop 代理**：b 的 open+read+close 只加 1 個 wait4，c 的 7 次 stat 加 7 個。各類 syscall 的 stop 數與工作量不同，Δwait4×c_rdv 的乘法只在同類 syscall 上成立；應以「路徑類 syscall 次數」記預算。
3. **下限不是 stop**：PRoot 啟動 ≈4.4–5.5 ms 其中 user 3.2–3.5 ms、sys 1.3–1.8 ms（`hf-r07.txt`），這是 PRoot 自己的初始化；musl 靜態只省掉其上的約 1 ms。而且我的綁單核對啟動無益（a-pin 6.1 vs a 5.6 ms，E11 同結論）。
4. **外推到手機的乘數太寬**：「裝置每 stop 30–46 µs」與同 SoC DroidDeck（H5-1：同核 6.2、同叢集跨核 34–36 µs）差約 6×。LR-1 的裝置收益 `Δ×c` 範圍因此 0.04–0.3 ms；再乘 P1 已把路徑類 stop 移出 ptrace（libf8fp 蹦床）的事實，**glibc 動態程式在 fast9+09c 上的啟動 stop 預算比上游 PRoot 小得多**，R07 的 Δ=7–14 是上游數字。LR-1 在 fast9 上很可能落到「差 <5%」的淘汰條件，我支持 R07 自己的淘汰條款。
5. **musl 靜態不被 libf8fp 攔截**（R07 已寫）：看到真 uid／真路徑，這是**正確性差異**，優先於效能；我建議「驗收 stop 預算」只用於不涉及 uid／路徑語意的 client（例如 CA-1 的 SCM_RIGHTS client）。

## 3. 對 LR-4／LR-5 的小註（我可量的部分）
- LR-5(b)（USER_NOTIF 單執行緒池也難勝過不陷入）：雲端 `E4` 同核 unotify 4.4–5.8 µs、跨核 28–30 µs，行程內 sigsys 1.7–2.5 µs：只有在「同核＋少 stop」才縮到 2×內；多執行緒池主要降排隊，**不降單次喚醒**（W 不變）。支持 R07。

## 4. R07 對我的候選（CA-4）的影響
- 一句話：**R07 的語言結論不改變 CA-4 設計；但 H5-1（同 SoC DroidDeck：未綁 15.5／同核 6.2／同叢集跨核 34–36／跨核自旋 ≈20 µs）與我的 VM 模型（未綁≈跨核 29.5、同核 4.1、自旋 17）形狀幾乎相同，使手機 W「昂貴」的先驗上升**——H-O8 變得更可信，SPIN-01 的矛盾更像是 F8 實作／環境差異（X4/X5）。我的原創性主張已撤回（同核已有先例）。
- CA-4 排序由第 6 升為**第 4（CA-1 > CA-2 > CA-3 > CA-4）**，但仍受 Amdahl 限制：DroidDeck 自己的 stat 也只 1.84×，P1 後邊際小；先跑 DP-IPI／DP-PT，並記錄 F8 實際 tracer／tracee 落點（H5-2）。
- 誠實界限：x86 VM、上游 PRoot、單機；b/c 的效果 ≤0.3 ms，僅 3 輪，無 CI；`wait4` 代理由 R07 方法沿用；裝置值 `null`。
