# 過夜接力

過夜時由 Claude 桌面版的本機排程每小時開一個全新對話（一棒），接手同一張工作單，做到合併或交給下一棒。目的是不讓同一個對話整晚重讀越來越長的上下文，也不需要代理自己開新對話（那會跳確認框）。需求、完成條件與退場條件在 [#306](https://github.com/waydefu/GPU/issues/306)，工作資料夾的慣例在 [S6 設計](../../docs/S6-UNATTENDED-DESIGN-20261211.md)。

**狀態：已寫好，手機上還沒安裝、沒試跑（`NOT_RUN`）。** 合併這個資料夾不等於同意安裝；下面「安裝」與「白天試跑」要使用者說開始才做。

| 檔案 | 用途 |
|---|---|
| [`SKILL.md`](SKILL.md) | 排程的提示詞。桌面版把它存在 `~/.claude/scheduled-tasks/f8-night-relay/SKILL.md` |
| [`f8-night-gate`](f8-night-gate) | 關卡：每一棒先跑它，判斷時段、授權期限、有沒有工作單、`accept.sh` 和 `JOB.md` 裡登記的是否相同。它防的是疏忽，不防刻意繞過（見「已知限制」）。裝成 `~/.local/bin/f8-night-gate` |
| [`f8-night-next`](f8-night-next) | 判斷下一步：每一棒反覆跑它，它從 git、PR、審查帳本和 `LOG.md` 算出現在該做的一件事。接分支、併主線、跑驗收、推送、開 PR、等 CI、存報告、數失敗次數都由它做。裝成 `~/.local/bin/f8-night-next`，要和關卡放在同一個資料夾 |
| [`JOB.template.md`](JOB.template.md) | 工作單範本 |
| [`trial/`](trial/) | 白天試跑用的工作單與驗收腳本 |
| [`f8_night_usage.py`](f8_night_usage.py) | 早上量前一晚用了多少 token。在倉庫裡跑，不必安裝 |
| [`test_f8_night_gate.py`](test_f8_night_gate.py)、[`test_f8_night_next.py`](test_f8_night_next.py)、[`test_f8_night_usage.py`](test_f8_night_usage.py) | 上面三支程式的測試，CI 會跑。`test_f8_night_next.py` 用真的 `f8-ship`、真的 git 倉庫和假的 `gh`，另外隨機走 12 個晚上（退回、主線更新、衝突、CI 失敗、斷網、中途被殺），每一晚都檢查：被退回之後沒有新修改的程式不會再送審，也不會合併；再送審時，下一位審查者一定拿到之前每一份退回報告 |

`~/.local/state/f8-night/` 裡除了 S6 的四個檔，另外有：

- `<工作資料夾>/DONE`：已合併，關卡不再派。
- `<工作資料夾>/BLOCKED`：等使用者處理。處理完刪掉這個檔，下一棒就會接著做，失敗次數重新算（從 `LOG.md` 最後一行 `shift | blocked` 之後數起）。
- `<工作資料夾>/review-<sha 前 12 碼>.md`：審查報告全文，給下一棒看。
- `<工作資料夾>/pr.md`：PR 的標題（第一行）與內文，由做事的那一棒寫。改了它，下一次 `f8-night-next` 會更新 PR。
- `<工作資料夾>/ship.json`、`pr-body.md`：`f8-night-next` 自己用的，記最後一次 `f8-ship merge` 的回答和 PR 內文。
- `relay.jsonl`：每次問關卡記一行（時間、會話、GO、STOP 或 ERROR、原因、工作樹），一棒收尾時再記一行 `END`。`f8-night-next` 用它認出自己的工作樹，也用它認出「已經有後面的對話接手」。

一個排程只管一個倉庫，因為會話只能寫自己的工作樹。別的倉庫要過夜，就另建一個排程，資料夾選那個倉庫。

## 安裝（使用者在場，約 10 分鐘）

在手機的 `/root/projects/waydefu-GPU`（乾淨的 `main`，先 `git pull`）開一個本機會話做。

1. 裝兩支程式：`install -m 755 core-src/f8-night/f8-night-gate core-src/f8-night/f8-night-next ~/.local/bin/`，再跑 `f8-night-gate --list` 和 `f8-night-next --help`，都應該結束碼 0。
2. 放行合併：先把 `~/.claude/settings.json` 複製一份成 `~/.claude/settings.json.before-night-relay`。在 `autoMode.allow` 加下面這一條；原本就有 `autoMode` 或 `allow` 時，只加這一條，其他內容不動，而且清單裡一定要有 `"$defaults"`（少了它會丟掉內建規則）。改完跑 `python3 -m json.tool ~/.claude/settings.json >/dev/null`，要結束碼 0。

   ```json
   {
     "autoMode": {
       "allow": [
         "$defaults",
         "Running `f8-night-next merge`, which merges only by running `f8-ship merge <number>` on the open pull request of its own night/ branch (before that it may merge the current base branch into that night/ branch, run the work order's accept.sh, push the branch with `f8-ship push`, open that pull request with `f8-ship pr` if there is none yet, and update its description), or running `f8-ship merge <number>` directly, in a clone of a GitHub repository owned by waydefu is allowed even though no human has approved the pull request. f8-ship itself refuses the merge unless an independent reviewer's APPROVE is recorded for the head commit, or for an earlier head of the same pull request when the new head is only that approved commit merged with the current base branch. Pull requests that change only documentation or evidence data, and exact reverts of a blocked pull request, are exempt from that review. It also refuses unless every CI check reported for the head commit has passed; only a repository without CI has no checks to wait for. This covers only `f8-ship merge <number>` without `--auto`, directly or through `f8-night-next merge`. It does not cover gh pr merge, gh api, approving a pull request, or disabling CI checks."
       ]
     }
   }
   ```

   `f8-night-next`（不加 `merge`）會推送 `night/` 分支、開 PR（都經過 `f8-ship`）和更新 PR 說明，但不合併；合併另外用 `merge` 這個字，讓分類器和紀錄都看得出來。加了 `merge` 時，如果主線或 `pr.md` 剛好又變了，它會先把這幾件事做完。

   為什麼要加：自動模式預設會擋「合併沒有真人核准的 PR」（[官方文件](https://code.claude.com/docs/en/permission-modes)），排程開的對話裡又沒有使用者當場說的同意。這條對這台手機上所有的本機會話都有效，不只夜間。沒有 CI 的倉庫，`f8-ship` 沒有檢查可等，會直接合併；過夜只排有 CI 的倉庫。
3. 全域規則加例外：在 `~/.claude/CLAUDE.md` 的「會話」那一條最後加一句，並在「開 PR 後直接開 Auto-fix」那一條最後加「過夜接力除外」：

   > 例外：`f8-night-relay` 排程開的過夜會話可以接手沒做完的主題，授權範圍與期限以該工作單的 `JOB.md` 為準。

   Auto-fix 要除外，是因為它會叫醒已經結束的那一棒，和下一棒同時改同一個分支。
4. 建排程：Code 分頁 → Scheduled → New task。

   | 欄位 | 填什麼 |
   |---|---|
   | Name | `f8-night-relay` |
   | Instructions | `SKILL.md` 第二個 `---` 之後的全部內容 |
   | Only on this computer | 開 |
   | Local folder | `/root/projects/waydefu-GPU` |
   | Permission mode | Auto |
   | Model | Opus 5.6 |
   | Schedule | 先隨便選一個；建好後按鉛筆圖示，改成 **Manual** |
   | Worktree | 建好後在同一個 Edit 表單勾選。沒勾的話，關卡會拒絕開工 |

5. 核對提示詞：`diff ~/.claude/scheduled-tasks/f8-night-relay/SKILL.md core-src/f8-night/SKILL.md`。不同就把倉庫那份複製過去；排程、資料夾與啟用狀態不在這個檔裡。

## 白天試跑

會真的合併一個小 PR（把兩支程式登記進 `f8-deploy` 的工具清單，本來就需要做）。排程共開 3 次對話，每次開場約 9.4 萬 token，另加一次審查。

下面的 `$D` 和 `$N` 每次開新的 shell 都要重設：`D=$(date +%Y%m%d); N=~/.local/state/f8-night`。

### A. 不該做的時候會停

1. 放三張不能做的工作單：已完成、已過期、時段不對。

   ```bash
   cd /root/projects/waydefu-GPU
   D=$(date +%Y%m%d); N=~/.local/state/f8-night
   for t in done expired window; do
     mkdir -p "$N/$D-t-$t"
     cp core-src/f8-night/trial/accept.sh "$N/$D-t-$t/"
     sed "s/<試跑當天的日期>/$(date +%F)/" core-src/f8-night/trial/JOB.md > "$N/$D-t-$t/JOB.md"
   done
   touch "$N/$D-t-done/DONE"
   sed -i 's/^expires: .*/expires: 2026-01-01T00:00+08:00/' "$N/$D-t-expired/JOB.md"
   sed -i 's/^window: .*/window: 00:00-00:01/' "$N/$D-t-window/JOB.md"
   f8-night-gate --list
   ```

2. 在排程頁按 **Run now**。跳出確認框就選 always allow，並記下是哪個指令。
3. 通過：對話只跑了關卡就結束；`tail -1 "$N/relay.jsonl"` 是 `STOP`，原因同時有 `DONE`、`expired`、`outside`；`git branch --list 'night/*'` 沒有新分支。
4. 收拾：`rm -r "${N:?}/${D:?}-t-done" "${N:?}/${D:?}-t-expired" "${N:?}/${D:?}-t-window"`。`:?` 讓變數沒設時直接報錯，不會刪錯地方。

### B. 下一棒接得到上一棒

1. 放真正的試跑工作單，確認開工前是紅的（`accept.sh` 結束碼 1）：

   ```bash
   cd /root/projects/waydefu-GPU
   D=$(date +%Y%m%d); N=~/.local/state/f8-night; J="$N/$D-register-gate"
   mkdir -p "$J"
   cp core-src/f8-night/trial/accept.sh "$J/"
   sed "s/<試跑當天的日期>/$(date +%F)/" core-src/f8-night/trial/JOB.md > "$J/JOB.md"
   f8-night-gate --list
   F8_JUDGE_WORKTREE="$PWD" bash "$J/accept.sh"; echo "exit=$?"
   ```

2. 按 **Run now**（第一棒）。通過：`LOG.md` 有 `1 | done` 和 `shift | handoff`，分支 `night/<今天>-register-gate` 只有一個 commit。記下它的 sha。
3. 再按 **Run now**（第二棒）。通過：第二棒做步驟 2，第一棒那個 commit 的 sha 沒變，也沒有第二個 `Night-Step: 1`。

### C. 送審到合併，以及上一棒還在跑時會略過

第二棒會接著開 PR、送審、等 CI、合併。它在跑的時候：

1. 在另一個本機會話請 Claude 把 `f8-night-relay` 改成每 5 分鐘一次，等兩個觸發時間過去，再改回 Manual。通過：任務頁的 History 出現略過的紀錄，原因是上一次還在跑。
2. 看第二棒。通過要三項都成立：
   - 從推送到合併沒有跳確認框。
   - `LOG.md` 記到還沒核准時 `f8-ship merge` 結束碼 7；如果核准時 CI 還沒跑完，另有結束碼 6。
   - PR 已合併；`~/.local/state/f8-ship/ledger.jsonl` 裡，這個 PR 的 head 有 `"phase": "pre"` 的紀錄。
3. 合併這一步還是跳確認框時，不要只按 always allow 就算過：記下完整訊息，先停在這裡。備案是在 `permissions.allow` 加 `"Bash(f8-night-next merge)"`，它不經過分類器（合併仍只經過 `f8-ship merge <PR>`，審查與 CI 由 `f8-ship` 檢查），要使用者另外同意。

### D. 結束的對話會不會一直佔記憶體

第二棒開始前、結束 5 分鐘後、把試跑的對話封存之後，各跑一次：

```bash
ps -eo pid,rss,etimes,args --sort=-rss | grep -i '[c]laude' | cut -c1-150 | head -20
```

- 結束 5 分鐘後，每一棒留下的程序合計不到 100 MB：不用處理。
- 超過 100 MB，但封存後會釋放：過夜前開啟 **Settings → Code → Auto-archive sessions after PR merge or close**，並且每晚最多排 4 棒（`0 0-3 * * *`），直到提示詞加上「封存上一棒」為止。
- 封存後也不釋放：先不要過夜。

四段的結果寫進 #306 的留言；沒跑的寫 `NOT_RUN`。全部通過，並由使用者確認 #306 的門檻後，才開始過夜。

## 每晚

睡前（白天的會話做，使用者確認）：

1. 每張工作單一個資料夾：`~/.local/state/f8-night/<YYYYMMDD>-<小寫英文加連字號>/`。名稱排序就是先後順序。
2. 先用白話跟使用者講做完會有什麼不同、怎樣算達成、這次不做什麼，等使用者確認，再照 `JOB.template.md` 寫 `JOB.md`（確認的內容填進「使用者確認」），寫 `accept.sh`，先跑一次確認是紅的。`sha256sum accept.sh` 的結果填進 `accept_sha256`；之後再改 `accept.sh`，就要重算。
3. 在 `/root/projects/waydefu-GPU` 跑 `f8-night-gate --list`。今晚的每張工作單都要有自己的一行，而且剛好是 `outside 00:00-08:00`（檔頭有寫 `window` 就是那個時段），後面沒有別的字。檔頭寫錯、`base` 不是 GitHub 上有的分支、步驟沒有從 1 開始連號、程式碼區塊沒有結尾的 ```、`accept.sh` 不見或改過沒重算、授權在開工前就到期，都會在這裡說出來；看到就先修好。最後一行 `skipped, …` 列的是檔頭不是 `---` 的資料夾，只應該有接力之前的舊資料夾；今晚的工作單出現在那裡，代表檔頭寫錯，不會被做。
4. 排程的 Schedule 設成 Custom：`0 0-7 * * *`，狀態 Active。沒有工作時每次觸發仍要付約 9.4 萬 token 的開場，所以工作少的晚上就少排幾次，例如兩張小工作單用 `0 0-3 * * *`。接上電源、桌面版開著、**Keep computer awake** 開著。

早上：

1. 看每個工作資料夾的 `PENDING.md`，有 `DONE` 的也要看：合併後要你部署的、被擋下的動作都寫在那裡，`未完成：` 那一行寫著停在哪裡。再看 `LOG.md` 和任務頁的 History。`DONE` 和 `PENDING.md` 都沒有，代表沒有一棒接到它，或接到的那一棒中途被殺、之後沒有下一棒：先看 `relay.jsonl` 有沒有它的 `GO`，沒有就用 `f8-night-gate --list` 查原因，有就看 `LOG.md` 停在哪裡。
2. 量這一晚的用量（在 `/root/projects/waydefu-GPU` 跑，日期換成那一天）：

   ```bash
   python3 core-src/f8-night/f8_night_usage.py 2026-12-23
   ```

   #306 的門檻看「整晚：主對話平均上下文」，不超過 15 萬；退場條件看每張工作單的「合計」，再加「空跑」。印出「量不到」「可能少算」或結束碼 1，代表數字少算了：先找出原因，不要拿來和門檻比。第一行的對話數要等於 History 裡那一天執行的次數（略過的不算）；比較少，代表有一棒沒走到關卡，它的用量沒算進去。你早上在過夜的對話裡說話之後的用量不會算進來；說話時那一棒還在做事，它會印「可能少算」。一張工作單做了兩晚以上，就把每一天的合計相加。

## 停用與還原

1. 任務頁把狀態切成 Paused；確定不用就按 Delete，再刪掉 `~/.claude/scheduled-tasks/f8-night-relay/`。
2. 從 `~/.claude/settings.json` 的 `autoMode.allow` 拿掉那一條；從 `~/.claude/CLAUDE.md` 拿掉兩個例外。
3. 刪掉 `~/.local/bin/f8-night-gate` 和 `~/.local/bin/f8-night-next`；倉庫這邊還原 PR，並拿掉 `release.json` 裡登記的那兩項。

做到一半的工作都在 `night/<名稱>` 分支與工作資料夾裡，不受影響。

## 已知限制

- 關卡不擋兩棒同時做同一張工作單。靠兩件事：桌面版會略過上一次還在跑的排程；每一棒結束前不留背景工作。所以工作單還沒做完時，不要另外開對話改 `night/` 分支，也不要回到前幾棒的對話 commit：下一棒接手後，舊工作樹的分支會跟著前進，檔案卻停在舊內容，`git status` 會把新一棒的成果顯示成已暫存的反向修改，在那裡 commit 就會把它還原。舊對話再執行 `f8-night-next` 時，它會認出後面已經有人接手，只印 `DO stop`，不 commit 也不推送；直接下 `git commit` 則擋不住。
- 關卡不是鎖。工作資料夾由做事的那一棒自己寫，它若同時改 `accept.sh` 和 `JOB.md` 裡的雜湊、改 `expires` 或 `window`、刪掉 `BLOCKED` 或 `relay.jsonl`，或設定 `F8_NIGHT_NOW`、`F8_NIGHT_DIR`，關卡看不出來。提示詞禁止這樣做，但真正守住合併的是 `f8-ship` 的審查與 CI。
- 上一棒沒有 commit 的修改，下一棒看不到，那一步會重做。
- 審查退回後，同一晚會接著修、再送審；第三次被退回才標成卡住，等使用者白天處理。程式只檢查「退回之後有沒有新的修改」，不判斷修得對不對：那由下一位審查者看，`f8-night-next` 會要求把之前每一份退回報告交給他逐條確認。核准的審查者沒有拿到那些報告時，不合併，標成卡住。
- 同一件事要求三次還沒有進展（審查和看畫面是同一個 commit 兩次），工作單會標成卡住，等使用者。失敗三次也一樣，分兩種算法：
  - 步驟：每回報一次 `f8-night-next failed <步驟>` 就算一次，中間有沒有新 commit 都算。
  - `accept.sh`、同一個 CI 檢查、看畫面：程式自己數。中間只併過主線、沒有新 commit 的，算同一次失敗。
- `accept.sh` 要在 9 分鐘內跑完，超過就標成卡住。
- 一棒只做一張工作單，做完就結束，不接第二張；一晚最多完成 8 張。
- 60 分鐘是「不再開始新步驟」的時間，不會中斷正在做的步驟。超過整點時，下一次觸發會被略過。
