# f8-prepush-scan

git `pre-push` 掃描器：推送前檢查「這次會新增到遠端的物件」裡新增或修改的 blob，擋住公開後收不回的外洩。只用確定性規則，不含 LLM 審查。

- 安裝：全機一次裝好用 `install-global-hooks.sh`（見下方「全域 hook」）；只裝單一 repo 用 `ln -s <本檔目錄>/f8-prepush-scan .git/hooks/pre-push`；手動或 CI：`f8-prepush-scan --scan-range A..B`。
- 退出碼：0 乾淨；1 命中，stderr 每筆一行 `規則 物件短碼 路徑 [line N]`，不印命中內容，路徑本身符合 SECRET 時印 `<redacted path>`；2 任何非預期狀況（git 或 `cat-file` 失敗／截斷、stdin 無法解析、允許清單格式錯、無法掃描的物件型別），一律擋下。git 子行程一律帶 `GIT_NO_REPLACE_OBJECTS=1`。
- 規則：`FORBIDDEN_NAME` 檔名為 `raw-logcat.txt`／`collect-input.txt`／`x3.maps`；`TOO_LARGE` blob 大於 1 MiB；`SECRET` PEM／PGP 私鑰標頭、PuTTY 私鑰檔（`.ppk` 首行）、GitHub／Anthropic／OpenAI／AWS／Google API key／Slack 金鑰，以及 2026-12-09 補上的 Google OAuth client secret（`GOCSPX-`）、Google access token（`ya29.`）、Google refresh token（`1//0`）、JWT（三段 base64url，前兩段 `eyJ` 開頭）、Hugging Face（`hf_`）、npm（`npm_`）、Stripe live key（`sk_live_`／`rk_live_`）樣式，以及 2026-12-14 依 gitleaks `config/gitleaks.toml` 補上的 SendGrid（`SG.`）、Shopify（`shpat_`／`shpca_`／`shppa_`／`shpss_`）、DigitalOcean（`dop_v1_`／`doo_v1_`／`dor_v1_`）、Databricks（`dapi`）、Terraform Cloud（`.atlasv1.`）、Grafana（`glc_`／`glsa_`／舊式 `eyJrIjoi`）、Postman（`PMAK-`）、Pulumi（`pul-`）、Sentry（`sntryu_`／`sntrys_`）、Telegram bot token（`數字:A` 加 34 字元，前後界定另含 `_`）、Azure AD client secret（`?Q~`，前後界定照 gitleaks 的分隔字元集，含反斜線，所以跳脫過的 JSON 字串 `\"…\"` 也命中，`;` 結尾不命中；反斜線是 #213 合併後審查發現漏掉、12-14 補上）、PyPI（`pypi-AgEIcHlwaS5vcmc`）（各有長度下限；前後界定只排除英數，`_` 前綴照樣命中；樣式內有界重複不超過 200），也套用在路徑名。**所有 blob 都做內容掃描**，含大檔與二進位：含 NUL 或 UTF-16 BOM 的檔同時掃「去掉 NUL」、`utf-16-le`、`utf-16-be` 三份，任一命中即報；行號只以 `\n` 計。
- 範圍：commit（含指向 commit 的 tag）在遠端 sha 非零時掃 `<remote>..<local>`。遠端 sha 全零（新 ref）時，向**這次推送的目的地**問它有什麼：`git ls-remote <hook 第二個參數，即 push URL>`（`GIT_TERMINAL_PROMPT=0`、stdin 關閉、獨立 session，不會跳出帳密提示；逾時 `F8_PREPUSH_LSREMOTE_TIMEOUT` 秒，預設 20，逾時連同 ssh／remote helper 整組殺掉；值不是正數→退出 2），掃 `<local>` 扣掉「目的地公告、且本機物件庫有的 commit」能到達的部分；公告了但本機沒有的 sha 略過。ls-remote 失敗或逾時（stderr 印一行 `note: cannot list the destination's refs`，不印 URL）或目的地什麼都沒公告時一律不扣，掃 `<local>` 的整段歷史。
  - 2026-12-09 變更：以前新 ref 扣掉的是 `refs/remotes/<remote>/*`。那些 ref 來自 fetch URL 與上次 fetch 當時的遠端，跟這次推到哪裡無關：另設 push URL（`remote set-url --push`）或把 remote 換成別的 repo 後，私有 repo 的歷史會被當成已公開而不掃，金鑰可推進新 repo（已重現）。現在不再用追蹤 ref 排除。
  - 代價：每次推送新 ref 多一次 ls-remote 往返（同一次推送只問一次；實測推到本機 bare repo 中位數多約 12 ms，經網路約多一次連線往返）；第一次推到空 repo 會掃整段歷史，歷史長的 repo 會比較慢，含舊金鑰的歷史會被擋。
  - 其餘：每個 commit 都看，先加金鑰再刪掉仍會被擋；merge 看與每個 parent 都不同的路徑（`diff-tree -c`）。tag 指向 tree 時掃整棵 tree，指向 blob 時掃該 blob；刪 ref 略過。
