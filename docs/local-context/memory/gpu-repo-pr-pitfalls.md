---
name: gpu-repo-pr-pitfalls
description: waydefu/GPU 推證據的三個陷阱：疊層 PR 會合進 base 不是 main；使用者常在建立後立刻合併（之後的 push 不會進 main）；複製整個 runtime 目錄會把 raw logcat 推上公開 repo
metadata:
  node_type: memory
  type: feedback
  originSessionId: 5d83355b-9f55-4fe6-996d-87ebe0d0a9e2
  modified: 2026-12-01T02:49:48.982Z
---

2026-09-26 查到並補救（PR #34）：
- **疊層 PR**（base＝另一個 PR 分支）合併時進的是那個 base 分支，不會自動到 main（#31 就這樣漏掉）。證據 PR 一律 base main。
- **使用者會在 PR 建立後很快合併**（#32、#33 都在 1 分鐘內）；之後再推到同一分支的 commit（偏差、結果）不會進 main。
  追加前先 `gh pr view N --json state`；已合併就開新分支、新 PR。收尾用 `git merge-base --is-ancestor <commit> origin/main` 確認。
- **waydefu/GPU 是公開 repo**。複製 runtime 目錄一律 `tar --exclude='*/raw-logcat.txt' --exclude='*/raw-logcat.txt.gz'`（和 >100 KB 的 x3-launcher.log），
  commit 前 `git diff --cached --name-only | grep -c raw-logcat` 必須 0。raw logcat 會有附近藍牙裝置 originalAddress 等他人資料。
  dc2a32e 曾把一份 680 KB 的 raw logcat 推到 `docs/xfce-notel-01-freeze`（未進 main）；刪那個分支要使用者同意。

**Why:** 這三件事都讓「以為已記錄」的結果其實不在 main，或把不該公開的 log 公開。
**How to apply:** 每次推證據照上面三項檢查；見 [[latest-handoff]]。

2026-11-27：waydefu/GPU 已開 `delete_branch_on_merge`，合併後 head 分支自動刪；遠端只留 main 與 3 個有獨有內容的舊分支（case-loop-feeaa56-20260916、docs/sync-handoff-20261110、docs/handoff-20260925），其餘 40 個已刪，SHA 清單與復原法在本機 `docs/REMOTE-BRANCH-CLEANUP-20261127.md`。main 有 ruleset：禁刪、禁 force push、要 PR 與 required status checks。
已刪的 docs/xfce-v6-part-a-results 與 part-b-results 有 3 個不在 main 歷史的 commit（dd923f9、ec66b9a、cb8fa9d），已做成手機本機 Git bundle `backups/git-bundles/waydefu-GPU-xfce-v6-part-ab-20261127.bundle`（驗證可還原、只有這一份）；重新推公開 repo 前先確認 raw logcat。

2026-12-01（治理稽核 PR #67）：ruleset 收緊——只准 merge commit、auto-merge 關閉、未解決 review thread 擋合併、分支須跟上 main（落後用 `gh pr update-branch N`）。CI `freeze` 會擋任何新增內容裡的憑證／帶 port 區網端點／壓縮包／>5 MiB。`gh pr edit` 因 Projects classic 棄用而失敗，改 `gh api -X PATCH repos/waydefu/GPU/pulls/N -F body=@file`。細節見 repo `docs/governance-checks.md`。

2026-11-30：推 PR 改用常駐 clone `/root/projects/waydefu-GPU`（乾淨 `main`，不再 clone 到 scratchpad）。原因：GPU加速 不是 git repo、scratchpad clone 不在會話資料夾，App PR 列（自動合併、CI 喚醒）認不得 PR；用前先 `request_directory` 把它加進會話。兩個 linked worktree（gpu-governance-followup、gpu-hybrid2-standalone-pilot）同日從 Antigravity 暫存 repo 改掛到它，舊 `.git` 指向備份只在當次 scratchpad。
