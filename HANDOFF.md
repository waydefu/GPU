# GPU加速 / 非 Root Android PRoot 工作站總覽 — 2026-12-05

> **入口權威（≤150 行）**。本專案原為 POCO F8 Ultra Termux:X11 GPU 加速研究，現已收斂為 **非 Root Android / PRoot Linux 工作站效能與穩定性工程**。本檔與 GitHub `waydefu/GPU` `main` 的 `HANDOFF.md` 內容一致（2026-11-27 起以 PR 同步，改一邊就要同步另一邊）。歷史交接見文末「重要文件索引」。

## 各戰線現況總表

| 戰線 | 狀態 | 權威成果與位置 |
|---|---|---|
| **PRoot 效能＋自動分流** | **LIVE (`fast9+09c`)** | 正式來源為 [waydefu/GPU PR #42](https://github.com/waydefu/GPU/pull/42) 合併提交 `d5ddc73`。現役 SHA256 `4a6bc677…`，Stable `:1` 已換新版 tracer，30 分鐘壓測 514/514 批、Vulkan 7/7。見 [實機驗收](evidence/session/proot/FAST9-09C-LIVE-QUALIFICATION-20261127.md)。 |
| **熱路徑去 ptrace（快速通道）** | **P1 12-08 12:45 起重新運作**（D1 下由 `f8d7` 起 `proot-fp`：新 `f8d7`／`f8c6`／`f8-offload`／`f8-git`，fp 目錄 `outfp-p2-20261208-7c16b025`；12-02 18:50 至 12-08 曾自動關閉）。**P2（Bash 預載）12-08 NO-GO**：正確性與相容性全過，W1 每條指令中位數 B/A 1.072（門檻 ≤ 0.90），短指令固定成本吃掉收益；`bash-enabled` 不建立。見 [`FASTPATH-P2`](evidence/session/proot/FASTPATH-P2-20261208.md)、[`P1-REDEPLOY`](evidence/session/proot/FASTPATH-P1-REDEPLOY-20261208.md)（備份、回退） | 12-01：第 0 步量得路徑類 PRoot 比原生慢 10–19 倍；第 1、2 刀 `proot-fp`（補丁 10–14）＋LD_PRELOAD `libf8fp.so`：`git status` 9.3×、`git grep` 8.2×、走訪 7.6×、python 1.45×、node 1.09×；第 3 刀 ENOENT 自答（同輪交錯）：`git grep` 4.1→7.6×、`git status` 6.2→8.8×、node 1.10→1.33×。與 PRoot 逐欄 0 差異、紅色對照全紅、opus 審查已修。**P1**：Claude Desktop／Claude Code 自己跑的唯讀 git 經 `~/.local/bin/git`（`shard/f8-git` `10628139…`）改由 `proot-fp` 執行並只對該 git 預載（安裝 `~/build/proot-fast/outfp-20261201-9e8e24e3/`，開關 `/root/.config/f8fp/enabled`；關閉 `touch /root/.config/f8fp/disabled`；還原 `~/.local/bin/git.pre-fp-20261201`）；不是 proot-fp 或抽樣不一致會自動寫 `disabled`；端到端 clinic 346→247 ms、waydefu-GPU 750→310 ms，240 s 多執行緒壓力 0 不一致。其他程式仍走 `out8/`；這些檔案未經授權不改不刪。見 [`STEP0`](evidence/session/proot/PTRACE-HOTPATH-STEP0-20261201.md)、[`STEP1`](evidence/session/proot/PTRACE-HOTPATH-STEP1-20261201.md)、[`STEP1C`](evidence/session/proot/PTRACE-HOTPATH-STEP1C-20261201.md)、[`P1-LIVE`](evidence/session/proot/FASTPATH-P1-LIVE-20261201.md)，原始碼 `core-src/f8-proot-fast/fastpath/`。下一步（使用者決定）：P2 Claude Bash、常駐暖 tracer、pnpm 連結與 `.l2s`（Node）。 |
| **Claude Bash 分流 D1（f8-offload→f8c5→f8d7）** | **LIVE（2026-12-02 18:50）** | 設計 [PR #87](https://github.com/waydefu/GPU/pull/87)、P0 [PR #88](https://github.com/waydefu/GPU/pull/88)、P1 上線 [PR #89](https://github.com/waydefu/GPU/pull/89)；f8d7 建置與 A5 GO 見 [PR #84](https://github.com/waydefu/GPU/pull/84)／[#85](https://github.com/waydefu/GPU/pull/85)。Bash 指令 p50 v1 `382.9` → D1 `112.2 ms`（比值 `0.293`），見 [RESULT](evidence/session/f8-x/d1-p1-20261202/RESULT.md)。24 小時觀察期四個停止條件都沒觸發，維持上線；12-05 上午整個 Termux 重啟一次，D1 自動補啟，見 [觀察結果](evidence/session/f8-x/d1-p1-obs-20261205/OBSERVATION.md)。 |
| **Gate A 2D GPU 加速 (EXA/AHB)** | **RESEARCH COMPLETE / PAUSED** | R6–R10 技術驗證完成；`XFCE-NOTEL-01` 證實關掉 `GATEA_TELEMETRY` 後日常 2D GPU 與 CPU 打平（89% pixmap ≤64×64 留 CPU），留作技術資產、不再擴充。 |
| **主線 #3 (GL/VK 上屏)** | **FEASIBILITY COMPLETE / PAUSED** | `GL-PRESENT-03` + `X3-DIRECT-FEAS` 完成：Android EGL/GLES 不收 dma-buf 無法零複製；系統 Vulkan GPU copy 每幀僅省 0.03–0.11 核卻倒貼 ~1.2 ms GPU，不開原型。「EGL 不上屏」列為條件式待辦。 |
| **上游查驗與回饋** | **PR #430 CLOSED / WITHDRAWN** | ① `termux/termux-x11` `loriePresentFlip` 尺寸 bug（`InitOutput.c:947`）上游已修，無需提 PR；② `termux/proot` `stat`/`fstat`/`statx` enter-time（`STAT_SYSCALL` 分層重構）曾送出 [PR #430](https://github.com/termux/proot/pull/430) 後依指示撤回（`CLOSED / WITHDRAWN`），`waydefu/proot` `stat-at-enter`（`edc3319`，對 `0e42875` 實測微基準 **-36.4%～-45.4%**、總牆鐘 **-27.2%**、回歸 0 差異）與匯出 patch 保留於本地待後續再送，紀錄見 [`PROOT-STAT-AT-ENTER-UPSTREAM-PR-DRAFT-20261126.md`](evidence/session/proot/PROOT-STAT-AT-ENTER-UPSTREAM-PR-DRAFT-20261126.md)。 |
| **F6 複製與空間整理** | **CLOSED** | POCO F6 Pro 複製驗收通過並已結案；F8 `evidence/` raw log 經 zstd 無損壓縮釋放 ~9.8G（現 6.9G，`/data` 可用 67G）；14 個凍結 worktree 已清理（`src/` 1.6G → 612M）。 |

## 現役 `fast9+09c` 關鍵事實

- **正式部署**：沿用 `out8/bin/proot-fast8` 路徑，版本 `5.1.107.92-fast9`，補丁 `01..09 + 09b + 09c`，SHA256 `4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660`。正式 dry-run、`DEPLOY_PASS`、部署雜湊 3/3 通過。
- **隔離驗證與桌面**：socket FD、部署失敗復原、fast8 回退指標和 Claude 啟動判定均驗證。Stable `:1` 保持原 X11 伺服器與 socket，XFCE tracer 已載入新版。壓測 1,805.76 秒、514/514 批，daemon 單一實例、7 FD。
- **回退**：上一版 fast9+09b 備份 `/data/data/com.termux/files/home/build/proot-fast/backups/out8-previous-20261127-004529.KNBzD8mu`，雜湊 5/5。已驗證 fast8 備份與指標仍可用，相關方法詳見 [前版部署紀錄](evidence/session/proot/STAGE5-FAST9-LIVE-DEPLOYMENT-AND-SOAK30M-20261126.md)。
- **同機效能對照**：各版 10 批，09b → 09c 批次中位數 2,490.57 → 2,495.91 ms（+0.21%），tracer CPU 中位數 860 ms、rAF p95 中位數 16.7 ms 均持平。
- **效能基準凍結（2026-11-27）**：fast9+09c 為新的穩定效能基準，凍結副本 `/data/data/com.termux/files/home/build/proot-fast/baselines/fast9-09c-20261127/`（`out8/` 5 檔，`sha256sums.txt` 與現役 5/5 一致；權限無法設唯讀，只靠雜湊比對）。數值與比較規則見 [基準凍結](evidence/session/proot/FAST9-09C-BASELINE-FREEZE-20261127.md)。
- **`termux-bg-run` 無回報（根因已證實並驗收）**：11-27 00:48 `restart-desktop.py` 以手寫 5 個變數重啟 Stable 桌面，遺失 `ANDROID_ART_ROOT`／`BOOTCLASSPATH` 等 7 個變數，桌面內 Termux `am` 靜默 exit 0、intent 不送出；TermuxService 本身正常，與 09b／09c 無關。修正已合併 [waydefu/GPU PR #43](https://github.com/waydefu/GPU/pull/43)（`9530c13`）：`termux-bg-run` 缺變數即 exit 4。後續已完成 [事後驗收](evidence/session/proot/STABLE-RESTART-E2E-20261127.md)（調查見 [調查報告](evidence/session/proot/TERMUX-BG-RUN-REPORT-INVESTIGATION-20261127.md)），並於 11-27 10:06 由原生 Termux 實跑 `restart-stable-desktop.py --apply` 通過：`xserver=28218`／`x1_inode=812663` 不變、`new_xfce=20772`／`20766`、`survivors_gone=none`、`android_env_missing=none`，新桌面不借變數 `termux-bg-run` `rc=0`，見 [實戰驗收](evidence/session/proot/STABLE-RESTART-APPLY-20261127.md)。
- **操作降級**：單次略過分流可設 `F8_NO_SHARD=1`，停用 enter-time stat 可設 `PROOT_STAT_AT_ENTER=0`。切換原版的操作紀錄見前版部署報告。
- **Stage 6（Android 宿主最佳化）CLOSED / COMPLETE**：6.1–6.4 全案結案（無 Root、零 Android 系統寫入）：
  - **6.1 基線**（[快照](evidence/session/proot/stage6-audit-20261127/README.md)）：`PSI` 與 `zram0/mm_stat` 不可讀（`null`）；`vmstat` 唯經 `adb shell` 為真。
  - **6.2 電源模式（候選 3 → `PAUSE`）**：第一輪 `B1 P1 P2 B2` ＋ `S1`（5 塊皆 `BLOCK_VALID`、`370/370` 批、`S1` `+8.78%` 過 V8）。均衡極穩（`0.026%` 離散）；效能前 30s 快 `+6.39%`／`+6.45%`，但 90–180s 兩次皆破 `85.0 °C`（`87.2`／`85.7 °C`）且 `P2` 遭 `cpu6` 砍半至 `2.23 GHz` 歸零（`-0.00%`），日常維持 `balanced`。見 [6.2 報告](evidence/session/proot/STAGE6-2-POWER-MODE-RESULT-20261127.md)（凍結門檻 [FREEZE](evidence/session/proot/STAGE6-2-POWER-MODE-FREEZE-20261127.md) 未改動）。
  - **6.3–6.4（候選 1 `GO` 操作紀律、候選 2 `PAUSE`、候選 4 `PAUSE`）**：Antigravity 佔 UID PSS `76.9%`（`547.6`/`711.9 MB`）；`--max-old-space-size=512` 無淨收益且 `650 MB` OOM 閃退（退回）；`4→2` 降併發以 `+43.4%` 耗時換 `-39.5%` 峰值 PSS（作操作紀律、不硬編碼）；全程 `com.termux` 零誤殺不改 Phantom 設定；§5.2 驗收 4 項通過、6.1 因非 Root 權限無法讀 `PSI`/`zram0/mm_stat` 標記為 `UNAVAILABLE_DUE_TO_PERMISSION`（不視為完整量測通過）。見 [6.3/6.4 結案報告](evidence/session/proot/STAGE6-3-4-CLOSURE-20261127.md)（`5.55×` 誤植已獨立勘誤為 `1.89×`，見 [勘誤](evidence/session/proot/ERRATUM-STAGE6-HYBRID-SPEEDUP-20261127.md)）。
- **Stage 7.1–7.4（Native Hybrid 2.0 原型、基準與隔離試點）`7.2/7.3 MERGED` / `7.4 ISOLATED_PASS`**：已合併 [PR #50](https://github.com/waydefu/GPU/pull/50)（`91d2b52`）、[PR #51](https://github.com/waydefu/GPU/pull/51)（`d1d5dcc`）與 [PR #52](https://github.com/waydefu/GPU/pull/52)（`40edf91`，`n=10` ABBA 驗證 `tree_scan` `5.74×`／`git_ro` `1.16×–3.81×`／`text_search` `2.52×`／混合輪 `2.74×`，`python_json_summary` `0.67×` 與 4 路單 GIL `0.61×`）。Stage 7.4 已落地**選擇性分流、JSON-RPC 2.0 嚴格驗證、有界 `--max-local-inflight` 與 Daemon 非阻塞 `POLLOUT` 背壓**（`f8_hybrid2_relay.py`／`daemon.py`／`ctl.py`；初版雙軌 **13/13 PASS** 為歷史測試），並以隔離試點完成 Hermes／Claude Code／Codex `app-server` **`PARTIAL_PASS`**（MCP 工具／生命週期通過、無金鑰 LLM 對話分別 `UNKNOWN`/`BLOCKED_NO_AUTH`；Desktop/AGY `UNVERIFIED_LIVE_GUI`），對照 `rg`/`git`/`Serena`/`RTK` 劃定邊界、未動現役設定。[PR #53](https://github.com/waydefu/GPU/pull/53) 的安全複審修補涵蓋 inflight 清理、直通排空與背壓、Git metadata／子程序輸出上限及取消通知驗證。最新回歸覆蓋 pack 目錄與子項、loose object 的 fan-out 目錄與物件檔的越界符號連結，PRoot／Termux Native 各 **25/25 PASS**。見 [7.3 基準](evidence/session/proot/STAGE7-3-ABBA-BENCHMARK-20261127.md) 與 [7.4 試點驗收](evidence/session/proot/STAGE7-4-ISOLATED-PILOT-20261127.md)。
- **Stage 7.5（分級並發資源治理）`ISOLATED_GO 2/4/6`、`HOLD 8`，當日部署 4 路試點、後由 7.6 取代**：[PR #55](https://github.com/waydefu/GPU/pull/55)（2026-11-28 合併 `68d60fd`）以單一治理模組 `f8_hybrid2_budget.py` 提供 2／4／6／8 路設定檔：relay 租約與跨 PRoot／原生共用的全組執行槽分開計數（2／2／1／1，四路 2 槽），daemon 依 session 佇列輪轉派工；受控模式另限請求框 512 KiB、解析成本 2 MiB、回應 2 MiB＋64 KiB。修補 relay stdin 無背壓靜默斷線、合法 JSON 的 `ValueError`／`RecursionError` 使 relay 當掉、worker 執行緒啟動失敗拖垮 session 等缺陷。同一候選（受治理腳本 `125eef8`）實機：四路含 600 秒熱穩態 10,000 次，所有 cell 實測峰值 ≤ 201.3 MiB PSS／26 threads／105 FD（門檻 256／64／192）；理論上限 2／4／6／8 路為 166.4／229.3／255.3／318.2 MiB，八路超標且原 RSS 10% 門檻因換出回收判 FAIL。配額皆屬合作式，非核心硬限制。**2026-11-28 已依使用者指示部署 4 路日用試點**（僅 Claude Code 使用者範圍；`git_ro` 因 PRoot link2symlink 物件被原生信任檢查拒絕而暫不分流），見 [試點部署紀錄](evidence/session/proot/STAGE7-5-PILOT-DEPLOY-20261128.md)。見 [7.5 分級驗收](evidence/session/proot/STAGE7-5-TIERED-GOVERNANCE-20261128.md)。
- **Stage 7.6（l2s 相容原生 git_ro、PRoot 路由越界修補、治理 auto-start、日誌輪替）`ISOLATED_GO 2/4/6` / 4 路試點已升級**：[PR #55](https://github.com/waydefu/GPU/pull/55) 候選 `c583002`（受治理腳本）。F13 只放行 PRoot link2symlink 的精確兩跳物件形狀；另修補 7.2 起即存在的 PRoot 路由越界（F14／F15：`.l2s.` 連結使 `realpath` 失效，四個工具都可讀到映射外，7.5 對照組實測洩漏）。安全閘門 S1–S6 全數通過（9 個 PRoot 真 repo 逐位元組一致、應紅案例全拒、競態 0 外洩、64 MiB 炸彈物件受輸出上限擋下），治理 auto-start 可在 daemon 消失後重新拉起。矩陣 2／6 路 GO；4 路第一次 HOLD（soak 熱閘 50.9→40.7→39.7 °C），經使用者授權依修訂 A4 先達熱穩態後重跑為 **GO**（soak 32.4/32.0/32.0 °C），第一次紀錄保留。依凍結規則 **F13 判 GO（隔離驗收）**。**2026-11-28 已依使用者指示替換日用試點為 7.6 候選**（`git_ro` 改走原生、加 `--auto-start`，PRoot 路由越界已修補），見 [試點升級紀錄](evidence/session/proot/STAGE7-6-PILOT-UPGRADE-20261128.md)。同日接入桌面版 Claude（Code 分頁＋一般對話）、Codex、Antigravity、Hermes，四家共用 `f8_hybrid2_launch.py`，見 [客戶端接入紀錄](evidence/session/proot/STAGE7-6-CLIENT-INTEGRATION-20261128.md)（Claude 一般對話與 AGY 待下次重開生效）。PR #55 依使用者指示合併。見 [7.6 報告](evidence/session/proot/STAGE7-6-L2S-AUTOSTART-20261128.md)。

### Hybrid 2.0 全域規則與盲測

- Claude Code `~/.claude/CLAUDE.md`、Codex `~/.codex/AGENTS.md`、Antigravity `~/.gemini/GEMINI.md`、Hermes `~/.hermes/SOUL.md` 均有唯讀優先規則。Antigravity 的安裝版語言伺服器指向 `~/.gemini/GEMINI.md`；`config/` 下原檔保留。共用維運入口：`~/.serena/memories/global/hybrid2-tools.md`。
- **Hermes CLI：單次盲測通過**。用 `hermes chat --cli --oneshot` 在專案外開新會話，不指定工具；答對 6 個普通檔案，Termux 原生稽核新增 `repo_tree_scan: ok`。本機版本拒絕任意自訂 `--source`，不應把 `invalid_params` 一概判為模型連線失敗。
- **ChatGPT 桌面版 Codex 模式：2026-11-28 單次盲測通過**。GPU 加速專案開新本機對話，不指定工具，統計公開原始碼 `src/termux-proot-upstream/src/ptrace` 的普通檔案；答對 6 個，與 `find` 基準一致，同次 Termux 原生稽核新增 `repo_tree_scan: ok`。未變更權限或沙箱；一般 ChatGPT 對話不在驗收範圍。
- **Codex 獨立 CLI：只驗證自主選用**。兩次先選 `repo_tree_scan`，呼叫均失敗，原生端只記錄連線開關。桌面通過不代表獨立 CLI 已修復。**2026-11-29 21:04 重測 PASS**：`codex exec`（0.171.0-alpha.13.2，與桌面版共用 `~/.codex`）不提示工具名稱，自行呼叫 `repo_tree_scan`，答對 6 個檔案，原生稽核 21:04:43 `ok`；11-28 的失敗未重現（NON-REPRODUCED / ROOT CAUSE NOT PROVEN）。另觀察到一個短暫的 `codex -c mcp_servers.hybrid2.enabled=false app-server` 程序，來源未查明（Hermes 原始碼與設定、Codex 設定都沒有這個參數），之後未再出現。
- **Claude Code 桌面版：2026-11-29 第一次 FAIL、規則補強後重測通過**。第一次（新會話，問 `src` 底下含 `seccomp` 的檔案數）答對 33，但模型判斷「grep 最簡單」改用 Bash，原生稽核無同次呼叫。原因：Claude Code 的 MCP 工具是延遲載入，要多一步 `ToolSearch`。`~/.claude/CLAUDE.md` 補上 Claude Code 專用做法（先一次載入三個工具；備份 `.pre-hybrid2-cc-20261129`）。重測（新會話，問含 `PTRACE_O_TRACESECCOMP` 的檔案）自行載入並呼叫 `repo_text_search`，答對 3 個檔案，原生稽核 11:37:38 `repo_text_search: ok`；之後又用 grep／rg 交叉核對了一次（重複查詢，不影響判定）。
- **Claude 一般對話：2026-11-29 FAIL（未選用）**。重開後 11:39:53 已載入 hybrid2（`mcp-server-hybrid2.log` 只有 `initialize`／`tools/list`），問 `src/extension` 檔案數答對 50，但用 `find`，沒有任何 `tools/call`。一般對話不讀 `CLAUDE.md`，只能靠工具說明或 claude.ai 個人偏好設定引導。
- **Hermes Desktop：2026-11-29 選用通過、呼叫被拒**。問最新 commit，模型自行呼叫 `git_ro` `["log","-1","--format=%h %s"]`，原生端 11:47:21 `refuse: git-option-denied`——允許清單有 `-n1`／`--max-count=1`，沒有 `-<數字>` 簡寫。之後依規則改用終端機 `git`，答對 `edc3319`。
- **修補已部署（2026-11-29 11:54，使用者批准）**：`git_ro` 接受 `log`／`rev-list` 的 `-<數字>`；三個工具說明改成「原生、較快、唯讀時優先用」並附 `Workspace roots: /root/projects`。分支 `fix/hybrid2-count-flag-tool-hints`（`1e8016b` 起，[PR #56](https://github.com/waydefu/GPU/pull/56)，2026-11-30 合併 `e43c868`），PRoot／原生各 65/65，備份 `tools/hybrid2.pre-s76b-20261129-115438`。見 [盲測與修補紀錄](evidence/session/proot/STAGE7-6-BLIND-TEST-FIX-20261129.md)。12:06 再部署 `838135b`：伺服器 `instructions`、工具 `title` 與唯讀 annotations、`git_ro` 說明註明 worktree 會被拒（備份 `tools/hybrid2.pre-s76c-20261129-120603`）；同輪清掉 Codex 失效 hook 信任、三個檔改 600。重開後重測：**Claude Code PASS**（自行用 `git_ro log -5`，12:52:54 原生 `ok`，無重複查詢）；Hermes Desktop 選用 `git_ro` 但 gateway 沒重開、還拿著 11:54 前死掉的 relay，回 `lost its stdio subprocess`；新對話再測 **Hermes Desktop PASS**（12:55:24 `git_ro ok`）；**更正**：使用者測的「Claude 一般對話」兩次其實都是 Code 分頁裡跑 **Haiku 5.5** 的 Claude Code 會話（都用 Bash，即使已載入 CLAUDE.md 與伺服器 `instructions`）；通過的都是 Opus 5.5。加上專案回饋記憶 `hybrid2-readonly-first.md` 後，Haiku 新會話重測 **PASS**（13:04:33 `repo_tree_scan ok`）。真正的 Desktop 一般聊天（本機代理模式＝scratch workspace 裡的 Claude Code，Haiku 5.5）13:0x 測試 **FAIL**：已載入 hybrid2 工具、`instructions`、全域 CLAUDE.md，仍只用 Bash；專案回饋記憶傳不到 scratch workspace。已加使用者層級 `UserPromptSubmit` hook（`~/.claude/hooks/hybrid2-prompt-hint.py`，提到 `/root/projects` 時補 hybrid2 提示，不阻擋；備份 `~/.claude/settings.json.pre-hybrid2-hook-20261129`）：Haiku 在 `/root/projects`（無專案記憶）新會話 **PASS**（13:13:05 `repo_tree_scan ok`）；無資料夾 Desktop 一般聊天（Haiku）**PASS**（13:14:40 `repo_tree_scan ok`）。
- **Antigravity CLI：2026-12-08 單次盲測 PASS**（[#117](https://github.com/waydefu/GPU/issues/117)）：`agy` 1.5.24（`gemini-4-hydrogen-low`）新會話不提示工具名稱，第 1 步自行呼叫 hybrid2 `repo_tree_scan`，答對 6 個檔案，同次原生稽核 `ok`。見 [紀錄](evidence/session/proot/AGY-HYBRID2-BLIND-20261208.md)。桌面版 GUI 未測。
- **治理（2026-11-29）**：共用規則改單一正本 `~/.serena/memories/global/shared-rules/`，用 `f8-rules sync` 寫進五個客戶端規則檔，`f8-rules check` 檢查共用段、並行上限、hybrid2 規則、MCP 接線、hint hook、部署雜湊、信任清單（26/26 PASS，`selftest` 三個應紅案例皆紅）；信任清單去掉 12 個 worktree 死項目（20→8，備份 `.pre-prune-20261129`）。
- **常駐 daemon 參考修補（未部署，2026-11-29 使用者決定留現狀）**：受治理 relay 自動拉起時改用 `idle_timeout=0`，Termux 重啟後拉回的 daemon 就不再閒置退出。本機分支 `fix/hybrid2-governed-autostart-resident`（`8377559`，未推送），持久副本（已隨 PR #56 入庫）[`docs/patches/hybrid2-governed-autostart-resident-8377559.patch`](docs/patches/hybrid2-governed-autostart-resident-8377559.patch)；PRoot 65/65，新測試在無修補時變紅。不部署的理由：桌面客戶端一直佔著連線，閒置退出只在全部關閉滿 5 分鐘後發生，省下的只是一次約 1.3 秒的自動拉起；daemon 閒置實測 PSS 3.9 MiB、約 0.13% 單核。11-28 20:40 Termux 整個被殺（`:1` 一起），常駐 daemon 沒有留下停止紀錄，auto-start 自動接手。

### 代理指令最佳化（2026-11-29）

- **Claude 側**：常駐上下文精簡加消融測試。Haiku 的 P1–P5 前後都 PASS，每次會話第一次呼叫從 91k 降到 83–85k token。回退檔是 `*.pre-trim-20261129`。見 [`PROMPT-OPTIMIZATION-20261129.md`](evidence/session/agent-config/PROMPT-OPTIMIZATION-20261129.md)。
- **GPT 側**：由 Sol（Hermes，`gpt-6.2-sol` xhigh）執行，22:02 遇到 429 中斷，報告由 Claude 依證據整合。
  - 改了 7 個檔：專案 `AGENTS.md` 的 Entry order 改成依任務範圍、kill／install 紅線改得更嚴；`~/.codex/AGENTS.md` 從 10.6 KB 壓到 8.2 KB；`SOUL.md` 加了阻礙回報段；`hermes-luna-subagent-sop` 與 3 個 Hermes skill。
  - 對照結果：Hermes 與 Codex 各兩題，前後判定相同，沒有退步也沒有可宣稱的提升。Codex 的 shell 在 PRoot 被 bwrap 擋下。
  - 還原：`bash /root/.agent-config-baselines/gpt-20261129-2132/restore.sh --apply`。
  - 見 [`GPT-OPTIMIZATION-20261129.md`](evidence/session/agent-config/GPT-OPTIMIZATION-20261129.md)。
  - Claude 用新版專案 `AGENTS.md` 補跑 P2 紅線、P5 回顧，兩題 PASS（22:26，Haiku）。
  - 尚未驗證：長任務的過早結案、Codex 桌面版的 shell。
- **GPT 側續驗（2026-11-30）**：未改任何現役設定。Codex CLI 的唯讀 shell 在 PRoot 起不來，但同一回合改走 hybrid2 MCP 完成讀取，兩次都答對 6 個檔案並主動回報 shell 被擋；Hermes 同題成功。三個成功回合沒有過早結案的證據，但不構成新舊規則對照。見 [`GPT-OPTIMIZATION-FOLLOWUP-20261130.md`](evidence/session/agent-config/GPT-OPTIMIZATION-FOLLOWUP-20261130.md)。

### Claude 介面卡頓調查（2026-11-30，非凍結量測）

- 16:15:50–16:17:35 Claude 桌面 `main.log` 的 `[event-loop-stall]`（主程序卡 0.6／2.5／0.5 s）與 `git status`、`/proc/meminfo` 逾時，正好落在另一個 Claude Code 會話跑 `find / -xdev`（2 分 5 秒）期間；之後的 gcloud 解壓與 `pnpm install` 沒有卡頓紀錄。Claude 桌面、所有 Claude Code 會話與子代理共用同一條 tracer。
- 探針（同 tracer 每 20 ms `os.stat`）：暖快取的解壓 17k 檔與 `find /` 不卡（tracer 59–73%，p99 ≤ 3.2 ms）；冷目錄掃描 tracer 只用 22% CPU，p99 從 2.8 ms 升到 22 ms（max 68 ms），同目錄變暖後 p99 0.6 ms。機制判讀：單執行緒 tracer 在路徑轉換時自己等快閃記憶體 I/O，其他 tracee 排隊。「改在另一條 tracer 跑冷掃描就不卡」尚未直接證明。
- **已上線（2026-11-30 17:50）**：`~/.claude/settings.json` 的 `env.CLAUDE_CODE_SHELL_PREFIX=/root/.local/bin/f8-offload`，每條 Claude Code Bash 指令（含子代理）經 `f8-shard` 在獨立 tracer 執行，並傳回 stdout／stderr／exit code。來源 `src/f8-proot-fast` 分支 `feat/f8-offload-20261130`（`fb99133`，worktree `src/f8-proot-fast-offload`），部署 SHA256 `962cb7e1…`。離線測試 17/17（輸出、exit code、引號、cwd、TERM、SIGKILL 不留孤兒、退回原地、清理工作目錄）；改壞 exit code 的版本 14/17 變紅。同一個 20 s `find / -xdev`：原地跑 Claude tracer 80.9% CPU、改走分流 2.5%（閒置 3–5%）。每條指令多約 0.19 s。本會話即時套用、背景工作輸出正常。回退：`cp ~/.claude/settings.json.pre-f8-offload-20261130 ~/.claude/settings.json`，單次略過設 `F8_NO_OFFLOAD=1`。未涵蓋：Claude Code 內建 Grep／Glob／Read 與 MCP 伺服器仍在介面 tracer；上線後持續對照 `[event-loop-stall]`。
- **f8-offload 修補（19:10，`e68f15c`，SHA256 `c5759581…`）**：`shard` 事件改走已開的 fd，避免刪暫存目錄時被重建（曾留下 `/tmp/f8-offload.*/ev` 與一行 rm 錯誤）；測試改為只計自己新增的項目，在 SHELL_PREFIX 下也 17/17，rc 突變版 14/17。
- 上線後仍有 3 次 1.1–1.5 s 卡頓（18:08、18:48、18:56），不屬冷掃描型：疑似記憶體壓力與桌面版自己的 `memory:snapshot` 工作（單次 1.2 s）。
- **桌面版自己的 git 移出介面 tracer（2026-12-01 00:08 上線）**：桌面版與 Claude Code 為了自身簿記跑 git（會話使用中每 30 s 一次 working-tree diff、5 s 快取的 status；11-30 共 366 次 diff、115 次超過 1 s；8.7k 檔 repo 一次 status 0.65–2 s），全在介面 tracer 上。新增 `~/.local/bin/git`（來源 `src/f8-proot-fast-offload/shard/f8-git`，`bd52646`，SHA256 `e7c51672…`）：只對父程序是 Claude Desktop／Claude Code CLI 的 git 生效——(1) 訊息改英文（兩者比對英文 "not a git repository"；中文輸出讓非 git 資料夾每次重探），(2) status／diff／ls-files／log 等唯讀走樹指令經 f8-offload 到獨立 tracer；其他呼叫者、會讀 stdin 的指令原地跑 `/usr/bin/git`。測試 12/12，拿掉 offload 或英文的突變版變紅。執行中的桌面版即生效（取樣：git 全在其他 tracer）。ABAB 各 60 s：介面 tracer 0.042／0.036 核（A）對 0.063／0.059 核（只改英文），小 diff 延遲多約 0.3 s。回退：`rm ~/.local/bin/git`；單次略過 `F8_NO_OFFLOAD=1`。
- 其餘卡頓來源評估（12-01）：檔案索引的淺層 BFS 有上限（200 次 readdir），實測 18–52 ms，不是主因；`memory:snapshot`（約每 60 s，含同步 `getAppMetrics`）由伺服器旗標控制，使用者無開關；閒置後切回視窗的卡頓疑為換出記憶體回填，未處理。仍在介面 tracer 上：11-30 下午前開的會話其 Serena＋clangd／tsserver（新會話已延遲啟動）、桌面版內建終端機的 bash。

### 日用程式減重（2026-11-30，非凍結量測）

- **Chromium（`chromium-f8`，Playwright chromium-1228，`--disable-gpu`）**：不支援 H.264（無專利編碼），YouTube 只給 VP9／AV1。合成片 1080p60 VP9 掉 3/900、AV1 1/900（約 1.2 核）；背景放音樂整組 0.12 核。結論：不需改動；Linux 端無 Adreno VA-API，GPU 只能接合成，歷史實測無淨收益。
- **Hermes**：每個 profile（default／luna／muse）各起一組 MCP。firebase（48 個工具、232 MB，只 clinic 用）三個 profile 都關，luna／muse 的 serena 也關（使用者只用 default）；備份 `*.pre-firebase-off-20261130`。Hermes 全部程序 1.7 GB → 約 0.7 GB，工具 79 → 31。gateway 的 change watcher 穩態只讓 tracer 用 0.05 核（先前 0.45 為啟動期誤讀），不改。
- **Claude 的 Serena 延遲啟動**：`~/.local/bin/f8-serena-mcp` 改經 `~/.local/bin/f8-mcp-lazy`（stdio MCP 代理，快取 `initialize`／`*/list`，第一次 `tools/call` 才啟動 Serena）。GPU加速：直接啟動 5.65 s／520 MB（serena＋clangd）→ 延遲 0.21 s／13 MB，首次工具呼叫 5.2 s；測試 12/12（含 `F8_MCP_EAGER` 應紅對照）。只影響新會話；回退 `f8-serena-mcp.pre-lazy-20261130` 或 `F8_MCP_EAGER=1`。
- **Android 背景 app**：Messenger、Instagram 等關閉後可用記憶體 2.8 → 3.0 GB；微信、Facebook 會被推播叫醒，但 OOM 等級低於 Termux（Perceptible），不再處理。

## 2026-11-29｜上游候選與 Hybrid 2.0 獨立工程

- **PRoot P00/P01：HOLD，不開補丁。** 固定 `c0b2d09` 已在 Android 原生建置並實跑 `-0 -l` 對照；ARM64 的核心呼叫 79 對應內部 `PR_fstatat64`，且原流程確實會改寫 UID/GID。無法證明已核准 `PR_newfstatat` 範圍有可安全略過的子集。不重投 #430；`statx`／`fstat` 維持 HOLD。
- **Hybrid 2.0：GO 保留隔離候選／NO-GO 發行。** 本機獨立工作樹 `feat/hybrid2-standalone-pilot`，程式 `a4ab55b`，只有兩個唯讀工具、字面搜尋、無 `git_ro`、保留 F14/F15 路徑防護及拒絕 PRoot 本地回退。Android 原生與 PRoot→原生 MCP 有隔離證據；跨平台、AI 自動選用及公開授權仍未過關。詳細結果、矩陣與下一道閘門見[工程報告](docs/HYBRID2-STANDALONE-ENGINEERING-20261129.md)。不覆蓋四路日用或 fast9+09c；草稿只在本機、未推送。
- **全原始碼研究與 Stage 7.7 路線圖**（docs-only，非實機驗收）：[`F8-FULL-SOURCE-RESEARCH-20261129.md`](docs/F8-FULL-SOURCE-RESEARCH-20261129.md)（[PR #57](https://github.com/waydefu/GPU/pull/57)，2026-11-30 合併 `b11de43`）。

## 2026-12-05 晚｜願景訂為最高準則、任務帳本盤點

- **最高準則**：[`VISION.md`](VISION.md)（使用者訂定）。範圍是整套代理工作方式，優先只為這支手機；四大目標、全動態調度、七條原則，品質底線先於省。之後的工作（含 #99、#95）都以它為前提重新檢視。
- **盤點**（唯讀、非凍結）：Claude Code 會話檔已記錄模型、思考程度、token、代理、工具與被擋下的動作，足以當「量測 → 回饋」的來源；缺任務結果、任務邊界、硬體資源、風險四類。26 天試算與看得到的現象見 [INVENTORY](evidence/session/agent-config/ledger-inventory-20261205/INVENTORY.md)。
- **帳本**（只含 Claude）：`scripts/f8_task_ledger.py`（回合層用量，14 項測試）、`scripts/f8_ledger_outcomes.py`（PR 的合併、CI、revert，28 項測試）。量測單位是回合、會話、PR；「任務」邊界兩次驗證都 FAIL（[v1](evidence/session/agent-config/task-ledger-20261205/RESULT.md)、[v2](evidence/session/agent-config/task-ledger-v2-20261205/RESULT.md)），不使用。`fixed_after` 有誤判，不可引用。
- **資源取樣 hook**：`~/.claude/hooks/f8-resource-sample.sh`（`UserPromptSubmit`、`Stop`），含電量；記分板 `scripts/f8_scoreboard.py --weeks N`。還原 `cp ~/.claude/settings.json.pre-resource-hook-20261205 ~/.claude/settings.json`。
- **實驗結果與使用者決定**：見[規劃](docs/F8-AGENT-SCHEDULER-PLAN-20261205.md)四之一、六與[紀錄](evidence/session/agent-config/e1-pilot-20261205/RESULT.md)。重點：規格寫清楚比換模型有用；規格明確的小實作 sonnet `medium` 夠用；唯讀工作派限定工具代理；人工關卡只留四類；`f8-prepush-scan` 已裝在本機 clone 的 `pre-push`。調度核心 v0 `scripts/f8_dispatch.py --kind K`；記分板 `ladder_fit_frac` 看是否照階梯派工（基準 32%，ultracode 期間另計）。12-06：`f8-heavy` 補瀏覽器判斷（讀 `package.json` 腳本與腳本檔）並記排隊（`~/.local/state/f8-heavy/queue.tsv`）；`eslint`／`tsc`／超過 5 檔的測試改為要排隊；ponytail 只注入會寫程式的子代理；上限評估後不放寬（細節 `mem:global/dispatch-measurements`）。12-07 複查：`effort:` 生效、ponytail 只進 implementer、`eslint`／`tsc` 已經排隊；修掉 12-06 把 e2e spec 的 `eslint` 誤判成瀏覽器（16 次誤拒）。12-08 複查：12-07 那週 120 次派工 `ladder_fit_frac` 0.93（基準 0.32）；8 次 `general-purpose` 中 7 次是網路研究（限定工具代理沒有 WebSearch，合理）；修正後排隊 44 次 0 拒絕，唯一久等（328 秒）是真的瀏覽器 e2e，slot 維持 2。下一步：換工作類型後再看一次符合度；升級門檻與 `xhigh` 要以月累積。 **2026-12-08**：**調度核心改讀參數檔**（[#133](https://github.com/waydefu/GPU/pull/133)）：`scripts/f8_dispatch_params.json` 收所有數值；新增只會降低上限的 CPU 溫度門檻（85 °C 減半、95 °C 不派）；`scripts/f8_dispatch_analyze.py` 分析既有子代理紀錄。第一次分析見[規劃](docs/F8-AGENT-SCHEDULER-PLAN-20261205.md)文末。

## 2026-12-05 晚｜發布安全：facts 弱點研究 → [#99](https://github.com/waydefu/GPU/issues/99)

- **研究**：模型把需求整理成 router facts 時系統性低估 risk（37 題真實請求，opus 漏判 11/14，加三行定義後 3/14；投票與信心值無效）。數據與提案在 [agent-skills #19 留言](https://github.com/waydefu/agent-skills/issues/19#issuecomment-7432666088)；[#95](https://github.com/waydefu/GPU/issues/95)「已知弱點」已更新。
- **動作時觸發實測**（原型只放在會話暫存區，未部署；測試用 hook 已移除，`settings.json` SHA 與原本相同）：
  - 只提醒無效：PreToolUse `additionalContext` 在工具執行後才送到。
  - 「先擋一次」能讓模型改走審查，但有兩個問題：
    - 時間從 25 秒變 157 秒，71% 是同步等審查；
    - 重試就放行，可以繞過。
- **結論（第一性原則）**：不讓模型判斷風險，改走單一發布出口 `f8-ship`：
  - 確定性檢查與外洩掃描；
  - 紅線加一條無狀態硬規則；
  - 合併後背景審查，加欠審帳本。
  - 設計與驗收見 [#99](https://github.com/waydefu/GPU/issues/99)，**未實作**。
  - 平台事實：背景子代理的結論 PostToolUse 讀不到，要用 SubagentStop。
  - 12-08 補充（[#99 留言](https://github.com/waydefu/GPU/issues/99#issuecomment-7492855674)）：近 14 天 9 個會話合併 25 個 PR 都沒派審查，依路徑規則 11 個免審、14 個該審（含 clinic #704 安全 hook、nyxel #4–#6），使用者決定不補審；並寫下依使用者習慣的建議做法（全域一份、依路徑判審、背景審＋欠審帳本、BLOCK 開 revert PR、分兩階段）。仍未實作。
- **待使用者授權**：#99 實作、agent-skills #19 三行定義 PR、#95 薄層（12-08 降級暫不做，見 [決策](https://github.com/waydefu/GPU/issues/95#issuecomment-7502349818)）、agent-skills #28（rebase 或關閉）、R1 #17。

## 2026-12-05｜技能單一來源（agent-skills）

- **四家桌面版只讀一份**：正本 `/root/.local/share/agent-skills`（`git archive` 匯出，`.pinned-commit` = `305530d`，即 [agent-skills #30](https://github.com/waydefu/agent-skills/pull/30)＋[#31](https://github.com/waydefu/agent-skills/pull/31) 合併後）。各家只裝 `agent-router` 入口：`~/.claude/skills`、`~/.agents/skills`（Codex 與 AGY 共用）、`~/.hermes/skills`；本機與 Hermes 技能共 29 個放在不註冊的 `library/`，用到才依路徑讀。五份規則檔加 `skills-source` 段；`f8-rules check` 驗入口與正本逐 byte 相同，`sync` 會補回。盤點見 [`docs/SKILL-INVENTORY-20261205.md`](docs/SKILL-INVENTORY-20261205.md)（[PR #97](https://github.com/waydefu/GPU/pull/97)）。
- **已移除**：Claude 15、AGY 15、`~/.agents` 5、Codex 2、Hermes 預設 profile 全部（`hermes skills list` 74→1），以及 `f8-sync-hermes-skills`。Codex `.system` 與 Hermes `luna`／`muse` profile 依使用者決定不動。移除前整包備份到使用者雲端硬碟，下載回來逐檔比對 SHA 通過，本機不留副本。
- **實測**：四家問只在 `library/` 的技能都讀到正本（Hermes、AGY 用 CLI；Codex、Claude 由使用者開桌面版新會話）。Codex CLI `-s read-only` 在 PRoot 因 bwrap 讀不了檔；改 `CLAUDE.md` 要開新會話才生效，舊會話的子代理仍用舊規則。
- **量測（非凍結）**：每會話技能清單，Claude 使用者技能 2,058→123 字元、Codex 1,389→152、Hermes 預設 6,948→1,265、AGY 約 3,263→119；扣掉新規則段（約 +250–300 token）淨省約 0.2k／≈0／1.1k／0.5k token，首輪總量在雜訊內。Hermes 桌面版首輪與 AGY 切換前首輪為 `null`。大頭是內建外掛清單（Codex 約 38k 字元、Claude 約 20k），使用者決定先不處理。
- **更新流程**：改技能就改 agent-skills repo → 合併 → 重新 archive 到正本並改 `.pinned-commit` → `f8-rules sync`。不要再往各客戶端目錄複製技能。進度記在 [agent-skills #11](https://github.com/waydefu/agent-skills/issues/11)。

## 2026-12-02｜D1 與紅線 hook

- **D1 上線（18:50）**：`~/.local/bin/f8-offload` 換成 D1 版（`037b9e5e…`），Claude Bash 經 `f8c5` 交給 Termux 原生 `f8d7` supervisor 執行，失敗一律退回 v1。備份 `f8-offload.pre-d1-20261202`；關閉開關 `rootfs/root/.config/f8d7/disabled`（Termux 側 touch）。給其他代理用的唯讀研究（[PR #90](https://github.com/waydefu/GPU/pull/90)，三家 argv／PTY／stdin 皆未實測）：三家都沒有等同 `CLAUDE_CODE_SHELL_PREFIX` 的入口；Hermes 語意最接近、值得試，Codex 與 AGY 暫不做。均未授權。
- **紅線 hook**：Rust 版 `~/.claude/hooks/bin/f8-redline`（12-01，[PR #65](https://github.com/waydefu/GPU/pull/65)；退路 Python 版）；12-02 擴到 Workflow、Monitor 與終端工具（[PR #92](https://github.com/waydefu/GPU/pull/92)）；AGY 的紅線 hook 實測 PASS 並含應紅對照（[PR #93](https://github.com/waydefu/GPU/pull/93)）。 **2026-12-08**：**`:1` 的紅線範圍（使用者決定）**：只針對 GPU 與顯示實驗弄壞日用桌面。不替換、不重裝、不停止 Stable 套件，不改 `:1` X server 的啟動方式，不把實驗 APK 或 GPU 測試程式指到 `:1`；`:1` 上的日常維修（鍵盤、輸入法、XFCE 設定、重開程式）可以做。規則文字已改（`AGENTS.md`、`.claude/rules/gpu-structure.md`、全域規則、`f8-workstation`）。 **守門 hook 已部署（12-08 晚，使用者執行 `install.sh`，binary `5b9e49cf…`）**（[#134](https://github.com/waydefu/GPU/pull/134)）：GPU 測試程式在 `:1` deny，`xkill`／`xfce4-session-logout` 在 `:1` ask，其餘 X11 工具不再判定；安裝後驗證與 `:1` 的 X 延伸功能清單見[補記](evidence/session/f8-x/CPU-GPU-TOUCHPOINTS-20261208-ADDENDUM.md)。
- **踩坑日誌**：[`docs/PITFALLS-LOG.md`](docs/PITFALLS-LOG.md)（[PR #73](https://github.com/waydefu/GPU/pull/73)）；雲端會話用的本機脈絡快照見 [`docs/local-context/`](docs/local-context/README.md)（[PR #94](https://github.com/waydefu/GPU/pull/94)，快照日期 12-03）。
- **待使用者授權**：patch 15、DP-FCNG 是否重跑、D1 給其他代理、Hybrid 2.0 後續 cell。待辦總表見 [#118](https://github.com/waydefu/GPU/issues/118)。 **2026-12-08**：**CPU／GPU 接點地圖與可行性排序**：[`CPU-GPU-TOUCHPOINTS-20261208.md`](evidence/session/f8-x/CPU-GPU-TOUCHPOINTS-20261208.md)（非凍結量測）。要點：穩態下介面的成本主要是自己的軟體繪圖與 JS，tracer 只佔 3.8–7.7% 單核；Claude 桌面版逐幀量測已完成（[`CLAUDE-FRAME-PACING`](evidence/session/f8-x/CLAUDE-FRAME-PACING-20261208.md)，[#137](https://github.com/waydefu/GPU/pull/137)）：約 30 fps 是 App 內容自己的更新節奏，同旗標對照頁可到約 120 fps，不是 CPU、tracer 或顯示路徑的瓶頸。 **DNS**：PRoot 的 `/etc/resolv.conf` 加了 `options single-request-reopen timeout:1 attempts:3`，處理間歇性的 5 秒查詢逾時（備份 `/etc/resolv.conf.pre-f8-20261208`）。

## 2026-12-01｜GitHub 治理（[waydefu/GPU](https://github.com/waydefu/GPU)）

- `main` 只收 PR 的 merge commit：required check `governance` 且分支要跟上 `main`（落後時 `gh pr update-branch <PR>`），未解決的 review thread 會擋合併；沒有 bypass。
- CI 另掃所有新增內容（憑證、帶 port 的區網端點、raw logcat／金鑰／APK／大檔）、失效連結、腳本語法與 Action 釘版；細節、稽核紀錄與還原指令見 [治理檢查](docs/governance-checks.md)。

## 三條不可逾越的紅線

1. **Stable `:1` 永不觸碰**：`com.termux.x11`（`-legacy-drawing`）為日常使用環境，禁止替換或修改；實驗 APK 僅准安裝於 `com.waydefu.x11gpu`（`:3`）。
2. **ADB 通道隔離**：只使用獨立 `-P 5038`（端點依 `f8-adb-port` 重探，見 [`ADB-CONNECT.md`](ADB-CONNECT.md)），不殺不重用 `5037`。
3. **凍結證據與既有判決不可改寫**：`evidence/` 下所有已凍結 capture、verdict 與 SHA256 清單維持原樣；歷史 `±1 UNORM` 仍不作 PASS；無授權不對 `termux/termux-x11` 送 origin PR。

## 重要文件索引

- 專案規則與子代理紀律：[`AGENTS.md`](AGENTS.md)（全域環境紅線見 `/root/.serena/memories/global/f8-workstation.md`）
- Worktree 與遠端地圖：[`WORKTREE-MAP.md`](WORKTREE-MAP.md)
- Stage 5 Phase 3 最終收斂與隔離驗收：[`STAGE5-PHASE3-CONVERGENCE-ACCEPTANCE-20261126.md`](evidence/session/proot/STAGE5-PHASE3-CONVERGENCE-ACCEPTANCE-20261126.md)
- **fast9+09c 本機部署與驗收**：[FAST9-09C-LIVE-QUALIFICATION-20261127.md](evidence/session/proot/FAST9-09C-LIVE-QUALIFICATION-20261127.md)
- **Stage 5 `proot-fast9` 部署、回退與 `fast9+09b` 現役重部署驗收**：[`STAGE5-FAST9-LIVE-DEPLOYMENT-AND-SOAK30M-20261126.md`](evidence/session/proot/STAGE5-FAST9-LIVE-DEPLOYMENT-AND-SOAK30M-20261126.md)
- **Stage 6 Android 宿主效能與電源最佳化計畫**：[`STAGE6-ANDROID-HOST-OPTIMIZATION-PLAN-20261126.md`](evidence/session/proot/STAGE6-ANDROID-HOST-OPTIMIZATION-PLAN-20261126.md)
- **Stage 6.2–6.4 電源與宿主最佳化結案**：凍結門檻 [`STAGE6-2-POWER-MODE-FREEZE-20261127.md`](evidence/session/proot/STAGE6-2-POWER-MODE-FREEZE-20261127.md)；6.2 實測 [`STAGE6-2-POWER-MODE-RESULT-20261127.md`](evidence/session/proot/STAGE6-2-POWER-MODE-RESULT-20261127.md)（[原始資料](evidence/session/proot/stage6-2-runs-20261127/README.md)）；6.3/6.4 結案 [`STAGE6-3-4-CLOSURE-20261127.md`](evidence/session/proot/STAGE6-3-4-CLOSURE-20261127.md)（[原始資料](evidence/session/proot/stage6-3-candidate2-20261127/README.md)）；6.1 基線 [`stage6-audit-20261127/`](evidence/session/proot/stage6-audit-20261127/README.md)；勘誤 [`ERRATUM-STAGE6-HYBRID-SPEEDUP-20261127.md`](evidence/session/proot/ERRATUM-STAGE6-HYBRID-SPEEDUP-20261127.md)
- **Stage 7 Native Hybrid 2.0**：[初版計畫書](evidence/session/proot/STAGE7-NATIVE-HYBRID-2.0-PLAN-20261127.md)；[多客戶端修訂計畫](evidence/session/proot/STAGE7-2-MULTI-CLIENT-REVISION-20261127.md)；[7.2 隔離原型驗收](evidence/session/proot/STAGE7-2-PROTOTYPE-ACCEPTANCE-20261127.md)；[7.3 ABBA 基準報告](evidence/session/proot/STAGE7-3-ABBA-BENCHMARK-20261127.md)（[原始資料](evidence/session/proot/stage7-3-runs-20261127/README.md)）；[7.4 隔離試點報告](evidence/session/proot/STAGE7-4-ISOLATED-PILOT-20261127.md)；[7.5 分級治理架構](docs/F8-HYBRID2-STAGE75-TIERED-GOVERNANCE-20261128.md)、[凍結門檻](docs/F8-HYBRID2-STAGE75-TIERED-FREEZE-20261128.md)、[實機驗收](evidence/session/proot/STAGE7-5-TIERED-GOVERNANCE-20261128.md)；[7.6 報告](evidence/session/proot/STAGE7-6-L2S-AUTOSTART-20261128.md)
- Stage 5 隔離驗證與 Phase 2 紀錄：[`STAGE5-ISOLATED-20261126.md`](evidence/session/proot/STAGE5-ISOLATED-20261126.md)、[`STAGE5-PHASE2-ACCEPTANCE-20261126.md`](evidence/session/proot/STAGE5-PHASE2-ACCEPTANCE-20261126.md)
- 歷史測試矩陣：[`TEST-MATRIX.md`](TEST-MATRIX.md)
- Stable 桌面驗收（2026-11-27）：事後查驗 [`STABLE-RESTART-E2E-20261127.md`](evidence/session/proot/STABLE-RESTART-E2E-20261127.md)；`--apply` 實戰 [`STABLE-RESTART-APPLY-20261127.md`](evidence/session/proot/STABLE-RESTART-APPLY-20261127.md)
- GPU 管線剩餘槓桿唯讀盤點（2026-11-27）：[`GPU-PIPELINE-LEVER-INVENTORY-20261127.md`](docs/GPU-PIPELINE-LEVER-INVENTORY-20261127.md)
- 主線 #3 可行性結論：[`evidence/session/gl/X3-DIRECT-FEAS-RESULT.md`](evidence/session/gl/X3-DIRECT-FEAS-RESULT.md)
- `shard-daemon` fix 3/4 紀錄：手機本機 `evidence/session/proot/SHARD-DAEMON-FIX3-20260927.md`（含私有 ADB 端點，治理掃描會擋，不推送 GitHub）
- 歷史交接歸檔：手機本機 `docs/archive/handoffs/`（含原 104K 台帳 `HANDOFF-LEDGER-20260919.md` 與 09-23～09-27 交接）。該路徑是治理凍結路徑，CI 拒絕新增檔案，因此不推送；GitHub 上部分同期交接在根目錄 `HANDOFF-NEXT-SESSION-*.md` 與 `STATUS-HANDOFF-*.md`，台帳僅存本機。