- 允許清單 `.f8-prepush-allow`：每列 `<TOO_LARGE|SECRET> <路徑 glob>`（`fnmatch`，`*` 可跨 `/`），`#` 為註解；`FORBIDDEN_NAME` 列被忽略；`TOO_LARGE` 只豁免大小，大檔仍掃金鑰。讀的是**被推送的 tip 裡的版本**，不是工作區：豁免本身會跟著公開、可審查，也不會被未 commit 的本機檔悄悄放行。風險：推送者可在同一次推送裡加豁免來放行自己。

已知限制：`git push --no-verify`、改 `core.hooksPath` 或刪 hook、直接用 GitHub API／網頁上傳都會繞過（2026-12-14 起，代理直接下這幾種指令、設 `F8_SHIP_SCAN`、或改寫已安裝的 `f8-ship`／`f8-prepush-scan`／hook，會被 redline 規則 18 `scan-off` 擋下；使用者自己的終端機、腳本檔裡的指令不在此限，重現結果與仍未關閉的路徑見 `core-src/claude-hooks/README.md` 的 Known limits）；樣式只抓常見格式，抓不到通用密碼、自訂 token、編碼或壓縮過的內容；commit 訊息與 annotated tag 訊息不掃；新 ref 的排除以目的地當下公告的 ref 為準（含 GitHub 的 `refs/pull/*`），目的地 repo 本身若已含外洩內容，這些 commit 不會再被掃；`url.<base>.insteadOf` 會再套用一次在 ls-remote 的 URL 上，鏈式改寫的設定可能讓它問到別的 repo；`f8-ship` 傳給掃描器的是 fetch URL（`git remote get-url`），另設 push URL 時它那一層的排除依據是 fetch 端，實際推送時全域 hook 會用真正的 push URL 再掃一次；遠端 sha 本機沒有（別人推過、要 force push）時 git 失敗→退出 2；檔名規則看 basename，`.gz`／`.zst` 等變體不擋；大檔記憶體用量約為 blob 大小數倍，數百 MB 的 blob 可能耗盡記憶體（掃描失敗時推送仍被擋）；去掉 NUL 可能在二進位檔拼出假陽性；路徑脫敏只看完整路徑是否符合樣式。2026-12-09 新樣式套到 `/root/projects` 下 32 個 repo 的 HEAD：只有 clinic 一處測試檔的假 `ya29.` token 命中（日後改到該檔會被擋，需要時在 `.f8-prepush-allow` 加 `SECRET <glob>`）。2026-12-14 新樣式（只套新增的 15 條）掃 `/root/projects` 下 37 個 repo 的 HEAD（直接在底下的 20 個含 clinic，加上 `nyxel-wt/` 6 個與 `GPU加速/src/` 11 個；共 38,531 個不超過 1 MiB 的 blob）：零命中；同一支腳本對含全部假 token 的對照 repo 15 條全中、近似值零命中。所以 Telegram 不照 gitleaks 要求附近出現 `telegr` 關鍵字，只用前後界定；代價是設定檔、文件裡任何 `數字:A` 加 34 個 base64url 字元的字串都會被擋。和 gitleaks 的差異：Grafana `glc_`／`eyJrIjoi` 拿掉 400 的長度上限（更長的也算），讓樣式內有界重複維持不超過 200；Sentry 不收 gitleaks 靠關鍵字判斷的 64 位 hex `sentry-access-token`（沒有上下文的掃描器會誤擋所有 sha256）。

測試：`python3 -B test_f8_prepush_scan.py`（本機 bare repo 當遠端，`RealPush` 經 `core.hooksPath` 跑真的 `git push`）；`F8_PREPUSH_SCAN_UNDER_TEST=<檔案>` 可把整套測試指向另一份掃描器做紅色對照。

# f8-ship

