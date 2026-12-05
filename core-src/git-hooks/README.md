# f8-prepush-scan

git `pre-push` 掃描器：推送前檢查「這次會新增到遠端的 commit」裡新增或修改的 blob，擋住公開後收不回的外洩。只用確定性規則，不含 LLM 審查。

- 安裝（每個 repo 自行決定）：`ln -s <本檔目錄>/f8-prepush-scan .git/hooks/pre-push`；手動或 CI：`f8-prepush-scan --scan-range A..B`。
- 退出碼：0 乾淨；1 命中，stderr 每筆一行 `規則 commit短碼 路徑 [line N]`，不印命中內容；2 任何非預期狀況（git 失敗、stdin 無法解析、允許清單格式錯），一律擋下。
- 規則：`FORBIDDEN_NAME` 檔名為 `raw-logcat.txt`／`collect-input.txt`／`x3.maps`；`TOO_LARGE` blob 大於 1 MiB；`SECRET` PEM 私鑰標頭、GitHub／Anthropic／OpenAI／AWS／Google／Slack 金鑰樣式。二進位檔（前 8000 bytes 含 NUL）只套前兩條。
- 範圍：遠端 sha 全零（新分支）用 `rev-list <local> --not --remotes=<remote>`，否則 `<remote>..<local>`；刪分支略過。每個 commit 都看，所以先加金鑰再刪掉仍會被擋。merge 只看與每個 parent 都不同的路徑（`diff-tree -c`）。
- 允許清單 `.f8-prepush-allow`：每列 `<TOO_LARGE|SECRET> <路徑 glob>`（`fnmatch`，`*` 可跨 `/`），`#` 為註解；`FORBIDDEN_NAME` 列被忽略。讀的是**被推送的 tip commit 裡的版本**，不是工作區：豁免本身會跟著公開、可審查，也不會被未 commit 的本機檔悄悄放行。風險：推送者可在同一次推送裡加豁免來放行自己。

已知限制：`git push --no-verify`、改 `core.hooksPath` 或刪 hook、直接用 GitHub API／網頁上傳都會繞過；樣式只抓常見格式，抓不到通用密碼或自訂 token；遠端 sha 本機沒有（別人推過、要 force push）時 git 失敗→退出 2；檔名規則看 basename，`.gz`／`.zst` 等變體不擋。
