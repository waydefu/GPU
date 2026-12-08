# Hermes MCP lazy 修正（2026-12-08）

接續 [`HERMES-D1-20261208.md`](HERMES-D1-20261208.md)。gateway 每次冷啟動都要先等 serena 起來（約 9 s），hybrid2 約 1.3 s。

## 根因

- Hermes 本身支援 `mcp_servers.<name>.lazy: true`：從 schema 快取登記工具，第一次使用時才連線。但開了也沒生效（16:50 啟動時仍是 eager，MCP 探索 10.31 s）。
- `tools/mcp/client.py` 讀 `tools/list` 結果的 `ttl_ms` 提示。mcp 2.3.0 的 `ListToolsResult` 在伺服器沒送提示時預設 `ttl_ms=0`，Hermes 照存，`schema_cache.get_cached_entry` 因此判定每個條目都立刻過期。這與它自己的註解（沒有 TTL 的條目永不過期）相反。
  - 驗證：無提示時 `model_fields_set == {'tools'}`；有 `ttlMs` 時含 `ttl_ms`。

## 修正（本機）

- `client.py`：只有伺服器真的送了提示（欄位在 `model_fields_set` 裡）才記錄。原檔另存 `/root/.config/f8hb/client.py.orig-20261208`。
- `~/.hermes/config.yaml`：serena、hybrid2 加 `lazy: true`，備份 `config.yaml.pre-mcp-lazy-20261208`。
- `mcp_schema_cache.json`：移除兩個條目中的 `ttl_ms: 0`（修正後的程式也會這樣寫）。
- `f8-update` 的 `fix_hermes_local` 會在 Hermes 更新後補回這項修正（`core-src/f8-tools/usr-local-bin/f8-update`，自我測試 44 項 PASS）。

## 結果（17:03 冷啟動）

| 階段 | 16:50 | 17:03 |
|---|---|---|
| MCP 工具探索 | 10.31 s | 0.86 s（2 個 lazy，未啟動行程） |
| 啟動 gateway（桌面版計時） | 39.3 s | 30.2 s |
| 桌面版開到可用 | 46.5 s | 37.5 s |

- 代價：第一次在 Hermes 用到 serena 時多等約 9 s。
- 剩下的時間：gateway 程序啟動到第一行日誌約 10 s；外掛探索到 control socket 約 5.6 s；模型預熱 7.3 s，與 Discord 連線並行；桌面版解析執行環境約 5.4 s。
