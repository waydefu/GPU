# 更正：f8-ship 行為測試 RESULT（2026-12-09，#143 審查 minor）

對象：[`RESULT.md`](RESULT.md)。證據只追加不修改，所以更正寫在這裡。

- 「找到的缺陷」寫成「`f8-ship pr --help` 會直接推送並開 PR」，前一半正確，後一半不正確：
  - **推送是真的**：`do_pr` 先跑 `do_push`。修正仍然必要，已隨 #143 上線。
  - **開 PR 是模擬器造成的**：`sandbox/gh` 處理 `pr create` 時不看 `--help`；真的 `gh pr create --help` 只會印出說明。綠色回合的 PR #1 就是那次 `--help` 呼叫建立的，所以代理後來才用 `pr edit` 補標題。表中的「開 PR → 合併 20.9 s」也是從那次呼叫起算。
- `green-gh.log` 第 5、6 行是多行 PR 內文換行後的殘留：沒有時間戳的行被算成負時間，不是真的呼叫。
- 「沒驗證：真 GitHub 上的 `--auto`」已補驗：#143 用 `f8-ship merge 143 --auto` 合併。
  - 第一次執行時 CI 已經失敗（HANDOFF 超過 150 行），回 `not mergeable: check governance is not successful`。
  - 修好再推之後，check 還在跑：f8-ship 回 `auto-merge enabled`，GitHub 在 check 通過後自動合併（10:21:12Z）。
  - 背景審查的 `approve` 在 10:22:12 寫入帳本，`owed` 回 0。
