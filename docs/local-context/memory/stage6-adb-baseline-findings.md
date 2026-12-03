---
name: stage6-adb-baseline-findings
description: 11-27 Stage 6.1 第一次 ADB 基線（6.2 門檻已凍結 PR #46）：adb shell 也讀不到 PSI／zram mm_stat；ZRAM 要用 dumpsys meminfo；測時 low_power=1 把 cpu6/7 鎖在 768 MHz；adb pair 不帶 -P 會偷開 5037
metadata:
  node_type: memory
  type: project
  originSessionId: 16e8504c-f343-4121-99a9-3f4f310ad43d
  modified: 2026-11-27T01:43:24.825Z
---

2026-11-27 09:42 第一次 Stage 6.1 唯讀快照（本機證據 `evidence/session/proot/stage6-audit-20261127/audit-baseline-current.txt`，未推 GitHub）。

- **adb shell 也讀不到 `/proc/pressure/*` 與 `/sys/block/zram0/mm_stat`**（Permission denied，SELinux）。Stage 6 計畫書假設 ADB 能讀是錯的；PSI 這條要另想法，不能寫成 0。ZRAM 可改用 `dumpsys meminfo` 的 `ZRAM: X physical used for Y in swap`（當時 3,069,724K 實體用 9,099,624K 的 swap 內容，約 2.96 倍）。`dumpsys`、`dumpsys battery`／`thermalservice` 都能讀。**`/proc/vmstat` 只有經 `adb shell` 才是真的**：PRoot 內是靜態假檔案（全 0、日期 9 月），原生 Termux 身分是 Permission denied，所以稽核腳本的 vmstat 區段是空的；`adb shell` 讀到 pswpin／pswpout／pgmajfault／allocstall_normal／compact_stall 的開機累計值，量測用區塊前後差。
- **測當下 `settings get global low_power` = 1（省電模式開著）**：cpu6／7 上限 768 MHz、cpu0–5 上限 2.61 GHz，不是 11-26 稽核的 2.88／2.75 GHz。三電源模式實測的「balanced」基線必須先關掉省電模式再量，且每次記下 low_power／POWER_PERFORMANCE_MODE_OPEN／speed_mode。
- 計畫書寫「model 須為 F8」不對：`ro.product.model=25102PCBEG`，`ro.product.device=myron` 才是身分判準。
- `adb pair` 是 client 指令，**不帶 `-P 5038` 會在 5037 偷偷啟動 server**（11-27 發生過一次，pid 在該 session tracer 下）。配對與連線一律 `adb -H 127.0.0.1 -P 5038 …`，pair 的碼用 stdin 給，不進檔案或 argv。
- 連線埠探測在原生端跑 `f8-adb-port`（經 termux-bg-run 的包裝腳本）；稽核腳本 `android-host-audit-readonly.sh` 要用 termux-bg-run 在原生端跑，輸出重導到 rootfs 路徑。

11-27 使用者關掉省電後重跑（`audit-baseline-normal.txt`）：`low_power=0`，上限回到 cpu0–5 2.7456 GHz、cpu6/7 2.88 GHz（與 11-26 相同）；ZRAM 3,236,584K 實體裝 9,547,380K（約 2.95 倍）。檔名 `audit-baseline-current.txt` 其實是省電『開』的那份，見該目錄 README。
11-27 效能模式快照（`audit-baseline-performance.txt`）：`POWER_PERFORMANCE_MODE_OPEN=1`（`low_power` 仍 0、`speed_mode` 0），cpu0–5 上限 3.6288 GHz、cpu6/7 上限 4.608 GHz＝硬體極限；電池溫度與 thermal status 與均衡時相同（33.0°C、0）。三份快照都是閒置單次，不是 A/B。
Stage 6.2 判定門檻已凍結並批准（2026-11-27 09:52 使用者批准，PR #46 於 09:53:31 合併，早於任何負載資料）：`evidence/session/proot/STAGE6-2-POWER-MODE-FREEZE-20261127.md`，基線快照在同目錄 `stage6-audit-20261127/`，都已在 GitHub main。量測與判定工具還沒寫，接手清單在 HANDOFF.md「待辦：Stage 6.2 接手清單」。

**Why:** 下一輪 6.2 對照會被省電模式與「ADB 讀得到 PSI」兩個錯誤前提污染。
**How to apply:** 開 6.2 前先修計畫書兩處前提並凍結門檻；見 [[termux-am-env-trap]]。
