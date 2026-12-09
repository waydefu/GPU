# f8-prepush-scan

git `pre-push` 掃描器：推送前檢查「這次會新增到遠端的物件」裡新增或修改的 blob，擋住公開後收不回的外洩。只用確定性規則，不含 LLM 審查。

- 安裝（每個 repo 自行決定）：`ln -s <本檔目錄>/f8-prepush-scan .git/hooks/pre-push`；手動或 CI：`f8-prepush-scan --scan-range A..B`。
- 退出碼：0 乾淨；1 命中，stderr 每筆一行 `規則 物件短碼 路徑 [line N]`，不印命中內容，路徑本身符合 SECRET 時印 `<redacted path>`；2 任何非預期狀況（git 或 `cat-file` 失敗／截斷、stdin 無法解析、允許清單格式錯、無法掃描的物件型別），一律擋下。git 子行程一律帶 `GIT_NO_REPLACE_OBJECTS=1`。
- 規則：`FORBIDDEN_NAME` 檔名為 `raw-logcat.txt`／`collect-input.txt`／`x3.maps`；`TOO_LARGE` blob 大於 1 MiB；`SECRET` PEM／PGP 私鑰標頭、GitHub／Anthropic／OpenAI／AWS／Google／Slack 金鑰樣式（前後界定只排除英數，`_` 前綴照樣命中），也套用在路徑名。**所有 blob 都做內容掃描**，含大檔與二進位：含 NUL 或 UTF-16 BOM 的檔同時掃「去掉 NUL」、`utf-16-le`、`utf-16-be` 三份，任一命中即報；行號只以 `\n` 計。
- 範圍：commit（含指向 commit 的 tag）在遠端 sha 全零時掃 `<local>` 扣掉 `refs/remotes/<remote>/` 下歸屬無歧義的 ref（有另一個 remote 名與它前綴重疊，如 `a` 與 `a/b`，該 ref 就不拿來排除，寧可多掃），否則 `<remote>..<local>`；每個 commit 都看，先加金鑰再刪掉仍會被擋；merge 看與每個 parent 都不同的路徑（`diff-tree -c`）。tag 指向 tree 時掃整棵 tree，指向 blob 時掃該 blob；刪 ref 略過。
- 允許清單 `.f8-prepush-allow`：每列 `<TOO_LARGE|SECRET> <路徑 glob>`（`fnmatch`，`*` 可跨 `/`），`#` 為註解；`FORBIDDEN_NAME` 列被忽略；`TOO_LARGE` 只豁免大小，大檔仍掃金鑰。讀的是**被推送的 tip 裡的版本**，不是工作區：豁免本身會跟著公開、可審查，也不會被未 commit 的本機檔悄悄放行。風險：推送者可在同一次推送裡加豁免來放行自己。

已知限制：`git push --no-verify`、改 `core.hooksPath` 或刪 hook、直接用 GitHub API／網頁上傳都會繞過；樣式只抓常見格式，抓不到通用密碼、自訂 token、編碼或壓縮過的內容；commit 訊息與 annotated tag 訊息不掃；遠端分支已被刪除但本機追蹤 ref 過期時，新分支會把該 ref 的 commit 誤當成已公開而少掃；遠端 sha 本機沒有（別人推過、要 force push）時 git 失敗→退出 2；檔名規則看 basename，`.gz`／`.zst` 等變體不擋；大檔記憶體用量約為 blob 大小數倍，數百 MB 的 blob 可能耗盡記憶體（掃描失敗時推送仍被擋）；去掉 NUL 可能在二進位檔拼出假陽性；路徑脫敏只看完整路徑是否符合樣式。

# f8-ship

代理 git 發佈的唯一確定性出口（Phase 1：不含背景審查、SubagentStop、ledger 阻擋）。只用 Python 3 標準庫，掃描重用同目錄的 `f8-prepush-scan`；尚未安裝到任何現役路徑。

