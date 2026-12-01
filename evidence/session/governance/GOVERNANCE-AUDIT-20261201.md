# waydefu/GPU 治理稽核與優化（2026-12-01）

基準：`main` `7f373e9`（PR #66 合併後）。範圍只有 GitHub repo 與其設定；沒有任何裝置操作，沒碰 Stable `:1` 與任何現役部署。分支 `governance/audit-20261201`（worktree `/root/projects/gpu-governance-20261201`）。

方法：主代理盤點 GitHub API 與治理腳本；兩個唯讀子代理（sonnet）分別稽核文件一致性與代理規則；opus 中途審查、fable 最終審查（結果見「交叉審查」）。

## 1. Ruleset／分支保護

**現況**：ruleset `Protect main`（id 28137355，active，無 bypass actor）已有 `deletion`、`non_fast_forward`、`pull_request`（0 approval、允許 merge／squash／rebase、不要求解決 review thread）、`required_status_checks`（`governance`，GitHub Actions，非 strict）。沒有 classic branch protection。快照：[`ruleset-28137355.before.json`](github-settings-20261201/ruleset-28137355.before.json)、[`rules-branches-main.before.json`](github-settings-20261201/rules-branches-main.before.json)。

**改動（只收緊）**：`allowed_merge_methods` → `["merge"]`；`required_review_thread_resolution` → `true`；`strict_required_status_checks_policy` → `true`。

**沒做**：approving review／code owner（單人倉庫會鎖住擁有者）；linear history（與 merge commit 衝突）；required signatures（現有提交沒簽章）；tag ruleset（沒有 tag 與 release）；bypass actor（所有規則擁有者都能自己滿足，加 bypass 等於放寬）。

## 2. CI 閘門

**現況缺口**：
1. 敏感內容只掃固定的現役清單；`evidence/`、`core-src/`、新文件的新增內容完全不掃。11-26 稽核寫「CI 禁止新增／異動腳本寫死 ADB IP:PORT」，實際只涵蓋清單內檔案。
2. 沒有 raw logcat、金鑰、APK、大檔的擋法。
3. PR 用自己版本的檢查程式，同一個 PR 可以放寬 `CLOSED` 再改凍結證據。
4. PR 改目標分支（`edited`）不重跑。
5. 語法檢查只有兩個檔；Stage 6 判定器、auto-shard 判定器、部署腳本的離線測試不在 CI。
6. `CLOSED` 的 `tiny-pixmap/` 漏掉腳本實際建立的 `tiny-pixmap-XXXX/`。
7. 沒有連結檢查；Action 釘版沒有檢查；job 沒有 timeout。
8. 11-26 稽核寫「新腳本硬編 `/root/projects/` 警示」沒有實作。
9. `docs/r8-*`、`docs/r9-*` 的判決紀錄沒有凍結保護；JWT 與 OAuth token 欄位不在憑證樣式內。

**改動**：見 [治理檢查](../../../docs/governance-checks.md)。1–7 與 9 已修；8 不補（`core-src` 本來就記錄手機路徑），在治理文件寫明。

**對照（必須紅）**：`scripts/test-governance.py` 19 項（治理 16、ADB 3），含新增內容的憑證（含 JWT／OAuth token）／端點／拒收檔名／ELF／LFS 指標／超大檔、壓縮檔內容、敏感檔名不回顯、豁免檔仍擋憑證、比對範圍不符、失效連結、未釘版 Action、壞掉的 Python 與無副檔名 shell、已關閉 ladder 與 R8／R9 紀錄。

**沒做**：`test_shard_judge.py`（缺 `xfce_v6_judge.py`，不在 `core-src`）；`test_f8_git.sh`、`test_f8_offload.sh`、`test_shard.sh` 等需要 PRoot tracer 或裝置；PR 仍可修改 workflow 本身（個人帳號沒有 required workflow ruleset），靠審查 diff。

## 3. 合併策略

**現況**：已合併 PR 中 62 個是 merge commit、1 個非 merge（PR #2，09-16）；沒有任何 PR 啟用過 auto-merge。倉庫允許 merge／squash／rebase／auto-merge，`delete_branch_on_merge=true`。快照：[`repo-merge-settings.before.json`](github-settings-20261201/repo-merge-settings.before.json)。