代理 git 發佈的唯一確定性出口（含 #99 第二階段：背景審查帳本與阻擋）。只用 Python 3 標準庫，掃描重用同目錄的 `f8-prepush-scan`；尚未安裝到任何現役路徑。

- 子命令：`push [-u] [--tags] [--delete] [<remote> [<refspec>...]]`、`pr [gh pr create 參數...]`（先 push 目前分支再原樣交給 `gh pr create`）、`review-request [<number>]`、`merge <number> [--merge|--squash|--rebase] [--delete-branch] [--auto]`、`revert <number> [--by <pr>]`、`owed [--all]`、`review [<sha>]`、`classify [A..B]`。
- 退出碼：0 成功；2 用法／環境（非 git repo、`.f8-ship.json` 格式錯、找不到掃描器）；3 政策拒絕（`f8-ship: refused: `）；4 repo 檢查失敗；5 外洩掃描擋下（掃描器任何非零都擋）；6 PR 不可合併（`f8-ship: not mergeable: `）；7 帳本還欠審查（`f8-ship: review owed`），或這個 PR 的合併前審查還沒核准／被 BLOCK；其餘為 git／gh 退出碼原樣傳回。
- push 拒絕：`-f`／`--force`／`--force-with-lease`／`--force-if-includes`／`--mirror`／`--all`／`--prune`／`--no-verify`、`+` 開頭 refspec、未列出的選項；refspec 不自己解析：先跑 `git push --dry-run --porcelain`，由 git 展開成完整的目的 ref（`:`、`@`、`heads/main` 等寫法都涵蓋），再逐筆判斷。目的為 `main`、`master`、`refs/remotes/<remote>/HEAD` 或 `git ls-remote --symref <remote> HEAD` 指向的分支，一律拒絕（含已是最新與 `--delete`）；例外：遠端還沒有任何分支（全新 repo，`git ls-remote --heads` 為空）時，建立預設分支的第一次推送放行，照樣跑 repo 檢查與外洩掃描；預演顯示強制更新（`+`）也拒絕，會被拒的（`!`）直接停。順序：政策 → `<toplevel>/.f8-ship.json` 的 `check`（`bash -c`，非零→4）→ 外洩掃描（pre-push 模式，每筆更新都掃，tag 也算）→ 以掃過的 sha 寫明 `<sha>:<ref>` 推送，掃描後分支再移動也推不出沒掃過的 commit。`-u` 在推送成功後設定目前分支的 upstream。
- merge：要求 PR 為 OPEN、非 draft、所有 check 已完成且成功；check 清單為空時拒絕（CI 可能還沒登記），基底分支沒有 `.github/workflows/` 時視為沒有 CI，空清單可合併；有 workflow 但不在 PR 上跑的 repo，要在**基底分支**的 `.f8-ship.json` 設 `"allow_no_checks": true`（PR 自己帶的設定不算）；抓 `refs/pull/<n>/head` 必須等於 `headRefOid`（否則 head moved）；需審的 PR 先看合併前審查（見下方「合併前審查」），在讀 check 之前就決定，所以 CI 還在跑時也會先說缺審查；掃 `merge-base..head`；拒絕 `--admin`；`gh pr merge` 帶 `--match-head-commit`。
- merge 之後的「待部署」：合併進預設分支後，拿這個 PR 的檔案清單比對 PR 頭那一版 `core-src/f8-tools/release.json` 的 `src` 樣式（agent-skills 以 origin 的 repo 名辨認，要審的檔案才算），有命中就在 `~/.local/state/f8-deploy/owed.jsonl`（`F8_DEPLOY_STATE_DIR` 可改）追加一行 `{ts, repo, merge_sha, artefacts}`（讀不到 merge commit 時 `merge_sha` 為 null，由 f8-deploy 以之後第一次抓到的 origin/main 判斷），在合併那一行之後印 `f8-ship: deploy owed for … (f8-deploy status)`。這一步做不到時只在 stderr 說一聲，合併結果與退出碼不變。`--auto` 排隊時還沒合併，不記；之後由 `f8-deploy status --fetch` 從 origin/main 看出來。
- merge `--auto`：改用 GraphQL 讀 head commit 的 check 與 `isRequired`（head 不符→head moved）。已有失敗的 check→拒絕；全部通過→直接合併（不排隊）；其餘未完成的 check 必須全是基底分支規定必過的，GitHub 才會等它們，這時帶 `--auto` 交給 GitHub 自動合併（只限免審的 PR；需審的 PR 這時退出 6，`f8-ship: a PR that needs review is not queued with --auto`，等 check 通過再執行一次 `f8-ship merge`。原因：GitHub 只在**開啟**自動合併時比對 `--match-head-commit`，真正合併時不再比，排隊期間再推的 commit 會沒審就合併）；有未完成但非必過的 check→拒絕（GitHub 不會等）。剛開 PR 時 check 可能還沒登記，最多等 `F8_SHIP_REGISTER_WAIT` 秒（預設 60，每 `F8_SHIP_REGISTER_POLL` 秒查一次）；超過 100 個 check 拒絕（請不加 `--auto`）；GraphQL 回錯誤時退出碼 2。repo 要開 Allow auto-merge 並在分支保護規定 check。限制：自動合併排隊後，有寫入權的人再推 commit，GitHub 不會取消排隊；用 `f8-ship push` 推的仍會掃描。現在只有免審的 PR 會排隊，它們不寫帳本，所以排隊期間換掉的 head 不影響帳本；2026-12-15 以前由舊流程排隊的需審 PR，帳本記的是排隊當下的 `head_sha`。
- 審查分類：路徑為 `.md`（非 CLAUDE／AGENTS／GEMINI／SOUL／SKILL／VISION／WORKTREE-MAP.md），或在 `evidence` 目錄下且副檔名屬資料類（md txt json jsonl tsv csv log png jpg jpeg zst gz xz），且路徑任一層都不是 `.claude`／`.github`／`.codex`／`.gemini`／`skills`／`hooks`，所在目錄任一層也都不是 `agents`／`claude-agents`／`commands`／`prompts`／`output-styles`／`rules`／`local-context`（給代理的指令），才免審；其他路徑都要審。需審的 PR 要先有合併前的 APPROVE 才合併（見下）；合併前先開好 ledger（開不了→2，不合併）；免審不寫 ledger。
- 合併前審查（2026-12-15 起；設計 `docs/REVIEW-GOVERNANCE-DESIGN-20261210.md` 4.1、4.1.1、4.1.2）：需審的 PR 一律先審再合併（使用者決定：全部照設計的嚴格級處理，不分級）。
  - `review-request [<n>]`（不給號碼就用目前分支的 PR）：PR 不是開著或是 draft→6；免審→印 `f8-ship: review exempt (docs/evidence data only)`，不寫帳本。需審→這個 head sha 還沒有 `requested`／`pre_approve`／`pre_block` 時，追加 `{"status": "requested", remote_url, pr, url, head_sha, base, base_sha（抓到的基底 tip）, diff_base（基底 tip 與 head 的 merge-base）, reasons（前 10 個要審的路徑）}`；已有就不寫，只說在哪個狀態。接著（除非已核准或已 BLOCK）印出派 `f8-reviewer` 的完整指示（背景執行、審 `git diff <diff_base>..<sha>`、報告最後一行寫 `F8-REVIEW: APPROVE <sha>` 或 `F8-REVIEW: BLOCK <sha>`、Claude Code 以外用 `f8-ship review <sha>`），結尾 `f8-ship merge <n> merges it once APPROVE is recorded.`。
  - 審查者的結論由 SubagentStop hook（或 `f8-ship review`）記成 `pre_approve`／`pre_block`，證明條件與合併後審查相同。這三個狀態都不算欠債：不擋同 repo 其他 PR、不擋部署、`owed` 不列。
  - `merge <n>`：先照舊檢查欠債；然後 head sha 有 `pre_approve` 且通過基底重疊檢查→跑原本所有檢查後合併，帳本記 `{"status": "approve", "phase": "pre", method, "auto": false, base, diff_base}`，印 `f8-ship: merged with the pre-merge review of <sha>`，不產生 `pending`。
  - 沿用（設計 4.1.1）：head 變成 H2、沒有自己的核准，但同 repo 同 PR 有另一個 sha H1 的 `pre_approve`，而且 `git merge-tree --write-tree H1 <目前基底 tip>` 結束碼 0、印出的樹等於 `H2^{tree}`（H2 就是 H1 併入最新基底，位元組與模式都相同），H1 也通過基底重疊檢查→照上面合併，記錄多 `carried_from: H1`。算不出來（讀不到 commit、衝突）一律不沿用；只差空白也不沿用。
  - 基底重疊檢查：請求後基底改過的檔（`git diff --name-only <記下的 base_sha> <目前基底 tip>`）與 PR 改的檔（`git diff --name-only <diff_base> <核准的 sha>`）有交集，或算不出來→核准不算，新的 `requested` 紀錄記 `voided: "<sha>: base changed <第一個重疊路徑>"`。head 沒變也一樣。
  - 沒有可用的核准→不合併、不呼叫 `gh pr merge`，退出 7：這個 sha 是 `pre_block`→`f8-ship: pre-merge review BLOCK on <sha>: push a fix, then run f8-ship merge <n> again (the new commit gets its own review)`；是 `requested`→說還沒記到結論，再印一次派審查者的指示；都不是→追加 `requested` 並印指示（同一個 sha 不重複寫）。
  - 合併前的 BLOCK 不需要 revert：`revert <n>` 對只有 `pre_block` 的 PR 拒絕（3），說明它沒合併過。
  - `requested` 只寫給帳本裡沒有紀錄的 head，或最新狀態是 `requested`／`pre_approve`／`pre_block` 的 head（帳本每個 sha 以最後一筆為準，寫下去會蓋掉原本的狀態）。最新是 `pending`／`block`（舊流程合併或排隊過的）→`review-request` 和 `merge` 都不寫，印那筆欠債，退出 7；最新是 `approve`、`reverted` 等已合併的紀錄→不寫，退出 3，要推新 commit 才能重新審。hook 也一樣：帳本上曾經是 `pending` 的 sha，結論只記 `approve`／`block`。
  - 自己的 `pre_approve` 只在紀錄的 `pr`、repo、`diff_base` 都和現在相同時才算；同一個 head 開在別的 PR 或別的基底，記 `voided: "<sha>: approved as <那個 PR 的網址> against another base"` 並重新請求。
  - 核准因基底重疊作廢時，派工指示另外寫出作廢原因，以及基底在那之後改了 PR 哪些檔：`git diff <記下的 base_sha>..<目前基底 tip> -- <重疊的路徑，最多 10 個>`（存在 `requested` 紀錄的 `lapse`，之後再印指示時照樣附上）。
