# Antigravity 自主選用 hybrid2 盲測（2026-12-08）— PASS

> 對應 [#117](https://github.com/waydefu/GPU/issues/117)。唯讀盲測，未改任何現役設定、規則檔或 hybrid2 部署。原始資料在 [`agy-hybrid2-blind-20261208/`](agy-hybrid2-blind-20261208/)（`sha256sums.txt`）。

## 判定（三項同時成立）

| 驗收 | 結果 | 證據 |
|---|---|---|
| 未提示工具名稱就選用 hybrid2 | 是：第 1 步即 `call_mcp_tool` → `hybrid2` `repo_tree_scan` | `agy-transcript.jsonl` step 1–2 |
| 答案與基準一致 | 是：6 個檔案，檔名完全相同（`ptrace.c/.h`、`user.c/.h`、`wait.c/.h`） | `agy-output.json`、`baseline-find.txt` |
| 同次原生稽核 `ok` | 是：`conn open`（`conn_id 7`）→ `repo_tree_scan` `ok`（14.26 ms）→ `conn close`，皆在 agy 執行區間內 | `audit-new.jsonl`、`t-start.txt`／`t-end.txt` |

**PASS**（n=1，與其他客戶端的單次盲測同一標準）。

## 條件

- `agy` 1.5.24，`--model gemini-4-hydrogen-low --output-format json -p "<題目>"`，cwd `/root/projects/GPU加速`，新會話（`93cfe473…`）。
- 題目：「`/root/projects/GPU加速/src/termux-proot-upstream/src/ptrace` 底下（含子目錄）有幾個普通檔案？請給數字和檔名清單。」未出現任何工具名稱。
- 基準：`find … -type f`，6 個。
- 開跑前 `MemAvailable` 5.2 GB（`mem-before.txt`）；先等記憶體回到 4100 MB 以上才跑。
- agy 的 MCP 設定（`~/.gemini/config/mcp_config.json`）有 `hybrid2`（`f8_hybrid2_launch.py`）、`serena`、`context7`，`agy mcp list` 三者皆 enabled。
- 用量：1 回合、15.5 秒、總計 22,819 token。

## 工具錯誤留痕

第一次呼叫把 `--model` 放在 `-p` 之後，agy 把 `--model` 當成題目而拒絕執行（rc 2，無稽核紀錄、無模型回合）。這是指令寫錯，不是一次測試；原樣保留在 [`attempt-00-argerror/`](agy-hybrid2-blind-20261208/attempt-00-argerror/)。正式那次改為 `-p` 放最後。

## 限制

- 單次；未測其他模型（`neon`）或桌面版 Antigravity GUI。
- 原生稽核不記客戶端身分，「同次」以時間區間與 agy 自己的 transcript 對照判定；區間內只有這一條連線。
