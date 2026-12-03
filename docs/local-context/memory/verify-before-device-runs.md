---
name: verify-before-device-runs
description: 使用者要求：裝置判準 run 前先把工具用真實形狀的資料驗完，跑的時候逐 cell 檢查、有問題立刻停；不要再讓整批 15 分鐘的 run 死在工具漏洞上
metadata:
  node_type: memory
  type: feedback
  originSessionId: 2b576e5c-9ca6-4d82-b667-0e3596c80caa
  modified: 2026-09-26T04:26:23.985Z
---

跑任何會占用手機的判準 run（使用者得停用手機）之前，先把工具**用真實形狀的資料**確認完；跑的時候每個 cell 結束就檢查，有問題立刻停 chain，不要等整批跑完才發現。

**Why:** 2026-09-26 GL-PRESENT-01 與 02 各燒掉約 15 分鐘手機時間，結果都是 `GL_PRESENT_INVALID`，原因全是判定器規則漏洞（01：glx-off 的 swapchain 建立匯入被當成上屏；02：vk-off 不連 X、空直方圖被當成缺檔）。
自我測試只用我自己假設的合成資料，所以漏掉；拿前一批真實 cell 重播判定器就能事先抓到。使用者原話：「先確認完再跑，或跑時檢查，不要每次都浪費一堆時間」。

**How to apply:**
- 凍結前：判定器至少在一份真實 cell 上重播（沒有就先跑短 dry，並讓 dry 涵蓋每一種 segment 類型）；合成測資要照真實觀察建（例如 offscreen 程式沒有 X 連線）。
- 新加或改過的裝置端 shell 函式，要先用真的 adb 呼叫一次（不需要 X3 的部分可以單獨 source 出來跑）。
- chain 每個 cell 結束立刻做 cell 級檢查（segment 有效性＋工具條件），不過就 `CHAIN_STOP`，不要繼續跑後面的 rep。
- 相關：[[gl-present-paths-on-x3]]、[[device-run-hazards-20260923]]。
