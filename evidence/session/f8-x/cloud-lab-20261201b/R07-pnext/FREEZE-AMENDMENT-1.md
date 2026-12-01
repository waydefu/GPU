# 增補 1（量測期間；2026-12-01）— 工具錯誤留痕，不改任何判準
1. **bench.py 缺陷**：凍結版 `cmd()` 沒有 `git4p` 分支（回傳 None），`git4p` 第一次執行時 `TypeError: 'NoneType' object is not iterable` 中止，沒有產生資料（`run.log` 有 traceback）。修正：`case in ('git1','git4p')` 共用同一命令（四個獨立 proot 各跑一個 `git status`，由 `one()` 的 `git4p` 分支負責並行）。**只改這一行**；舊版另存 `bench.py.orig-frozen`；新雜湊附加在 `FREEZE.sha256`（舊行保留）。
2. **鎖持有時間**：`stat4` 每區塊約 100 s，我原先把 6 區塊放在一次持鎖內，實際 `stat4a` 持鎖約 10 分鐘（11:13→11:23 UTC），**超過「單次持鎖 ≤5 分鐘」規則**，對在後面排隊的 R01 造成延遲。之後的 `stat4` 改為每次 2 區塊（共 3 次持鎖：`stat4b/c/d`），總區塊數仍為 12（`stat4a` 的 6＋`b/c/d` 的 6）。我已用明確 pid 終止原先 `runall.sh` 尚在排隊的 `stat4b` 工作（pid 31514、19913）。
3. **設計弱點**：區塊起點 `loadavg1>1.0` 即標 `FLAGGED` 並排除；`git4s`／`git4p` 的並行工作自己會把 `loadavg1` 推過 1.0，因此許多區塊被自己的前一區塊「污染」而排除。判決依凍結規則用未標記區塊；**同時**在報告給出「全部區塊」的敏感度，兩者結論不一致時以未決處理。

# 增補 2（探索性、事後；不入 FREEZE 判決）— 機制確認
`git status` 本身用 `core.preloadIndex`（多執行緒 lstat），所以「單 tracee」的 `git1` 在 proot 看來其實是**多個 tracee**（git 的 preload 執行緒）。為確認 PN 在 `git1` 的優勢是否來自此，另跑 `bench_np.py`（`bench.py` 的複本，只把命令改成 `git -c core.preloadIndex=false status`），`git1np` 8 區塊 ABBA，持鎖。這是**看到結果後才設計的探索**，只用於解釋機制，不用於推翻或維持 NO-GO。
