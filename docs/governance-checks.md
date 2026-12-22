# 治理檢查與證據保護

這份文件說明現行的 CI 閘門與 GitHub 規則。稽核紀錄：[2026-11-26](../evidence/session/proot/GOVERNANCE-AUDIT-FIX-20261126.md)、[2026-12-01](../evidence/session/governance/GOVERNANCE-AUDIT-20261201.md)。

## 本機先跑

推送前在 PR 分支跑（`syntax` 在改到腳本時一起跑）：

```bash
python3 scripts/check-governance.py scan
GITHUB_EVENT_NAME=push GITHUB_SHA=$(git rev-parse HEAD) COMPARE_BASE=$(git rev-parse origin/main) python3 scripts/check-governance.py freeze
python3 scripts/test-governance.py
python3 scripts/check-governance.py syntax
```

分支要先包含最新的 `origin/main`。本機用 `push` 模式，比對範圍與 CI 相同；CI 的 `pull_request` 模式另外要求 checkout 是以 base 為第一父提交的合併結果。

## CI 閘門

必要檢查是 job `governance`（required status check 名稱，改名前要先改 ruleset）：

| 步驟 | 擋什麼 |
|---|---|
| base 版 `freeze` | 用 base 提交上的檢查程式跑，只改檢查程式的 PR 無法拿自己放寬過的規則放行（改 workflow 的 PR 可以，見最後一段） |
| `HANDOFF.md` 行數 | 超過 150 行 |
| `syntax` | `evidence/` 以外任何 Python 或 shell（含無副檔名、有 shebang）原始碼解析失敗 |
| 回歸測試 | 治理、`zlogs-safe`、Hybrid 2.0、Stage 6 判定器與 ADB 選擇、auto-shard 判定器、部署腳本 |
| `scan` | 現役檔案的敏感內容、`evidence/` 與 `docs/archive/` 以外 Markdown 的失效相對連結、未釘完整 commit SHA 的 Action |
| `freeze` | 見下節 |

2026-11-26 稽核提到的「新腳本硬編 `/root/projects/` 警示」沒有實作；`core-src` 本來就記錄手機路徑，不補做。

同一個檔裡的 job `night-relay` 只跑過夜接力的 `test_f8_night_next.py`（約 3 分鐘），和 `governance` 同時跑，讓 `governance` 離 15 分鐘上限遠一點。它不是必要檢查，但 `f8-ship merge` 會等提交上的每一個檢查，沒過就不合併。

CI 只回報路徑與類別，不印出命中的值。`governance` 不對 `edited`（改標題、說明或目標分支）重跑：同一個提交出現兩個 `governance` 時，`gh pr checks --watch` 只看較晚開始的那個，另一個還在跑就回報完成（2026-12-21，#288）。改目標分支由另一個工作流程 `governance-retarget`（[設定檔](../.github/workflows/governance-retarget.yml)）只重跑 `freeze`；它不是必要檢查，`f8-ship merge` 在下指令那一刻有任何檢查還在跑或失敗就不合併；但用 `--auto` 排進自動合併後，GitHub 只等 `governance`（`night-relay` 失敗也不會擋），所以排進去之後要改目標分支，先取消自動合併。

## `freeze`：這次變更帶進什麼

