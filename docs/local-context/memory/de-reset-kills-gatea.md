---
name: de-reset-kills-gatea
description: 最後一個 X client 離線會觸發 DE_RESET，靜默且永久地殺掉該 X process 的 Gate A
metadata:
  type: project
---

2026-09-22 R9 DESIGN FREEZE Q10 source trace（tree `f8-ahb-gatea-r7-p1-arm` @ `14caa7b`，
含 vendored xserver）。**這條沒有任何 log 會告訴你。**

**最後一個 X client 離線 → Gate A 在該 X process 內永久死亡，而 X 還活著繼續服務新 client。**

鏈條（每一環都可證）：
```
1 沒有傳 -terminate（start-x3.py:15 → f8-x11gpu → Loader ":3"；
  CmdEntryPoint.java:41/:166 原樣轉交 argv）
  → dispatchExceptionAtReset 維持預設 DE_RESET（xserver/dix/dispatch.c:3480）
2 dix/main.c:325 無條件呼叫 CloseScreen；只有 ddxGiveUp 與迴圈 break 受
  DE_TERMINATE 管（:347、:353-356）
3 lorieCloseScreen 就是安裝的那個 hook（InitOutput.c:1461）→ gateACloseGeneration()（:1240）
  → sessionNonce = 0（:3335）
4 迴圈沒 break，回頭跑 OsInit → OsVendorInit（dix/main.c:151；os/osinit.c:317）
  → 卡在 `if (lorieScreen.stateFd != -1) return;`（InitOutput.c:494-495）
  → 不重建 region、不 memset、不重抽 getrandom
5 lorieActivityConnected 被 sessionNonce != 0 擋住（:567）→ 永遠進不去
```

**Why:** nonce 的配置在 `OsVendorInit` 裡而**不是**在 `InitOutput` 裡，而 DE_RESET 只重跑
`InitOutput`。症狀看起來就只是「Gate A inactive」，沒有 fatal、沒有任何一行 log 說明原因 ——
跟環境限制或 flag 沒開完全無法區分。

**上游已核對（2026-09-22）：** 官方 X.Org `Xserver(1)` man page 寫明
`-terminate` 是「causes the server to terminate at server reset, instead of
continuing to run」、`-noreset` 是「prevents a server reset when the last client
connection is closed」—— 也就是**「reset 後繼續跑」是有文件的預設值**，`-terminate`
要自己加。Debian 打包的 xorg-server 2:21.1.24-1 裡 `dispatchExceptionAtReset = DE_RESET;`
也在 `dix/dispatch.c:3480`，跟 vendored 樹同檔同行。termux-x11 的 `patches/xserver.patch`
雖然有改那四個檔，但**完全沒有** DE_RESET／DE_TERMINATE／terminate／noreset 任何字樣。
觸發點：`dix/dispatch.c:3569` `CloseDownClient()` → `ShouldDisconnectRemainingClients()`
→ `SetDispatchExceptionTimer()`。

**R8 為什麼沒中（2026-09-22 已查證）：** fixture 不是單純 exit —— 它送一個自訂 X request，
server 端直接呼叫上游的 `GiveUp(0)`（`lorie_r8_test.c:341-342` → `os/utils.c:426-430`
→ DE_TERMINATE），搶在預設 reset 之前。十格 PASS 證據全部 `x_pre_cleanup=DEAD` +
`NO_X3_RESIDUE`（DE_RESET 會讓 X **活著**）。**既有 R8 證據乾淨，不用重判。**

**How to apply:** 任何「Gate A 沒作用」的觀察，先排除這條再去查別的。
**R8 的免疫是 fixture 設計的意外，不會自動延續到 R9** —— 任何正常 exit 的 R9 fixture
都會丟掉最後一個 client 而觸發 DE_RESET。

**已決策（2026-09-22，D-01 = ACCEPTED）：用 `-noreset` 起 X。** 不是 `-terminate`。
`-noreset` 把 `dispatchExceptionAtReset` 設成 0，最後一個 client 離線時不 reset，
Gate A 留著；`-terminate` 會在最後一個 client 離線時直接結束 X，那會把 R9 的前提
（X 活過 client）整個毀掉。R9 兩格都是靠 `-noreset` 跑出來的，runner 在 cell 開始前
會檢查 `/proc/<x_pid>/cmdline` 真的有這個 flag，沒有就 refuse。
啟動器：`evidence/session/gate-a-a1/p2-runtime-phase1/runner/start-x3-noreset.py`。

Q10 據此對 D-01 提出 DESIGN_REQUIRED，現已結案。這也修正了 Q3 原本
「clean close = X server shutdown」的說法。

相關：[[gatea-nonce-generation-lifetimes]]、[[r9-obs-terminal-one-shot]]、[[gatea-no-reachable-generation-boundary]]、[[r9-complete-2-of-2]]
