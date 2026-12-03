---
name: stage75-tiered-governance
description: Stage 7.5 分級治理：2/4/6 GO、8 HOLD；11-28 已部署 4 路日用試點（僅 Claude Code）；原生 git_ro 遇 PRoot l2s 物件必拒；/proc children 不存在
metadata:
  node_type: memory
  type: project
  originSessionId: 11cdf7d9-4df8-46d5-9e15-01cee23032bb
  modified: 2026-11-28T02:36:22.667Z
---

2026-11-28 Stage 7.5 分級並發治理（PR #55 Draft 未合併，受治理腳本 `125eef8`，彙總 `11513936`）：2／4／6 路隔離驗收 GO，8 路 HOLD。執行槽 2/2/1/1；每 relay 閒置 PSS 約 16 MiB 是 8 路不可行的主因。

**4 路試點已部署（11-28，使用者指示）**：腳本在 `$HOME/build/proot-fast/tools/hybrid2/`，預算目錄 `$HOME/.f8hyb2-budget`，daemon 用 `tools/hybrid2/f8-hybrid2-pilot.sh` 經 `termux-bg-run` 起（不自動重啟，不在時 relay 走 PRoot）。只註冊 Claude Code 使用者範圍 `hybrid2`，`--native-tools repo_tree_scan,repo_text_search`。紀錄：`evidence/session/proot/STAGE7-5-PILOT-DEPLOY-20261128.md`。

**F13 陷阱**：PRoot link2symlink 讓 git loose object 在宿主是指向 `rootfs/.l2s/` 的 symlink → 原生 git_ro 一律 `symlink-escape`。fixture 用原生 git 建所以驗收沒抓到；測 git 工具要用 PRoot 寫過的真 repo。

**量測陷阱**：此核心沒有 `/proc/PID/task/TID/children`；量程序樹用 `/proc/*/stat` PPID 掃描。

**Stage 7.6（11-28）**：PR #55 候選 `c583002`：F13 精確兩跳放行、F14/F15 PRoot 越界修補、治理 auto-start、日誌輪替。安全 S1–S6 PASS；矩陣 2/6 GO；4 路第一次 HOLD（soak 熱閘 50.9→40.7→39.7 °C 降溫中），使用者授權依 A4（先等熱穩態）重跑 → GO（32.4/32.0/32.0 °C）→ **F13 GO（隔離）**；**11-28 12:57 已依使用者指示替換試點為 7.6（彙總 `6ebf7354`）**：`git_ro` 原生、relay 加 `--auto-start`，常駐 daemon 由 `tools/hybrid2/f8-hybrid2-pilot.sh` 起；7.5 備份 `tools/hybrid2.pre-s76-20261128-125611`；紀錄 `STAGE7-6-PILOT-UPGRADE-20261128.md`。**PR #55 已合併 `68d60fd`（11-28）**。同日接入桌面版 Claude（只放 `claude_desktop_config.json`：Desktop 開 2 個 relay，一般對話一個、shared-pool 推給所有 Code session；`~/.claude.json` 使用者範圍的 hybrid2 已由 Sol 移除，不要加回，否則每個 Code session 各佔一個租約）、Codex（`~/.codex/config.toml`）、AGY（`~/.gemini/config/mcp_config.json`）、Hermes（`~/.hermes/config.yaml`），四家都只跑 `tools/hybrid2/f8_hybrid2_launch.py`（固定治理變數、從 com.termux 程序補缺少的 Android 變數、`--auto-start`）；Claude 一般對話與 AGY 待重開生效。全域優先規則（11-28）：Claude `~/.claude/CLAUDE.md`、Codex `~/.codex/AGENTS.md`、AGY **`~/.gemini/GEMINI.md`**（`config/GEMINI.md` 不是載入路徑，Sol 更正）、Hermes `~/.hermes/SOUL.md`；盲測進度在 HANDOFF「Hybrid 2.0 全域規則與盲測」（11-29：Hermes CLI、Hermes Desktop、Codex 桌面、Claude Code 通過；「Claude 一般對話」兩次其實是 Code 分頁的 Haiku 5.5，Haiku 不照 CLAUDE.md 用 hybrid2，加了回饋記憶 [[hybrid2-readonly-first]] 後通過；無資料夾的 Desktop 一般聊天＝scratch workspace 的 Claude Code，讀不到專案記憶；11-29 加了全域 UserPromptSubmit hook `~/.claude/hooks/hybrid2-prompt-hint.py` 後 Haiku 在專案外與無資料夾一般聊天都通過；Codex 獨立 CLI 選用但呼叫失敗）。Claude Code 第一次盲測改用 grep：MCP 工具延遲載入，規則要明寫「先 ToolSearch 一次載入三個」才會用（11-29 補進 CLAUDE.md）。Claude 一般對話載入了 hybrid2 卻用 find（不讀 CLAUDE.md）；Hermes Desktop 選用 git_ro 但 `log -1` 被拒（允許清單沒有 `-<數字>`，只有 `-n1`）；11-29 11:54 已修補部署（`1e8016b`：`-<數字>`＋工具說明附 roots 與優先提示，備份 `hybrid2.pre-s76b-20261129-115438`）；12:06 `838135b` 加 MCP `instructions`＋`readOnlyHint` 等 annotations（relay 自己回 initialize/tools/list，換 tools.py 不必重啟 daemon，但客戶端要重開才看得到）。Hermes `invalid_params` 是自訂 `--source` 被拒，不是模型連線壞。audit.jsonl 不記客戶端身分，歸屬只能靠時間對齊。daemon 閒置成本（11-29 實測）：PSS 3.9 MiB（另 15 MiB 在 swap），主迴圈 accept 每 250 ms、每條連線執行緒每 500 ms 醒一次，約 0.1% 單核；`idle_timeout` 只在 0 個客戶端連線滿 5 分鐘才觸發。11-28 20:40 Termux 整個被殺（`:1` 一起），常駐 daemon 無 stop 紀錄，auto-start 自動接手。「auto-start 改常駐」分支 `fix/hybrid2-governed-autostart-resident` 已寫好測好但判定收益太小、未部署；11-29 使用者定留現狀，本機 commit `8377559`，持久 patch 在 `docs/patches/hybrid2-governed-autostart-resident-8377559.patch`（/tmp worktree 可能被清）。4 個租約由所有客戶端共用。先前執行有外接散熱器（時間不明），重跑時關閉。報告 `evidence/session/proot/STAGE7-6-L2S-AUTOSTART-20261128.md`，交接 `HANDOFF-STAGE7-6-20261128.md`。連續實機測試會把電池推到 48 °C，矩陣前要等熱穩態。見 [[proot-l2s-hides-links]]。

11-29 信任清單去掉 12 個 worktree 死項目（20→8，備份 `trusted-git-roots.json.pre-prune-20261129`），worktree 現在回 `git-checkout-not-trusted`；跨客戶端一致性用 `f8-rules check`。

**Why:** 下輪擴充（Hermes/Codex 接入、git_ro 分流、8 路）都從這個部署狀態接手。
**How to apply:** 改信任邊界或接新客戶端前先讀試點紀錄；回退用 `f8_hybrid2_ctl.py disable` 或 `claude mcp remove hybrid2 -s user`。相關 [[verify-before-device-runs]]。
