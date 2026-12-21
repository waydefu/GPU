# PTRACE-GPU-TAX-01 — 凍結（2026-12-21 12:21 +0800，執行前）

使用者 2026-12-21 授權「去量吧」：量 PRoot（ptrace）對 GPU 送工作的代價。這不是任何 Gate 的 qualification，也不重開已關閉的 Gate A／主線 #3；只是新的量測紀錄。

## 問題
外部專案 Sprout 宣稱同型號手機上 vkmark 在 PRoot 下 755 fps、免 ptrace 7883 fps（約 10×，作者自報，見 `evidence/session/proot/BATCH2-GPU-DISPLAY-LANDSCAPE-20261126.md` 路線 B）。本 attempt 問：**現役 `proot-fast8`（fast9+09c）對 Turnip 的「送工作給 GPU、等它做完」來回，每次多花多少時間？**

## 工具
- `vk_submit_tax.c`（本目錄，sha256 `e8651b78ef3cf7009d0cb341bad0422bc0e1122c08a40eff1e67aee0cf7abbab`）。無視窗、無 present，dlopen libvulkan，只連 libc／libdl。
- 編譯產物（不進 git，ELF 由治理規則擋）：`vk_tax_bionic` sha256 `6b00b241…bddda`（Termux clang 21），`vk_tax_glibc` sha256 `07bb99fe…c1a45`（Ubuntu gcc）。完整雜湊見 `sha256-tools.txt`。
- 測項（每項先暖身 200 次，再計時 N＝3000 次，`CLOCK_MONOTONIC` 牆鐘）：
  - `ctl_open_close`：`fopen("/dev/null")`＋`fclose`。路徑類 syscall，PRoot 一定要停下來處理，是「應該要紅」的對照組。
  - `submit_empty`：送空的 command buffer＋等 fence＋reset fence。
  - `submit_fill`：同上，command buffer 是 16 MiB 的 `vkCmdFillBuffer`（真的有 GPU 工作）。
  - `alloc_free`：`vkAllocateMemory(1 MiB)`＋`vkFreeMemory`。
  - `pipelined`：3 幀同時在飛，模擬遊戲每幀送一次；回報每次 submit 的平均時間。

## 條件
| 代號 | 程式 | 驅動 | 追蹤 | 啟動方式 |
|---|---|---|---|---|
| A | `vk_tax_bionic` | Termux `mesa-vulkan-icd-freedreno 26.0.6-3` | 無（TracerPid 必須 0） | `termux-bg-run`（TermuxService） |
| B | 同一支 `vk_tax_bionic` | 同 A | `proot-fast8`（TracerPid 必須 ≠0） | Claude Code 的 Bash（PRoot 內） |
| C | `vk_tax_glibc` | `/opt/mesa-kgsl` Mesa 26.0.6（經 `f8-gpu`） | `proot-fast8` | 同 B |

A 對 B 是同一支執行檔、同一份驅動，差別只有有沒有被追蹤，是**判決用的比較**。C 是 Ubuntu 程式實際走的路，只當資訊（驅動是另一份編譯，與 A 不是同一份）。

順序：A、B、C 交錯 5 輪（A1 B1 C1 A2 B2 C2 …），一次只跑一個，`DISPLAY=` 空白。不碰 `:1`、`:3`、任何 X server 或 APK。

## 有效性（先判，任一不成立 → 該輪 INVALID，不判；有效輪少於 3 → 整個 attempt `PTRACE_GPU_TAX_INVALID`）
1. 每次執行 rc＝0，輸出有 `DONE`，device 字串含 `Adreno (TM) 840` 且 driver 為 `turnip Mesa driver`。
2. TracerPid：A＝0；B、C≠0。
3. 每輪前後讀 `/sys/class/thermal/thermal_zone*/temp`（排除 type 含 `trip` 的），最高值 ≥ 80 °C → 該輪 INVALID。省電／效能模式沒有讀（`null`）。
4. **J0 工具有效**：每個有效輪，`ctl_open_close` 中位數 B／A ≥ 2.0。若 5 輪的 B／A 中位數 < 2.0 → `TOOL_CANNOT_SEE_TRACER`，整個 attempt INVALID（方法看不出追蹤的代價，GPU 項的「沒差」不可信）。

## 判決（用 5 輪各自中位數的中位數；以下「稅」＝B − A）
- **J1 主判（`pipelined` 每次 submit 的稅，換算成 120 fps 一幀 8333 µs 的比例）**：
  - 稅 ≤ 0，或 < 1%（< 83 µs）→ `PTRACE_GPU_TAX_NEGLIGIBLE`
  - 1%–10%（83–833 µs）→ `PTRACE_GPU_TAX_MODERATE`
  - ≥ 10% → `PTRACE_GPU_TAX_LARGE`
- **J2 外部宣稱**：`pipelined` 的 B／A ≥ 5 → `SPROUT_CLAIM_CONSISTENT_ON_SUBMIT_PATH`；否則 `SPROUT_CLAIM_NOT_REPRODUCED_ON_SUBMIT_PATH`（只對送工作這條路；vkmark 還有視窗、present 與 X，這裡沒測）。
- 資訊（不判）：`submit_empty`、`submit_fill`、`alloc_free` 的稅；C 對 A、C 對 B 的差；每個條件 5 輪中位數的最大／最小比（> 1.5 標 `NOISY`）。

## 煙霧測試（工具檢查，不進判決）
凍結前跑過一次 N＝300 確認工具能用：`smoke-bionic-proot`、`smoke-glibc-proot`（舊版探針，還沒有 `ctl_open_close`）、`smoke-bionic-native`（新版）。輸出保留在 `smoke.txt`，不進判決。

## 事先寫好的讀法
- `NEGLIGIBLE`：PRoot 對「送 GPU 工作」不是瓶頸；Linux 裡 3D 程式慢，要往別處找（上屏複製、Zink、程式自己）。換掉 PRoot 對 GPU 沒有理由。
- `MODERATE`／`LARGE`：高幀率 3D 程式會被 PRoot 壓住，路線 B（免 ptrace runtime）值得做原型評估；部署仍需使用者授權。

## 已知限制（必須和判決一起引用）
- 只量送工作與記憶體配置的來回，不量 vkmark 整體、不量上屏。
- 單一 process、單執行緒；真實程式可能有更多 syscall（例如 `poll`、`mmap`、shader 編譯的檔案 I/O）。
- B、C 的 tracer 是 Claude Code Bash 所在的那條（`proot-fast8`），不是 XFCE 桌面那條；兩者是同一個執行檔。