- 上線順序（Rollout）：先裝 `core-src/claude-hooks/f8-review-record.py`，再裝 `f8-ship`。反過來裝會卡住而不會放行：舊 hook 不認 `requested`，結論記不進去，需審 PR 一直合併不了。安裝前 `f8-ship owed --all` 必須是空的，也不能還有舊流程用 `--auto` 排隊、尚未合併的 PR。
- 審查帳本（第二階段）：2026-12-15 以前，需審的合併在合併**之後**寫 `pending`；舊帳本裡的 `pending` 照舊欠審、照舊由下面的機制處理。SubagentStop hook `core-src/claude-hooks/f8-review-record.py` 讀審查者的最終報告，把結論追加進帳本：只認報告結尾那一段結論行（每行整行就是結論，其他位置的結論不算；但上方另有同一個 sha 的相反結論行時拒收）；APPROVE 只在審查者是 Opus 或 Fable、且 transcript 顯示真的讀過這次變更（有 Bash 指令帶 sha 或 `diff_base`，或 `gh pr diff|view <pr>`，另有至少 3 次工具呼叫）時才記，BLOCK 不需證明。被拒收的結論寫進帳本同目錄的 `review-rejects.jsonl`，該 sha 維持 `pending`（或 `requested`）。`requested` 的 sha 記成 `pre_approve`／`pre_block`，`pending` 的記成 `approve`／`block`。帳本只追加不改寫，同一個 `head_sha` 以最後一筆為準；格式錯的行一律退出 2。
  - 同一個 repo（以 `origin` URL 判斷；`https://`、`ssh://`、`git@host:`、有沒有 `.git` 都視為同一個）還有 `pending` 或 `block` 時，`merge` 拒絕（7）；`push`、`pr` 不擋，別的 repo 也不受影響。revert PR 永遠放行。
  - `revert <n>`：只接受帳本上 BLOCK、還沒開過 revert PR 的 PR。
    - 已合併：從最新基底開唯一名稱的 `f8-revert-<n>-<時間>`，執行 `git revert`（merge 用 `-m 1`；squash 單一 commit；rebase 依 PR commit 數）。經 `f8-ship push` 掃描後開 PR，帳本記下 revert PR 與預期範圍。
    - 衝突、推送或開 PR 失敗：刪掉本機分支，可以直接重跑；遇到衝突時，提示改用手動 revert。
    - 還沒合併（`--auto` 排隊中）：執行 `gh pr merge --disable-auto`，記為 `cancelled`。
  - `revert <n> --by <pr>`：把一個開著的 PR（手動 revert，或取代原本的 revert PR）登記為該 BLOCK 的 revert。
  - 合併已登記的 revert PR 時，比對它的整棵檔案樹與「在分叉點上撤銷原變更」應有的樹（`git merge-tree --write-tree --merge-base=<原變更的 tip> <分叉點> <原變更的起點>`，和 `git revert` 用的是同一種三方合併，基底在旁邊改了不相干的行也不影響）。內容、空白、檔案模式都要一樣；算不出來（讀不到 commit、有衝突）一律當成不同。2026-12-13 前用的是 `git patch-id --stable`，它忽略空白：把 `"a b"` 還原成 `"ab"` 也會被當成精確 revert（`test_revert_differing_only_in_whitespace_is_reviewed` 是這個缺陷的紅燈對照）：
    - 完全相同：免審，記為 `reverted`。
    - 不同（手動 revert、只撤回一部分，或順手多改了東西）：這個 PR 本身一定要在合併前審（`requested`→`pre_approve`），即使它只碰免審路徑，合併後 BLOCK 才標為已撤回；而且要等同 repo 其他欠審的項目審完才能合併。只有精確 revert 可以越過其他欠審。審查提示會註明它取代被擋的 PR，請審查者確認它真的撤銷了原變更。
    - revert PR 不接受 `--auto`（退出 3）：排隊不等於合併，CI 失敗或排隊被取消時，BLOCK 卻已經解除。等 check 通過再執行一次 `f8-ship merge`。
    - 同一個 PR 登記給多個 BLOCK 時，一律當成不精確（要審），合併後每一個 BLOCK 都記為已撤回。
  - `owed [--all]`：列出還欠的項目，有就退出 7。部署腳本（`install-global-hooks.sh`、`f8-redline-rs/install.sh`）先跑它，本 repo 有欠審就不部署。
  - `review [<sha>]`：給 Claude Code 以外的代理（Codex／Hermes／AGY）用；接受本 repo `pending` 的 sha（記 `approve`／`block`）或 `requested` 的 sha（記 `pre_approve`／`pre_block`，BLOCK 退出 7）；不給 sha 又有多個候選時退出 2 並列出。它們沒有背景 f8-reviewer 和 SubagentStop，所以由 f8-ship 自己啟動一個獨立的審查程序（Hermes `gpt-6.2-sol`、`--reasoning high`），從報告讀出 `F8-REVIEW: APPROVE|BLOCK <sha>` 寫進帳本（`source: f8-ship review`，報告存在 `~/.local/state/f8-ship/reviews/`）。呼叫它的代理不寫結論。
    - 同步執行，需要幾分鐘。`MemAvailable` 低於 4100 MB 時不啟動（退出 75），因為外部 CLI 冷啟動約要 2.6 GB。
    - 結論只認報告 stdout 的最後一個非空行，要是 `F8-REVIEW: APPROVE|BLOCK <sha>` 且 sha 等於待審項目；prompt 不寫出完整結論行，所以回顯 prompt 不算結論。
    - 沒有結論行、審查程序非 0 退出（包括撞到 `--max-turns`／`--run-budget`、被訊號殺掉）或逾時（整個程序群組一起殺掉）：什麼都不寫，退出 8，欠審維持，重跑即可。這是保守的取捨：報告完整但退出碼非 0 也不採用。
    - f8-ship 被 SIGTERM／SIGINT／SIGHUP 終止時（例如呼叫端的工具逾時比審查短），審查程序整組一起殺掉，不留孤兒，退出 128+訊號。
    - 同一個 sha 同時只跑一個審查（`reviews/<sha>.lock`）；寫入前重讀帳本，期間已被記成別的狀態（例如 Claude 的 f8-reviewer 記了 BLOCK）就不寫，退出 3，不會用 APPROVE 蓋掉 BLOCK。
    - 限制：記憶體只看 `MemAvailable ≥ 4100`，沒有計入全域規則「Hermes＋AGY 合計 ≤ 2」（呼叫它的 Hermes 自己就算一個）；模型與 effort 固定為 `gpt-6.2-sol`／`high`，不走動態調度。
    - 只處理有 `diff_base` 的待審項目（2026-12-09 之後的合併）；更早的項目從 Claude Code 審。
    - Codex 的 `codex exec` 不能用：它的唯讀沙盒依賴 `bwrap`，在 PRoot 裡建立不了命名空間；關掉沙盒等同 `--yolo`，違反全域規則。`F8_SHIP_REVIEW_CMD` 可換審查程序（`{prompt}`、`{dir}` 會被代換），測試用它接假的審查者。
  - 預設值（#99 的未決項，可改）：BLOCK 開 revert PR，不直接推 main；欠審不擋 push／pr，只擋 merge 與部署；不設欠審時限。
  - 限制：帳本是本機檔案，代理可以直接改寫來解除阻擋（刻意規避不在威脅模型內）；`--by` 登記錯 PR 時，要靠那個 PR 自己的審查發現；審查者沒有派出去，merge 就一直擋著，這是設計，不是故障。
