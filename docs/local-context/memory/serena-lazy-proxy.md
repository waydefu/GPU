---
name: serena-lazy-proxy
description: Claude 會話的 Serena 改為延遲啟動（f8-mcp-lazy 代理）：連線只用 13 MB，第一次呼叫工具才拉起 Serena＋clangd（約 5 s、520 MB）
metadata:
  type: project
---

2026-11-30 上線：`/root/.local/bin/f8-serena-mcp`（Claude user-scope MCP）最後改成 `exec f8-mcp-lazy --key <...> -- serena start-mcp-server ...`（備份 `f8-serena-mcp.pre-lazy-20261130`）。`/root/.local/bin/f8-mcp-lazy` 是 stdio MCP 代理：有快取時自己回答 `initialize`、`*/list`、`ping`，第一個其他請求（通常 `tools/call`）才啟動 Serena，並先重送 client 的 `initialize`。沒有快取或協定版本不同就立刻啟動並記錄答案。快取在 `~/.cache/f8-mcp-lazy/`，key 含 context、專案、serena 版本、`serena_config.yml`／`project.yml` mtime 與完整指令。`F8_MCP_EAGER=1` 關閉延遲。

實測（GPU加速）：直接啟動 init 5.65 s、RSS 520 MB（serena＋clangd）；延遲 init 0.21 s、13 MB、21 個工具相同；第一次 `tools/call` 5.2 s 後恢復 521 MB。測試 `~/.local/share/f8-mcp-lazy/test_f8_mcp_lazy.py` 12/12（含 `F8_MCP_EAGER` 應紅對照，用自己的 HOME 不碰真快取）。

**Why:** 每個 Claude 會話都帶 Serena（100–440 MB＋語言伺服器）但大多從不呼叫；記憶體壓力是 Claude 剩餘卡頓的嫌疑。
**How to apply:** 只影響之後新開的會話。Serena 工具第一次慢約 5 s 是預期。Serena 升級或改 `project.yml` 會自動換快取 key；若工具清單怪怪的，刪 `~/.cache/f8-mcp-lazy/*.json` 重來。Hermes 自己有 MCP schema 快取（同樣延遲），不經過這支。相關：[[claude-ui-lag-cold-scan]]、[[hermes-heavy-change-watcher]]。
