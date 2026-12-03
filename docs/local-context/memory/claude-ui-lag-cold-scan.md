---
name: claude-ui-lag-cold-scan
description: Claude 卡頓＝介面 tracer 被檔案 I/O 塞住；已上線 f8-offload（Bash 分流）與 f8-git（桌面版自己的 git 分流＋英文）；主因、量測與回退方法
metadata:
  node_type: memory
  type: project
  originSessionId: ffccdc86-97af-48dc-a2d4-c8469e5616ef
  modified: 2026-11-30T08:58:56.627Z
---

2026-11-30 實測（Claude 桌面 tracer 13001；Claude Code 會話、子代理、它們的 Bash 全掛在同一條 tracer 下）：

- 16:15:50–16:17:35 的卡頓（`[event-loop-stall]` main 被卡 620／2527／502 ms、`git status timed out`、`/proc/meminfo ... timed out`、設定檢查 >2 s）正好落在 clinic 會話的 `find / -xdev -name ...`（16:15:42–16:17:47，跑了 2 分 5 秒）期間。之後的 gcloud 解壓（16:19:22–16:20:16）與 pnpm install **都沒有**卡頓紀錄。當天先前把卡頓歸咎於 gcloud 解壓是**誤判**。
- 暖快取下同一條 tracer 跑：解壓 17k 檔（225 MB）tracer 73%、`find / -xdev` 20 s tracer 59%，探針（os.stat 每 20 ms）p99 ≤ 3.2 ms → 不卡（對照組沒變紅，INVALID）。
- 冷目錄（uv／node_modules／.cache，64k 項）：同一條 tracer 8.1 s、tracer 只用 22% CPU（在等 I/O），探針 p99 22 ms（idle 2.8 ms）、max 68 ms；同一棵目錄暖了重掃 2.5 s、p99 0.6 ms。→ 機制：單執行緒 tracer 做路徑轉換／stat-at-enter 時自己卡在快閃記憶體 I/O，其他 tracee（含 UI）全部排隊。
- 「分到另一條 tracer 就不卡」：對冷掃描今天**沒能直接證明**（兩次挑的目錄其實都是暖的）；方向由 TRACER-SHARD-01（SHARD_REMOVES_STUTTER）支持。

**Why:** 卡頓根因與修法選擇都靠這組數據；別再把「當下看到在跑的重工作」直接當成兇手。
**How to apply:** 查 Claude 卡頓先看 `/root/.config/Claude/logs/main.log` 的 `[event-loop-stall]` 時間，再對照各會話 transcript（`~/.claude/projects/*/<id>.jsonl`，時間是 UTC）的工具呼叫。記憶體低（MemAvailable 約 2.5 GB）時快取容易被擠掉，冷掃描更容易發生。Claude Code CLI 的 stdin／stdout 是 socketpair，若要把會話搬到獨立 tracer，不能靠 /proc/<pid>/fd 重開，要用 SCM_RIGHTS 傳 fd。相關：[[tracer-shard-v7]]、[[hybrid2-readonly-first]]。

**2026-11-30 17:50 已上線修補**：`~/.claude/settings.json` `env.CLAUDE_CODE_SHELL_PREFIX=/root/.local/bin/f8-offload`（設定會即時套用到執行中的會話）。每條 Bash 指令改在自己的 tracer 跑；同一個 `find /` 讓 Claude tracer 從 80.9% 降到 2.5%，每條指令多約 0.19 s。來源 `src/f8-proot-fast` 分支 `feat/f8-offload-20261130`、測試 `tests/test_f8_offload.sh`。回退用 `settings.json.pre-f8-offload-20261130`，單次略過 `F8_NO_OFFLOAD=1`。Bash 輸出 stdout／stderr 分開回傳，順序可能和原地不同。

**2026-12-01 00:08 第二刀：桌面版自己的 git**：`~/.local/bin/git`（f8-git wrapper，來源 `src/f8-proot-fast-offload/shard/f8-git` `bd52646`）只攔父程序是 Claude Desktop／Claude Code CLI 的 git：改英文訊息（桌面版比對英文 "not a git repository"，中文輸出害它每次重探非 git 資料夾）＋ status／diff／ls-files／log 等經 f8-offload 移到別條 tracer。ABAB：介面 tracer 0.04 對 0.06 核。檔案索引 BFS 有上限、只 20–50 ms；memory:snapshot 由伺服器旗標控制，關不掉。桌面版 git 路徑啟動時解析，執行中的桌面版 git-worker 已走 wrapper，檔案索引那條要桌面版重開後才確認。回退 `rm ~/.local/bin/git`。