- 環境變數：`F8_SHIP_SCAN`（預設同目錄 `f8-prepush-scan`，否則 PATH）、`F8_SHIP_GH`（預設 `gh`）、`F8_SHIP_REGISTER_WAIT`（`--auto` 等 check 登記的秒數，預設 60）、`F8_SHIP_LEDGER`（預設 `~/.local/state/f8-ship/ledger.jsonl`，父目錄 0700）。
- 測試：`python3 -B test_f8_ship.py`（假 gh、本機 bare remote、假金鑰於執行時組合）；`F8_SHIP_UNDER_TEST=<檔案>` 可把測試指向另一份 `f8-ship` 做紅色對照（例如修改前的版本跑 `Ship.test_pre_approved_merge` 必須失敗）。

## 全域 hook（`install-global-hooks.sh`、`f8-hooks/`）

讓這台機器上**所有**推送都先經外洩掃描，不只 Claude：Codex、Hermes、AGY、使用者自己打的 `git push`、各種 GUI 工具都算。規則 7 只管得到 Claude 的指令，這一層管的是 git 本身。

- 安裝：`install-global-hooks.sh` 把 `f8-hooks/pre-push`、`f8-hooks/passthru`、`f8-prepush-scan` 複製到 `~/.local/share/f8-git-hooks`（`F8_HOOKS_DIR` 可改），再設 `git config --global core.hooksPath`。全域 `core.hooksPath` 已指向別處時拒絕，不覆蓋。`--uninstall` 只在指向本目錄時取消設定。
- `pre-push`：先跑掃描器，失敗就擋；再以同一份 stdin 與參數執行該 repo 自己的 `<common-dir>/hooks/pre-push`（linked worktree 也找 common dir），失敗也擋。repo 自己的 hook 內容與掃描器相同（舊式 `ln -s` 安裝）時不重跑。掃描器不在就擋，不放行。
- 其他 hook 名稱：git 只看一個 hooks 目錄，全域路徑會蓋掉各 repo 的 `.git/hooks/*`。每個轉接 stub 在 PRoot 上每次約 15 ms（實測：commit 35 ms，掛 5 個 stub 變 152 ms），所以只替**實際有 repo 在用**的名稱建立轉接：安裝時掃 `F8_HOOKS_SCAN_ROOT`（預設 `/root/projects`）兩層內的 repo；之後新出現的 hook，推送時會在 stderr 指名提示 `install-global-hooks.sh --add <名稱>`。2026-12-09 盤點：32 個 repo 除了 GPU 的 pre-push 掃描器外沒有任何 hook，所以目前除了 push 之外的 git 操作零額外成本。
- 不管的情況：repo 自己設了 `core.hooksPath`（husky 等）時以它為準，全域掃描不會跑；`git push --no-verify`、GitHub 網頁或 API 上傳一樣繞過。`f8-ship` 自己也掃，所以經 `f8-ship` 推送會掃兩次（第二次只掃剛掃過的新 commit，成本小），兩層互不依賴。
- 1 MiB 上限：2026-12-09 盤點，各 repo 現有大於 1 MiB 的檔共 10 個（clinic 6、world-unbound 3、GPU 1）；只有新增或改動的大 blob 會被擋，要放行就在 `.f8-prepush-allow` 加 `TOO_LARGE <glob>`。
- 測試：`python3 test_f8_hooks.py`（10 項，含「沒安裝時金鑰推得出去」的紅色對照；拿掉掃描、轉接、去重、失敗即擋、缺 stub 提示任一行，測試都會轉紅）。

