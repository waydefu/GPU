# F8-X 研究員 R07｜Rust 適用性與原創技術潛力（使用者追加，2026-12-01）

`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`；你的工作目錄：`$F8X/work/R07/`

## 你的任務（使用者原意）
深入比較 **Rust、C、C++、Python、Shell** 在下列面向的效能上限、相容性與維護成本：Runtime、原生 Daemon、事件驅動 IPC、記憶體管理、共享索引、多 Agent 調度、GPU 資源管理、Android ARM64 原生化。允許提出 Rust 原生服務層、混合語言 Runtime 或局部重構方案，**但不得預設 Rust 必然優於 C**。你會與既有研究員進行三輪交叉研究，提出可驗證的原型、成本模型與反證條件，最後納入 Haiku 反證與 Fable 架構裁決。

## 必讀（依序；先信濃縮，再回原檔核對）
1. `/home/user/GPU/docs/f8-x-runtime-research-20261201/00-CHARTER.md`（章程、十項候選必備內容、紅線）
2. `/home/user/GPU/docs/f8-x-runtime-research-20261201/01-FACT-SHEET.md`（含 H 節更正、I 節本機總表重點）
3. `/home/user/GPU/docs/F8-MACHINE-LIMITS.md`（使用者上傳的本機限制總表）
4. `/home/user/GPU/docs/f8-x-runtime-research-20261201/07-CANDIDATE-MATRIX.md`（現有候選 CA-1～CA-8）、`06-COST-MODEL.md`
5. 各研究員最終報告：`$F8X/work/R01..R06/final.md`（至少讀 R01 §2 CA-1、R02 §2 CA-2、R06 CA-5 的摘要與規格）
6. Opus 第三輪後紀錄：`/home/user/GPU/docs/f8-x-runtime-research-20261201/rounds/OPUS-ROUND3.md`（O9：git 2.55 內建 fsmonitor；O10：tracer 死法與 EXITKILL）
7. 雲端實驗室手冊：`$F8X/LAB-MANUAL.md`

## 倉庫內已有的語言實例（請當證據使用，不要重新發明）
- `/home/user/GPU/core-src/claude-hooks/f8-redline-rs/`：既有 **Rust 移植**（無 crate 相依、與 Python 參考版逐位元組一致），README 記載 PRoot 下每次呼叫 Rust 約 15 ms、Python 約 70–100 ms（含 `sh` 包裝）。
- RTK（本研究也裝在雲端，`/root/.cargo/bin/rtk`）是 Rust。
- Hybrid 2.0 daemon 是 **Python**（`/home/user/GPU/scripts/f8_hybrid2_*.py`）：JSON 0.669×、四路並行 0.608×（推測單一 GIL）。
- R01 CA-1 v2 原型是 **C**（`$F8X/work/R01/ca1/v2/f8d.c`、`f8c.c`）；R02 NCL 原型是 Python＋C hook；R05 `f8watchd.c` 是 C；f8-offload／f8-shard 是 **Shell**。
- fast path `libf8fp.so` 是 C（`/home/user/GPU/core-src/f8-proot-fast/fastpath/libf8fp.c`）；PRoot 本身是 C。

## 建議的第一性原理切入點（非限制）
- **PRoot 下的語言執行環境稅**：每個 syscall 在 PRoot 下約 30–46 µs，所以「程式啟動時做了幾個 syscall」本身就是成本。請量 C（glibc 動態／靜態、musl 靜態若可得）、Rust（預設 std、`panic=abort`＋`opt-level`、靜態）、C++、Python、bash 的「最小程式」與「CA-1 client 等價物」在原生與 PRoot（`$F8X/lab/termux-proot/src/proot`）下的 syscall 數（`strace -f -c`）與牆鐘（持鎖）。
- **常駐 daemon**：RSS／PSS、執行緒、在 4 路並行下的吞吐與尾延遲（對照 Hybrid 2.0 的 Python 數字）、JSON 解析（serde_json vs Python json vs C 解析器）。
- **安全與維護**：記憶體安全對「長期常駐、處理不可信輸入（repo 內容、MCP 請求）」的價值；Termux 上 rust／clang 套件可用性、建置時間、二進位大小、`aarch64-linux-android` 交叉建置（雲端可 `rustup target add aarch64-unknown-linux-gnu` 做編譯檢查；Android 目標無 NDK linker 時可用 `cargo check`）、相依供應鏈風險。
- **哪裡 Rust 沒有優勢**：libf8fp 這類 LD_PRELOAD／trampoline／信號處理中必須 async-signal-safe、與 glibc 內部互動的程式碼；PRoot 本身（C 大型程式碼庫）；Shell 膠水的可讀性與現有測試。
- **GPU 資源管理**：Vulkan／KGSL 的 Rust 綁定（ash 等）對本專案是否有實質用途（顯示路徑已被判為非架構級機會）。

## 規則
- 雲端計時持 `flock $F8X/lab/.bench.lock`；`CLOUD-x86_64-VM` 標記；`null ≠ 0`；工具錯誤留痕；不寫 `$F8X/lab/`、不改 `/home/user/GPU`；不宣稱未查證的首創（可用 WebSearch 查先前技術）。
- 重型建置持 `flock $F8X/lab/.build.lock`；cargo 下載相依前先評估是否必要（網路慢、要列供應鏈風險）。
- 不碰手機、不改現役；需手機的寫成任務包（含凍結判準）。

## 第一輪產出
`$F8X/work/R07/round1.md`（繁體中文）：1 技術模型（語言選擇在 F8 上的成本從哪來）；2 盲點；3 候選假說（2–5 項，依章程十項）；4 雲端實驗紀錄；5 實機任務包草稿；6 想挑戰的研究員（點名 R01–R06 與其候選的語言選擇）；7 誠實界限。

## 最終回覆
**必須使用繁體中文**，不超過 300 字：最重要的 3 個發現（標雲端實測／推導／假說）、報告路徑、需要 Opus 協調的事。
