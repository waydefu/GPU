# PTRACE-GPU-TAX-01 結果 — 2026-12-21：**`PTRACE_GPU_TAX_NEGLIGIBLE`**

判準：[`PTRACE-GPU-TAX-01-FREEZE.md`](PTRACE-GPU-TAX-01-FREEZE.md)（sha256 `b24325cf…9067e`，commit `04db0c3` 12:21:33，早於第一輪 12:21:46）。
判定器 [`judge.py`](judge.py) 是跑完後才寫的，目標是只把凍結檔的規則機械化，不新增或調整門檻；輸出在 [`judge.txt`](judge.txt)。原始輸出與每輪時間、溫度在 [`run-01/`](run-01/)，產生它們的腳本是 [`run-01/run-all.sh`](run-01/run-all.sh)（溫度讀法：`therm()`，排除 type 含 `trip` 的 zone）與 [`run-01/native-one.sh`](run-01/native-one.sh)。

**判定器更正（PR #281 合併前審查發現）**：第一版 `judge.py` 漏了凍結檔兩條規則：①有效性第 4 條要求「每個有效輪」`ctl_open_close` B／A ≥ 2.0，第一版只檢查 5 輪的中位數；②資訊欄的 `NOISY` 要算每個條件，第一版只算 A、B。第二版補上兩條；第一版的輸出保留為 [`judge-v1.txt`](judge-v1.txt)。這次資料的每一輪 B／A 最小是 8.31，所以判決不變，兩版的 J0／J1／J2 相同。

## 一句話
- 現役 `proot-fast8` 對「送工作給 GPU」**幾乎沒有代價**：3 幀同時在飛時，每次 submit 原生 84.76 µs、PRoot 85.34 µs，差 +0.58 µs，不到 120 fps 一幀的 0.01%。
- 同一支程式裡的對照組（開關 `/dev/null`）在 PRoot 下慢 18 倍（2.08 → 37.66 µs），所以方法看得見追蹤的代價，「沒差」是真的沒差。
- 外部宣稱的「免 ptrace 快 10 倍」在送工作這條路上**沒有重現**（B／A＝1.007）。

## 判決
| 項目 | 判決 |
|---|---|
| 有效性 | 15 輪全部有效：rc 0、有 `DONE`、Adreno (TM) 840＋turnip Mesa 26.0.6；A 的 TracerPid＝0，B、C＝21975（`proot-fast8`）；最高溫 79.1 °C（A5，門檻 80 °C） |
| J0 | `TOOL_VALID`：`ctl_open_close` B／A 每輪 53.2／20.5／12.2／8.3／15.8，中位數 15.80（門檻 ≥ 2.0） |
| **J1** | **`PTRACE_GPU_TAX_NEGLIGIBLE`**（`pipelined` 稅 +0.58 µs＝8333 µs 的 +0.007%） |
| J2 | `SPROUT_CLAIM_NOT_REPRODUCED_ON_SUBMIT_PATH`（B／A＝1.007） |

## 數字（5 輪中位數的中位數，µs）
| 測項 | A 原生 | B PRoot（同一支） | C Ubuntu＋`/opt/mesa-kgsl` | B − A | B／A |
|---|---|---|---|---|---|
| `ctl_open_close`（對照） | 2.08 | 37.66 | 38.07 | +35.57 | 18.08 |
| `submit_empty` | 229.53 | 190.78 | 212.13 | −38.75 | 0.83 |
| `submit_fill`（16 MiB） | 1767.45 | 1343.18 | 1501.77 | −424.27 | 0.76 |
| `alloc_free`（1 MiB） | 43.91 | 75.00 | 60.52 | +31.09 | 1.71 |
| **`pipelined`** | **84.76** | **85.34** | 87.45 | **+0.58** | **1.01** |

- 除了 `pipelined` 的 A（1.40）與 C（1.44），各測項各條件的 5 輪最大／最小比都 > 1.5（標 `NOISY`，見 `judge.txt`）。`submit_empty`／`submit_fill` 在 A 也有 1.7–2.3 倍的跳動，B 比 A 快是雜訊，不是 PRoot 比較快；原因沒查，可能是 GPU 頻率調整。
- `alloc_free` 有真的稅（+31 µs／次，約 1.7 倍），推測是配置時的 `mmap`／`munmap` 被追蹤（沒驗證）。遊戲通常在載入時配置，不在每幀配置，所以影響有限。

## 為什麼沒有稅（原始碼）
現役 fast9 帶 [`07-proot-fast9-ioctl-bpf.patch`](../../../../core-src/f8-proot-fast/patches/07-proot-fast9-ioctl-bpf.patch)（移植自 Pons）：seccomp 過濾器只讓少數幾個 ioctl 命令停下來給 PRoot 處理，其他 ioctl（包括 Turnip 送工作、等 fence 用的 KGSL ioctl）直接進核心，不停。對照上游 `termux/proot`：`9d3649a`（「syscall: ask for the exit stage only when it has work to do」）之前每個 ioctl 停兩次（進、出），之後的 `origin/master`（`0e42875`）一般 ioctl 只在進入時停一次（`src/syscall/seccomp.c:375` `{ PR_ioctl, 0 }`）；兩者都會停，fast9 不停。
**推論（沒驗證）**：Sprout 的 10 倍很可能是拿每個 ioctl 都要停的 PRoot 比的；對 fast9 不成立。

## 這代表什麼（照凍結檔事先寫好的讀法）
- PRoot 不是 Linux 裡 3D 程式送 GPU 工作的瓶頸。為了 GPU 換掉 PRoot（路線 B：Sprout／tawcroot）**沒有理由**。
- Linux 裡 3D 程式如果慢，要往別處找：上屏的複製（X3／Termux:X11）、Zink 的轉譯、程式本身，或沒量到的其他 syscall（見限制）。

## 限制（必須和判決一起引用）
- 只量送工作與記憶體配置的來回；沒量 vkmark 整體、沒量上屏、沒量 shader 編譯（會讀寫檔案，那部分有追蹤代價）。
- 單一 process、單執行緒；真實程式每幀可能還有 `poll`、socket（X11）等 syscall，這裡沒有。
- B、C 的 tracer 是 Claude Code Bash 那條 `proot-fast8`（pid 21975），不是 XFCE 桌面那條；兩者是同一個執行檔。
- 省電／效能模式沒有讀（`null`）。