**改動**：`allow_squash_merge`、`allow_rebase_merge`、`allow_auto_merge` → `false`。

**沒做**：舊遠端分支 `case-loop-feeaa56-20260916`（PR #4 closed）、`docs/handoff-20260925`（PR #25 merged，另多 1 個提交）、`docs/sync-handoff-20261110`（PR #40 closed）保留，含未併入的提交。本機 worktree `gpu-governance-followup-20261126`（`c8bb6f0`）已在 `main` 歷史內且乾淨，已過時，屬本機清理、未動。

## 4. Issue 管理

**現況**：0 個 issue；只有 GitHub 預設 label；沒有任何範本（community profile 14%）。

**改動**：新增 `pull_request_template.md`、`ISSUE_TEMPLATE/`（缺陷、工作項目）；新增 label `governance`、`evidence`、`track:proot`、`track:gpu`、`track:hybrid2`、`track:agent-config`、`needs-device`、`blocked`（快照 [`labels.before.json`](github-settings-20261201/labels.before.json)、[`labels.after.json`](github-settings-20261201/labels.after.json)）。

## 5. 文件一致性

| 問題 | 處置 |
|---|---|
| `ROLLBACK.md` 用預設 adb server、`kill-server`、寫死私有 IP，並要求修改已發布 evidence | 改走 5038 lane、加授權前提、事故紀錄改為新增檔 |
| `ADB-CONNECT.md` 含帶 port 的區網端點、要求把 IP/port 寫進公開 evidence、引用不存在的章節、與 `f8-adb-port` 掃 port 矛盾 | 已修，並納入現役掃描 |
| `HANDOFF.md` PR #55 狀態自相矛盾（Draft／已合併）、缺 7.6 索引 | 已修 |
| `core-src/f8-proot-fast/README.md` 仍稱現役 09b、步驟指向不存在的內容 | 標明現役 09c 與快照日期 |
| `WORKTREE-MAP.md` 相對化後路徑語意錯、工作樹表過時 | 還原絕對路徑、補列 |
| `CONTINUATION.md`、`PLANNER-BRIEF`、`handoff-kit/`、`SERENA-SETUP`、`F8-LOCAL-ENV` 舊狀態寫成現在 | 加歷史／快照標頭 |
| `TEST-MATRIX.md` 來源位置與「現況以 HANDOFF 為準」錯 | 已修 |
| `docs/` 沒有索引 | 新增 `docs/README.md`，根 `README.md` 加目錄表 |
| r7、fastpath README 路徑 | 已修 |

**沒做**：歷史交接（`STATUS-HANDOFF-*`、`HANDOFF-NEXT-SESSION-*`、`docs/r8-*`）與 `evidence/` 內容不改；歷史文件裡的區網位址仍公開（私有網段，改寫歷史需要另行決定）。`HANDOFF.md` 與 `core-src` README 的 `f8-offload` 現役雜湊由 PR #65 的會話更新。

## 6. Agent 治理規範

| 問題 | 處置 |
|---|---|
| 三份 R6 skill 沒標結案，入口文件一改就自動觸發 | 標 HISTORICAL，`paths` 移除 `AGENTS.md`／`HANDOFF.md`／`TEST-MATRIX.md` |
| `.claude/rules/gpu-structure.md` 寫 `f8-proot-fast` 無遠端、推 PR 用 scratchpad | 改為現況（含並行會話時開 linked worktree） |
| `AGENTS.md` 禁改清單缺 11-28 之後上線的元件、台帳只在手機、Done means 要求改既有 evidence | 已修（只收緊或釐清） |
| `run_tiny_pixmap.py` 沒標 P1 已結案 | docstring 標明 |

**需要使用者決定**：手機本機的 `AGENTS.md`、`.claude/rules/gpu-structure.md`、`WORKTREE-MAP.md` 等沒有同步（本次授權只改 GitHub，`HANDOFF.md` 除外）。

## GitHub 設定變更與驗證

2026-12-01 10:41（UTC+8）套用，早於 PR #67 合併。

