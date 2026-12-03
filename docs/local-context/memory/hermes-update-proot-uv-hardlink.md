---
name: hermes-update-proot-uv-hardlink
description: Hermes v0.22 系更新在 PRoot 會因 uv hardlink EPERM 失敗；修法＝pm/index_config.py 白名單加 UV_LINK_MODE（本機補丁，update 會洗掉）；git 要淺層＋HTTP/1.1；finish-update 的 Node 安裝要跑 30 分鐘以上
metadata:
  node_type: memory
  type: project
  originSessionId: 53a21e3f-bf86-4800-9f83-db97c7f1bf5a
  modified: 2026-10-27T01:05:30.651Z
---

2026-10-27 把 Hermes 從 v0.21.2（5aa17c05）更新到 edfa1c2a（2026.9.24，channel stable，Python 3.11→3.14.9 受管環境）時踩到的坑：

- 本機 Hermes 是 **shallow clone**（6 commit）。不帶 `--depth` 的 fetch 會要 55 萬物件；`hermes update` 內建 300 秒上限必逾時。網路約 50–300 KB/s、一次 `ls-remote` 就 41 秒（有 `gh auth git-credential` helper 時更久）。做法：`git -c credential.helper= -c http.version=HTTP/1.1 fetch --depth=1 origin main`，HTTP/2 會在中途 CANCEL，要重試（第 3 次成功）。中斷的 fetch 會留 `.git/objects/pack/tmp_pack_*`，確認是自己的再刪。
- 新的 pm（`pm/environment.py`）用乾淨環境呼叫 uv，`XDG_CONFIG_HOME` 指到暫存目錄，**`UV_LINK_MODE` 與 `~/.config/uv/uv.toml` 都被忽略**；PRoot 的 hardlink 回 EPERM。修法：`pm/index_config.py` 的 `FORWARDED_UV_SETTINGS` 加 `"UV_LINK_MODE"`，再 `UV_LINK_MODE=copy hermes pm repair` → 成功。備份 `~/.hermes/index_config.py.pre-linkmode-20261027`。**這是上游檔案的本機補丁，下次 `hermes update`（git reset）會洗掉，需重補。** 我另外寫的 `~/.config/uv/uv.toml`（link-mode=copy）對 Hermes 沒用，只對一般 uv 有效。
- 修好後每個 `hermes` 指令仍會先跑 `source_completion.py --finish-update --desktop`（Node workspace 安裝，持有 `.git/hermes-update.lock`），其他子指令排隊等它。實際花了約 1 小時 45 分（大半是 pm worker 的多執行緒下載，不是卡住）；別用 60–100 秒超時去等，要看 `/proc/<pid>/task/*` 的 hermes-download 執行緒與 `~/.hermes/cache/partials/` 判斷是否在動。
- 別用 `pkill -f <hermes 路徑>`：會比對到自己的 shell（exit 144），也違反本專案不用 broad pkill 的規則；用 `/proc` 找精確 pid 再 kill。
- Ponytail：Claude 端 ponytail@ponytail 5.3.2＋context7 MCP、Hermes 端 `~/.hermes/plugins/ponytail`（09c434a，已 enable）都已裝，設定在 `~/.config/ponytail/config.json`（lite，兩邊共用）。Hermes 端 clone 第一次被自動模式分類器擋，使用者在聊天明確授權後才做。另裝三個通用技能 merge-reconciler／plan／session-librarian（來自 Windows 備份，`/plan` 斜線指令在此版不可用，要 `/skill plan`）。
- **「pm repair 成功」≠ 環境完整（2026-10-27 03:48 實際踩到）**：前面失敗的 uv 安裝留下殘缺快取，後來的 sync 照單全收，11 個套件（uvicorn、fastapi、starlette、httptools、jsonschema-specifications、fire、markdown、ptyprocess、snowballstemmer、tqdm、fetch-use）各缺 `__init__.py`，結果 `hermes --version` 正常、但 gateway 啟動即 `module 'uvicorn' has no attribute 'Config'` 退出，桌面版報 `Gateway inaccessible (runtime_exited)`。驗證法：逐個 `*.dist-info/RECORD` 比對檔案是否存在（缺檔數必為 0）。修法：`uv pip install --reinstall --no-deps --link-mode copy --python <活的 venv>/bin/python <套件==版本…>`（活的 venv＝`~/.hermes/installs/*/environments/*/venv` 中 mtime 最新、`source_completion.py` 用的那個）。驗收要用「gateway 真的起來」（`gateway.log` 出現 cron/kanban 啟動），不能只看 `--version`／`plugins list`。
- 更新到 0.22 後 gateway 新增「同一個 Discord token 只能給一個 profile」的檢查：default／luna／muse 三個 profile 的 `.env` 都有 `DISCORD_BOT_TOKEN`，luna、muse 被 parked，桌面若以它們為目標會報 `profile_parked`。使用者選了「只留 default」：已從 luna／muse 的 `.env` 移除該行（原檔備份 `~/.hermes/backups/env-before-discord-removal-20261027/`）。
- 桌面版另有自己的 `~/.config/Hermes/active-profile.json`（不是 `~/.hermes/active_profile`），原本記 `luna`，2026-10-27 依使用者要求改成 `default`。命令列的 `~/.hermes/active_profile` 不存在＝default。
- default 模型 2026-10-27 改為 `gpt-6.1-sol-900k`、`delegation` 為 `gpt-6-luna-900k`（皆 openai-codex，用 `hermes config set`，備份 `~/.hermes/backups/config.yaml.pre-model-20261027`）。`gpt-6.1-sol` 一開始不在 openai-codex 清單，使用者重整帳號後才有；查清單看 `~/.hermes/provider_models_cache.json`。`delegate_task` 在 `hermes chat -Q`／CLI 預設不可用，驗證子代理改用 `tools/delegate_tool_config.py::_resolve_delegation_credentials`。
- 這台 `hermes gateway restart` 會停掉 gateway 而不拉起：用 `setsid hermes --profile default gateway run --quiet >/dev/null 2>&1 </dev/null &`。

**Why:** 下次更新 Hermes 會再撞同一串問題，且每一關都耗 10+ 分鐘。
**How to apply:** 更新前先 `hermes update --plan`；先手動淺層 fetch；update 後若報 hardlink 就檢查 index_config.py 補丁還在不在。見 [[perf-baseline-20261027]]。