- PR 比對 checkout 的合併結果（GitHub 的合併提交）與它的第一個父提交，也就是 GitHub 合併時的 base 分支。事件帶的 base SHA 在 base 分支剛前進時會落後（12-09 到 12-21 有紀錄的 9 次假紅燈都是這個），所以只要求它是第一個父提交的祖先；第二個父提交必須是事件的 PR head（`PR_HEAD`），第一個父提交必須在 checkout 抓到的目標分支上（`GITHUB_BASE_REF`），否則失敗：堆疊的 PR 改指 `main` 時，GitHub 若還拿著對舊目標的合併結果，從舊目標比對會漏掉上一層 PR 的改動。推送到 `main` 時，使用事件的前一個 SHA 和實際 checkout 的提交。資料缺失或歷史無法比對時，檢查失敗。
- 已發布的 `evidence/`、`docs/archive/handoffs/`、`docs/r8-*` 與 `docs/r9-*` 檔案採僅新增原則，禁止修改、刪除或改名。已關閉的 Gate A、GL/VK、P2、R8／R9 紀錄與其他登記目錄也拒絕新增檔案。凍結根目錄由[治理程式](../scripts/check-governance.py)的 `CLOSED` 定義。舊紀錄的後續說明寫在 `docs/`。
- 所有目錄的新增內容都會掃描：新檔與 gzip／zstd 內容（看檔頭，不看副檔名）掃全文，修改過的檔案只掃新增行。命中憑證（含 JWT 與 OAuth token 欄位）、私鑰、帶 port 的私有端點或本機 session 路徑就擋下。
- 新增檔案依名稱拒收：`raw-logcat*`、`collect-input.txt`、`x3.maps`、`.env*`、金鑰與憑證檔名、`adbkey`、`hosts.yml`、APK 與壓縮包。依內容拒收（新增或修改）：zip／xz／7z／rar／bzip2、ELF、Git LFS 指標、超過 5 MiB 的檔案。
- `LAN_FIXTURES` 列出的合成測試檔只略過私有端點檢查，憑證檢查照舊。`GEMINI_CONFIG_TOOLS` 列出的現役工具原始碼（`f8-update`、`f8-rules`，只讀 `~/.gemini` 的設定檔）只略過本機會話路徑檢查。新增豁免（或修正掃描誤判）要先單獨合併：base 版檢查還看不到同一個 PR 裡的新規則。
- 掃描只辨識已知格式；裸 IP（沒有 port）、UTF-16、其他編碼與改寫過的秘密抓不到。GitHub secret scanning 與 push protection 另外開著。

## GitHub 端規則

`main` 由 ruleset `Protect main` 保護，沒有任何 bypass actor：

- 禁止刪除與 force-push。
- 必須經由 PR；不要求 approving review（單人倉庫）；未解決的 review thread 會擋合併。
- required status check `governance`（GitHub Actions），而且分支必須包含最新的 `main`。落後時用 `gh pr update-branch <PR>`。
- 只允許 merge commit。倉庫設定同樣關閉 squash、rebase 與 auto-merge；合併後自動刪除分支。

套用前後的 `gh api` 回應與還原指令在 [2026-12-01 稽核](../evidence/session/governance/GOVERNANCE-AUDIT-20261201.md)。Push 觸發的 CI 在 GitHub 接受更新之後才執行，合併前的把關靠 ruleset。PR 仍然可以修改 workflow 本身；審查時要看 `.github/` 與 `scripts/check-governance.py` 的 diff。

## 日誌壓縮

`scripts/zlogs-safe.sh <目錄> <manifest.tsv>` 預設保留來源。它比對來源的檔案身分、時間、大小及雜湊，驗證解壓內容，並在清理之前提交 manifest。失敗會回報並保留來源。若封存已發布但 manifest 提交失敗，後續執行會回報未登記的封存，保留兩份檔案供人工核對。

只對已停止寫入和輪替的來源使用 `--remove-source`。它適用於尚未封存的檔案，並在刪除前再次檢查來源身分。無法確認寫入者已停止時，用預設模式。若需要查看候選清單，可用 `--dry-run`。

## ADB 與 Stable

`run_tiny_pixmap.py` 使用 Termux native ADB 並固定 `-H 127.0.0.1 -P 5038`。可指定 `ADB_SERIAL` 或 `ANDROID_SERIAL`，也可從該 lane 選擇唯一的線上網路裝置。所有裝置操作明確指定 serial，並先確認目標為 `myron`。Stable 鎖檔、server、XFCE session、window manager 和 X1 socket 以執行當下的身分比對。無法確認 Stable 或實驗啟動失敗時停止測試。
