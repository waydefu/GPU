# DP-EXITKILL 結果（V6／ADR D4，2026-12-01，手機本機）

- 依據：`13-DEVICE-RUNBOOK.md` 第 6 步（PR #75 `449317b`）；任務包 `device-packs/dp-exitkill-*`、`15-f8x-exitkill.patch`（`main` `3ce4fa4`）；補丁 01–09c 與 `fast9_regress.c` 取自 `core-src/f8-proot-fast/`。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。`proot-src/` 依使用者指示從本機 `src/termux-proot-upstream` 以 `git clone --no-local` 取得，checkout `7266fb3e…`（tag v5.1.107.92），沒有從網路下載。
- 所有建置與 tracer 都在 job 目錄內；現役 `out8/` 沒有碰。

## Attempt 一覽

| attempt | FREEZE | 結果 |
|---|---|---|
| A1 | `4c6d9895…dfe5` | **INVALID（基礎設施）**：runner 用 Termux clang 編出的 `fast9_regress` 是 Bionic 動態執行檔（interpreter `/system/bin/linker64`），而回歸用的 PRoot 只綁了 `/proc`、`/dev`，guest 執行不了，兩版回歸都是 rc=127。雲端的 clang 是 glibc 版，所以沒踩到。試驗本身（只作參考）：基準每次 3 個存活，EXITKILL 每次 0。 |
| A2 | `5546a3e6…7713` | **INVALID（基礎設施，溫度中止）**：建置基準版時，最高 CPU 感測值在 6 s 內從 35.9 升到 90.3 °C，guard 以 85 °C 門檻中止；0 個回歸、0 次試驗。 |
| A3 | `027f5444…a38b` | **`D4 PASS`**（唯一一次有界重試） |

A2 與 A3 的修正寫在 FREEZE §E（看到資料前寫入），凍結的 runner 與 guard 都沒改：
- `launch.sh` 把 `<job>/shim` 放在 PATH 最前面。`shim/clang` 只在參數含 `fast9_regress.c` 時，改為複製 guest 內以 `gcc -O2 -Wall` 預編的 glibc 版（sha256 `ab83b837…9cb4`，interpreter `/lib/ld-linux-aarch64.so.1`），並先核對雜湊。這跟現役資格認定用的 glibc 建置方式一致。
- 其餘呼叫，包括 PRoot 本身的 `make CC=clang`，都照常走 Termux clang（見 `A3/build-regress.log` 的 shim 訊息）。

## A3 判讀（`exitkill-summary.txt`）

| 項目 | 基準版（01–09c） | EXITKILL 版（＋補丁 15） | 規則 |
|---|---|---|---|
| `fast9_regress` | `FAST9_REGRESS_OK` | `FAST9_REGRESS_OK` | 兩版都要過 |
| SIGKILL tracer 後存活的 tracee（5 次） | 3、3、3、3、3 | **0、0、0、0、0** | 基準每次 ≥1（紅色對照）；EXITKILL 每次 0 |
| 孤兒檢查（`TracerPid=0` 且 `Seccomp=2`） | ok | ok | 0 |

所有 kill 都屬於 construction：目標是本 job 剛啟動的 tracer，以及用唯一標記辨識出的存活者，pid 與指令列都寫在 `A3/dp-exitkill.log`。

**PASS 只代表實驗副本可行**。把它套用到現役 `out8/` 是另一件事，需要使用者另行授權（ADR D4）。

## 備註

- 由原始碼重建的 `proot-fast8` 不是逐位元可重現：基準版在 A1 是 `50708c25…`，在 A3 是 `245c8381…`，兩者也都不是現役的 `4a6bc677…`。FREEZE §D 已預期這一點，比較只在同一次建置的兩版之間做。loader 每次都是 `eab6b213…`，跟凍結基準一致。

## Stable 與現役

`A1/`、`A3/` 的 `snap-end.txt` 與執行前一致。A2 中止後沒有殘留程序。