| 設定 | 前 | 後 |
|---|---|---|
| ruleset `allowed_merge_methods` | `merge, squash, rebase` | `merge` |
| ruleset `required_review_thread_resolution` | `false` | `true` |
| ruleset `strict_required_status_checks_policy` | `false` | `true` |
| repo `allow_squash_merge` | `true` | `false` |
| repo `allow_rebase_merge` | `true` | `false` |
| repo `allow_auto_merge` | `true` | `false` |

其餘欄位未變（`bypass_actors` 仍為空）。套用後快照：[`ruleset-28137355.after.json`](github-settings-20261201/ruleset-28137355.after.json)、[`rules-branches-main.after.json`](github-settings-20261201/rules-branches-main.after.json)、[`repo-merge-settings.after.json`](github-settings-20261201/repo-merge-settings.after.json)。

**實測**：

| 情境 | 結果 |
|---|---|
| 直推空提交到 `main` | 被拒 `GH013`（需要 PR、缺 `governance`）；`main` 仍是 `7f373e9` |
| 探測 PR [#68](https://github.com/waydefu/GPU/pull/68)（新增合成區網端點） | CI 只在新增內容檢查步驟失敗：`Blocked change 'docs/zz-ruleset-probe.md': private LAN endpoint`（[run](https://github.com/waydefu/GPU/actions/runs/46563032549)） |
| #68 `gh pr merge` squash／rebase／merge | 全部被拒（`base branch policy prohibits the merge`） |
| #68 API `merge_method=squash`／`rebase` | 405 `... merges are not allowed on this repository` |
| #68 API `merge_method=merge` | 405 `Required status check "governance" is failing` |
| #68 `--auto` | `Auto merge is not allowed for this repository` |
| strict | 套用後落後 `main` 的 PR #65 由 `CLEAN` 變 `BEHIND` |
| review thread（#67） | 未解決時 `BLOCKED`，resolve 後 `CLEAN` |

#68 已關閉、分支已刪，未合併。

**還原**（在含本檔的 checkout 根目錄）：

```bash
gh api -X PUT repos/waydefu/GPU/rulesets/28137355 --input evidence/session/governance/github-settings-20261201/ruleset-28137355.restore-payload.json
```

```bash
gh api -X PATCH repos/waydefu/GPU -F allow_squash_merge=true -F allow_rebase_merge=true -F allow_auto_merge=true
```

Label 還原：`gh label delete <名稱> -R waydefu/GPU`。CI、範本與文件的還原是 revert 本 PR 的 merge commit（本檔與設定快照在 `evidence/` 下，要保留）。

## 交叉審查

**子代理稽核（sonnet ×2，唯讀）**：文件一致性 23 項、代理規則 15 項；採納項目見第 5、6 節。未採納：歷史文件逐行修訂、`HANDOFF.md` 的 `f8-offload` 現役雜湊（屬 PR #65 範圍）。

**opus 中途審查**：無 blocker，6 項全部處理——換副檔名或雙層壓縮可繞過（改看檔頭）、Git LFS 指標放行（拒收）、base 版步驟的文件措辭過度（改寫）、缺 3 個反例測試（補上）、範本本機指令在多提交時失敗（改 `push` 模式）、LAN 豁免需單獨合併（寫入文件）。補測試時另找到端點後接句點或副檔名時漏抓（已修，全樹比對沒有其他檔案判定改變）。

**fable 最終審查**：可合併，無 blocker；程式邏輯未找到繞過，GitHub 設定與快照一致、不鎖擁有者、未放寬，文件與代理規則未放寬紅線。3 項小修已在合併前處理：JWT／OAuth token 樣式（全部追蹤檔 0 命中）、`docs/r8-*`／`r9-*` 納入凍結、本檔測試數更正；另修 `ADB-CONNECT.md` 的循環引用與 bzip2 檔頭判斷。

## 不在本次授權、建議另行處理

- GitHub Pages 從 `main` 根目錄發布整個 repo（<https://waydefu.github.io/GPU/>），每次 push 都建置。repo 本來就公開，但若沒有使用，建議關閉。
- secret scanning 的 non-provider patterns 與 validity checks、Dependabot alerts、private vulnerability reporting 都未開。
- Actions `allowed_actions=all`、`sha_pinning_required=false`（CI 現在自行檢查釘版）。
- 沒有 LICENSE。
