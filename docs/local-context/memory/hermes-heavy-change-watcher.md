---
name: hermes-heavy-change-watcher
description: Hermes 重在啟動：firebase MCP（48 個工具、232 MB）每次都啟動、serena 啟動時漏出多份；change watcher 穩態只讓 tracer 用 0.05 核（0.45 是啟動期誤讀）
metadata:
  type: project
---

2026-11-30 實測（Hermes 桌面剛開、閒置）：
- Hermes 自己那條 tracer（`f8-shard hermes-desktop-f8`，`--kill-on-exit`）**0.45 核**，Hermes 各程序本身幾乎 0（gateway 0.06）。
- 元兇：gateway 的 `hermes-change-watcher` 執行緒（`tui_gateway/change_watcher.py` `_ensure_skin_watcher`，`time.sleep(0.5)` 迴圈）約 500 次/s 的 `newfstatat`。`_CHANGE_WATCHES`：sessions／groups 每 0.5 s、cron／bot_relay 每 1 s、skills／pairing／projects／platforms／pet 每 2 s。skills 簽章（`agent/skill_commands.py` `_skill_dirs_signature`，只有 `/root/.hermes/skills` 一個 root）實測一次 20 ms。沒有環境變數可調輪詢間隔。
- 桌面與 gateway 共用這條 tracer，所以 Hermes 介面也會被拖慢（推論，未做 A/B）。
- 記憶體：桌面 Electron＋gateway 約 1.0 GB；MCP：firebase 232 MB／5.1 s 就緒（寫死 `--dir /root/projects/clinic`）、serena 103 MB／4.6 s（`--project-from-cwd` 從 /root 找不到專案；開著時曾同時有 3 份）、hybrid2 24 MB。
- 磁碟 `~/.hermes` 5.9 GB（tools 2.0G、cache 1.2G、profiles 580M、checkpoints 420M、state.db 296M）；`logs/mcp-stderr.log` 16 MB。

**Why:** 使用者 11-30 說 Hermes「程式好像很重」，這是量到的原因。
**How to apply:** 已做（11-30）：firebase 全關、luna／muse 的 serena 關，default 只留 serena＋hybrid2；19:20 複查 default serena 一份在跑（`--context codex`）。change watcher 輪詢不改（穩態只 0.05 核）。`hermes update` 若覆寫 config 要重套。量 Hermes 閒置成本看它的 tracer CPU，不要只看 Hermes 程序本身。相關：[[claude-ui-lag-cold-scan]]、[[hermes-update-proot-uv-hardlink]]。

**更正（同日 18:45）**：拉長量測後，穩定閒置時 Hermes tracer 只有 **0.05 核**、gateway 0.05 核、watcher 約 520 次喚醒/s。先前的 0.45 核是 Hermes 剛啟動（MCP 初始化）那 15 s 的數字，**誤判為常駐**。輪詢補丁只省約 0.05–0.08 核，又會被 `hermes update` 蓋掉，已決定不做。
- firebase MCP 註冊 **48 個工具**（總共 79 個），每次對話都把它們的 schema 送給模型。**已關閉**：`~/.hermes/config.yaml` `mcp_servers.firebase.enabled: false`（備份 `config.yaml.pre-firebase-off-20261130`），Hermes 重開才生效。
- serena 開 Hermes 後有 3 份，都是 gateway 的子程序、相隔約 10 s 啟動，log 只記到 1 次註冊；疑似啟動期探測漏掉沒關（每份約 100 MB），原因未查明。
- **多份 serena 的原因**：gateway 會替每個 profile（default、luna、muse）各起一組 MCP；luna／muse 自己的 config 也開著 firebase＋serena。使用者只用 default → luna／muse 的 firebase、serena 都關（`profiles/*/config.yaml`，備份 `.pre-firebase-off-20261130`；注意 serena 區塊原本就有 `enabled: true`，要改那行，不能另插一行，YAML 重複鍵取後者）。
- **最終（18:54 重開後）**：MCP 只剩 default 的 serena＋hybrid2（31 個工具，就緒 18:53:55→18:54:00 約 5 s）；Hermes 全部程序 RSS 568 MB＋swap 129 MB ≈ **0.7 GB**，只關 default firebase 時是 1.7 GB（3 serena＋2 firebase）。
