# f8-prepush-scan

git `pre-push` 掃描器：推送前檢查「這次會新增到遠端的物件」裡新增或修改的 blob，擋住公開後收不回的外洩。只用確定性規則，不含 LLM 審查。

- 安裝（每個 repo 自行決定）：`ln -s <本檔目錄>/f8-prepush-scan .git/hooks/pre-push`；手動或 CI：`f8-prepush-scan --scan-range A..B`。
- 退出碼：0 乾淨；1 命中，stderr 每筆一行 `規則 物件短碼 路徑 [line N]`，不印命中內容，路徑本身符合 SECRET 時印 `<redacted path>`；2 任何非預期狀況（git 或 `cat-file` 失敗／截斷、stdin 無法解析、允許清單格式錯、無法掃描的物件型別），一律擋下。git 子行程一律帶 `GIT_NO_REPLACE_OBJECTS=1`。
- 規則：`FORBIDDEN_NAME` 檔名為 `raw-logcat.txt`／`collect-input.txt`／`x3.maps`；`TOO_LARGE` blob 大於 1 MiB；`SECRET` PEM／PGP 私鑰標頭、GitHub／Anthropic／OpenAI／AWS／Google／Slack 金鑰樣式（前後界定只排除英數，`_` 前綴照樣命中），也套用在路徑名。**所有 blob 都做內容掃描**，含大檔與二進位：含 NUL 或 UTF-16 BOM 的檔同時掃「去掉 NUL」、`utf-16-le`、`utf-16-be` 三份，任一命中即報；行號只以 `\n` 計。
- 範圍：commit（含指向 commit 的 tag）在遠端 sha 全零時掃 `<local>` 扣掉 `refs/remotes/<remote>/` 下歸屬無歧義的 ref（有另一個 remote 名與它前綴重疊，如 `a` 與 `a/b`，該 ref 就不拿來排除，寧可多掃），否則 `<remote>..<local>`；每個 commit 都看，先加金鑰再刪掉仍會被擋；merge 看與每個 parent 都不同的路徑（`diff-tree -c`）。tag 指向 tree 時掃整棵 tree，指向 blob 時掃該 blob；刪 ref 略過。
- 允許清單 `.f8-prepush-allow`：每列 `<TOO_LARGE|SECRET> <路徑 glob>`（`fnmatch`，`*` 可跨 `/`），`#` 為註解；`FORBIDDEN_NAME` 列被忽略；`TOO_LARGE` 只豁免大小，大檔仍掃金鑰。讀的是**被推送的 tip 裡的版本**，不是工作區：豁免本身會跟著公開、可審查，也不會被未 commit 的本機檔悄悄放行。風險：推送者可在同一次推送裡加豁免來放行自己。

已知限制：`git push --no-verify`、改 `core.hooksPath` 或刪 hook、直接用 GitHub API／網頁上傳都會繞過；樣式只抓常見格式，抓不到通用密碼、自訂 token、編碼或壓縮過的內容；commit 訊息與 annotated tag 訊息不掃；遠端分支已被刪除但本機追蹤 ref 過期時，新分支會把該 ref 的 commit 誤當成已公開而少掃；遠端 sha 本機沒有（別人推過、要 force push）時 git 失敗→退出 2；檔名規則看 basename，`.gz`／`.zst` 等變體不擋；大檔記憶體用量約為 blob 大小數倍，數百 MB 的 blob 可能耗盡記憶體（掃描失敗時推送仍被擋）；去掉 NUL 可能在二進位檔拼出假陽性；路徑脫敏只看完整路徑是否符合樣式。
