# Native Hybrid 2.0 工具（`hybrid2` MCP）使用規則 — 跨 client 共用

2026-11-28 起已接入 Claude（Code 分頁＋一般對話）、Codex、Antigravity、Hermes 桌面版。原生 daemon 在 Termux 側執行（不經 PRoot ptrace），讀檔、走訪目錄和 git 都比 PRoot 內快：f8-proot-fast 的 `git show --stat` 約 48 ms，PRoot 要 251 ms；upstream 的 `text_search` 約 0.6 s，PRoot 要 1.9 s。實作與驗收見 `GPU加速/evidence/session/proot/STAGE7-6-*.md`。

## 何時優先使用

`hybrid2` 出現在工具清單時，`/root/projects` 底下的**唯讀**作業優先用它（路徑用絕對路徑）：

| 需求 | 工具 | 備註 |
|---|---|---|
| 檔案清單、檔案大小、SHA-256、目錄規模 | `repo_tree_scan` | 大目錄設 `max_entries`；`compute_sha256:false` 只要清單時更快 |
| 全文搜尋（固定字串或簡單正則） | `repo_text_search` | 固定字串設 `fixed_string:true`；`include_ext` 限定副檔名；正則是 Python `re` 語法 |
| 唯讀 git | `git_ro` | 允許：`status diff log show grep blame ls-files ls-tree cat-file rev-parse rev-list merge-base branch tag describe for-each-ref name-rev shortlog symbolic-ref count-objects` |

同一查詢不要兩邊都跑。

## 客戶端全域規則與驗收入口

- Claude Code：`~/.claude/CLAUDE.md`（不代表 Claude Desktop 一般對話會載入）。Codex：`~/.codex/AGENTS.md`。Hermes：`~/.hermes/SOUL.md`，不放會被自動改寫的 `MEMORY.md`。
- Antigravity：安裝版語言伺服器含 `~/.gemini/GEMINI.md`，優先指令放這裡；不要把 `~/.gemini/config/mcp_config.json` 的目錄當成全域規則載入路徑。
- 驗收進度見 `GPU加速/HANDOFF.md` 的「Hybrid 2.0 全域規則」。新會話用不指定工具的唯讀問題，分別確認模型選用、工具回傳成功、原生 Termux 的 `~/.f8hyb2/audit.jsonl` 有同次 `ok`；工具列得出來不等於通過。

## 何時改用原有工具（不要重試 hybrid2）

- `hybrid2` 不在工具清單、連線失敗，或回 `admission refused: budget exhausted`（4 路共 4 個租約，被其他 client 佔滿）。
- 回 `Policy refused: …`：
  - `git-checkout-not-trusted`：repo 不在 `$HOME/build/proot-fast/tools/hybrid2/trusted-git-roots.json`。
  - `gitfile-absolute`：git worktree 不支援。worktree 也不放進信任清單（2026-11-29 已清掉 12 個），所以通常先回 `git-checkout-not-trusted`；兩者都改用一般 git。
  - `path-outside-map`、`symlink-escape`、`hidden-link`、`l2s-path`、`protected-path`：安全拒絕，不要繞。
  - `subprocess-output-limit`：輸出太大，縮小範圍或改用原工具。
- 路徑不在 `/root/projects` 底下。
- 需要寫入：寫檔、git 的 commit／checkout／push／stash 等。
- 讀單一檔案內容：用一般讀檔工具。
- 需要依 `.gitignore` 過濾：`repo_tree_scan`／`repo_text_search` **不套用 `.gitignore`**，會掃所有非 `.git` 檔。這時用 `rg`／`rg --files`。
- 複雜或多分支正則、或要用 `rg` 專屬選項：`/usr/bin/rg` 較快（實測多分支正則 rg 563 ms，hybrid2 837 ms）。
- 符號定義／參照／重構：Serena。
- 高雜訊 CLI 摘要：RTK。
- `python_json_summary` 在 PRoot 側執行、沒有加速，用不用皆可。

## 維運

- **租約分配（2026-11-28 改）**：Claude Desktop 依 `claude_desktop_config.json` 固定開 2 個 relay，一個給一般對話，一個是 `shared-pool`，由 `localMcpBridge` 推給所有 Code／Cowork session。`~/.claude.json` 使用者範圍的 `hybrid2` **已移除**（備份 `~/.claude.json.bak-hybrid2-20261128`）。原本每個 Code session 會再各佔 1 個租約，開 2 個 session 就把 4 個用滿，Hermes 和 agy 會被 `admission refused: budget exhausted` 擋下。不要再把它加回使用者範圍。2026-11-28 重開後驗證：只剩 Desktop 的 2 個 relay，Code session 透過 shared-pool 正常呼叫 `repo_tree_scan`。**Hermes 注意**：常駐 gateway 第一次連 hybrid2 被拒絕後，會把它 `parked` 直到要求重連；之後即使有空租約也不會自己重試（此時 `hermes mcp test hybrid2` 是成功的）。要在 Hermes 裡執行 `/reload-mcp` 並 `/approve`，或等 gateway `--idle-exit` 後重新啟動。若 Code session 看不到 `mcp__hybrid2__*`，先查 Desktop 的 `mcp-server-hybrid2.log` 裡 shared-pool 有沒有啟動。

- 唯一啟動指令：`$HOME/build/proot-fast/tools/hybrid2/f8_hybrid2_launch.py`。daemon 不在時會自動拉起（約 1.3 s）。
- 常駐 daemon：`termux-bg-run …/tools/hybrid2/f8-hybrid2-pilot.sh`。
- 全部改走 PRoot：`python3 …/tools/hybrid2/f8_hybrid2_ctl.py disable`；恢復用 `enable`。
- 改版生效範圍：`f8_hybrid2_tools.py` 的工具說明／`instructions` 由 relay 回答，客戶端重開即生效，不必重啟 daemon；改 `f8_hybrid2_policy.py` 要 `f8_hybrid2_ctl.py stop` 讓 daemon 重新拉起，這會斷開所有客戶端的 hybrid2 連線，事先告知使用者。
- 治理檢查：`f8-rules check`（四家規則檔的共用段、並行上限、hybrid2 規則、MCP 接線、hint hook、部署雜湊、信任清單）；改共用段只改 `global/shared-rules/*.md` 再 `f8-rules sync`；`f8-rules selftest` 驗證檢查會變紅。
- 新增信任 repo：編輯 `trusted-git-roots.json`（獨立 repo 根，非 worktree），之後重啟 daemon。
