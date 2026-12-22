---
repo: waydefu/GPU
base: main
expires: <試跑當天的日期>T23:59+08:00
window: 08:00-24:00
accept_sha256: 3421a247c041f61f6a9b284ef5da70d05ed544447a43d04e06fd5aed9712810c
handoff_after: 1
---
# 白天試跑：把過夜接力的兩支程式登記進 f8-deploy 的工具清單

## 目標

`f8-deploy status` 會比對手機上 `~/.local/bin/` 的 `f8-night-gate`、`f8-night-next` 和倉庫 `core-src/f8-night/` 的同名檔案，兩份不同就看得到。這是真的需要的小改動，同時用來試跑過夜接力（`core-src/f8-night/README.md` 的「白天試跑」）。

## 授權範圍

- 可以：在分支 `night/<本資料夾名>` 上 commit、推送、開 PR；審查核准且 CI 全綠後合併。
- 不可以：部署、刪除、付費、對外發送、改守門與權限設定、碰「步驟」沒列到的檔案。
- 期限就是檔頭的 `expires`。

## 先讀

- `core-src/f8-tools/release.json` 的 `_about` 與 `live-tools` 那一段
- `core-src/f8-tools/README.md` 的「清單」表

## 步驟

每一步都是一個 commit，commit 訊息最後一行寫 `Night-Step: <步驟號碼>`。

這是接力試跑：檔頭的 `handoff_after: 1` 讓第一棒做完步驟 1 就交棒，步驟 2 由下一棒做。

### 步驟 1：登記

- 做什麼：在 `live-tools` 的 `files` 裡加兩項：`"~/.local/bin/f8-night-gate": "core-src/f8-night/f8-night-gate"` 和 `"~/.local/bin/f8-night-next": "core-src/f8-night/f8-night-next"`。其他內容不動。
- 可以改的檔案：`core-src/f8-tools/release.json`
- 完成條件：`python3 -B core-src/f8-tools/test_f8_deploy.py Deploy.test_16_the_real_release_file` 印出 `OK`
- 測試指令：同上
- 誰做：`self`

### 步驟 2：寫進清單

- 做什麼：在「清單」表的最後加一列，第一欄是 `` `../f8-night/f8-night-gate`、`../f8-night/f8-night-next` ``（含反引號），第二欄用一句話寫它們的用途（過夜接力的關卡與判斷下一步的程式，見 `../f8-night/README.md`），並註明它們在 `live-tools` 裡：`f8-deploy` 只回報差異，不會寫入。
- 可以改的檔案：`core-src/f8-tools/README.md`
- 完成條件：`grep -c '^| `../f8-night/f8-night-gate`、`../f8-night/f8-night-next` |' core-src/f8-tools/README.md` 印出 `1`
- 測試指令：`python3 scripts/check-governance.py scan`
- 誰做：`self`

## PR

- 標題：`chore(f8-deploy): list the night relay's two tools under live-tools`
- 工作單編號：`W-<YYYYMMDD>-night-relay-trial`，日期用本資料夾名的前 8 碼
- 內文：照倉庫的 PR 範本；寫明這是過夜接力的白天試跑（#306），貼 `accept.sh` 的輸出。

## 已查過的事

- `live-tools` 的 `direction` 是 `local`：手機上的檔是正本，`f8-deploy` 只回報差異、不寫入（`release.json` 的 `_about`）。
- `release.json` 不是免審的檔案，所以這個 PR 會走審查。

## 還沒決定的事

無。