- 子命令：`push [-u] [--tags] [--delete] [<remote> [<refspec>...]]`、`pr [gh pr create 參數...]`（先 push 目前分支再原樣交給 `gh pr create`）、`merge <number> [--merge|--squash|--rebase] [--delete-branch] [--auto]`、`classify [A..B]`。
- 退出碼：0 成功；2 用法／環境（非 git repo、`.f8-ship.json` 格式錯、找不到掃描器）；3 政策拒絕（`f8-ship: refused: `）；4 repo 檢查失敗；5 外洩掃描擋下（掃描器任何非零都擋）；6 PR 不可合併（`f8-ship: not mergeable: `）；其餘為 git／gh 退出碼原樣傳回。
- push 拒絕：`-f`／`--force`／`--force-with-lease`／`--force-if-includes`／`--mirror`／`--all`／`--prune`／`--no-verify`、`+` 開頭 refspec、未列出的選項；refspec 不自己解析：先跑 `git push --dry-run --porcelain`，由 git 展開成完整的目的 ref（`:`、`@`、`heads/main` 等寫法都涵蓋），再逐筆判斷。目的為 `main`、`master`、`refs/remotes/<remote>/HEAD` 或 `git ls-remote --symref <remote> HEAD` 指向的分支，一律拒絕（含已是最新與 `--delete`）；例外：遠端還沒有任何分支（全新 repo，`git ls-remote --heads` 為空）時，建立預設分支的第一次推送放行，照樣跑 repo 檢查與外洩掃描；預演顯示強制更新（`+`）也拒絕，會被拒的（`!`）直接停。順序：政策 → `<toplevel>/.f8-ship.json` 的 `check`（`bash -c`，非零→4）→ 外洩掃描（pre-push 模式，每筆更新都掃，tag 也算）→ 以掃過的 sha 寫明 `<sha>:<ref>` 推送，掃描後分支再移動也推不出沒掃過的 commit。`-u` 在推送成功後設定目前分支的 upstream。
- merge：要求 PR 為 OPEN、非 draft、所有 check 已完成且成功；check 清單為空時拒絕（CI 可能還沒登記），基底分支沒有 `.github/workflows/` 時視為沒有 CI，空清單可合併；有 workflow 但不在 PR 上跑的 repo，要在**基底分支**的 `.f8-ship.json` 設 `"allow_no_checks": true`（PR 自己帶的設定不算）；抓 `refs/pull/<n>/head` 必須等於 `headRefOid`（否則 head moved）；掃 `merge-base..head`；拒絕 `--admin`；`gh pr merge` 帶 `--match-head-commit`。
- merge `--auto`：改用 GraphQL 讀 head commit 的 check 與 `isRequired`（head 不符→head moved）。已有失敗的 check→拒絕；全部通過→直接合併（不排隊）；其餘未完成的 check 必須全是基底分支規定必過的，GitHub 才會等它們，這時帶 `--auto` 交給 GitHub 自動合併（掃描、分類、ledger 照舊，ledger 記 `"auto": true`）；有未完成但非必過的 check→拒絕（GitHub 不會等）。剛開 PR 時 check 可能還沒登記，最多等 `F8_SHIP_REGISTER_WAIT` 秒（預設 60，每 `F8_SHIP_REGISTER_POLL` 秒查一次）；超過 100 個 check 拒絕（請不加 `--auto`）；GraphQL 回錯誤時退出碼 2。repo 要開 Allow auto-merge 並在分支保護規定 check。限制：自動合併排隊後，有寫入權的人再推 commit，GitHub 不會取消排隊；用 `f8-ship push` 推的仍會掃描，但 ledger 記的是排隊當下的 `head_sha`。
- 審查分類：路徑為 `.md`（非 CLAUDE／AGENTS／GEMINI／SOUL／SKILL.md），或在 `evidence` 目錄下且副檔名屬資料類（md txt json jsonl tsv csv log png jpg jpeg zst gz xz），且路徑任一層都不是 `.claude`／`.github`／`.codex`／`.gemini`／`skills`／`hooks`，才免審；其他路徑都要審。需審時先開好 ledger（開不了→2，不合併），合併成功後追加一行 `status: "pending"` 並提示派 `f8-reviewer`；免審不寫 ledger。
- 環境變數：`F8_SHIP_SCAN`（預設同目錄 `f8-prepush-scan`，否則 PATH）、`F8_SHIP_GH`（預設 `gh`）、`F8_SHIP_REGISTER_WAIT`（`--auto` 等 check 登記的秒數，預設 60）、`F8_SHIP_LEDGER`（預設 `~/.local/state/f8-ship/ledger.jsonl`，父目錄 0700）。
- 測試：`python3 -B test_f8_ship.py`（假 gh、本機 bare remote、假金鑰於執行時組合）。
