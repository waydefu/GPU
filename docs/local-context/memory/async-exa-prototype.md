---
name: async-exa-prototype
description: 非同步 legacy EXA 原型（TERMUX_X11_EXA_ASYNC=1）11b3b79 已過正確性與延遲判準；下一步 XFCE 與上屏延遲
metadata:
  type: project
---

2026-09-24：fork branch feat/exa-async-proto-20260923（worktree src/f8-ahb-exa-async），裝置上 11b3b79。
正確性：p_async_oracle 2 seed × G/GA/C 全 0 錯、GA X byte 雜湊 = G、Gate A oracle V3 在 GA 下 PASS。
延遲：solid/copy 64 client p50 GA 為 G 的 19–24%（ASYNC_LATENCY_IMPROVED，判準先凍結）；小操作約等於 CPU，大面積快於 CPU（描述）。
途中抓到並修好：root 當 copy 來源時 CPU 沒等（11b3b79）、PGA-GAP-4（[[pga-gap4-bgra-destination]]）。
XFCE（C0）三方比較：XFCE_ASYNC_IMPROVED 否、CPU_PARITY 否——G/GA 都有 50–450 ms 尖峰，C 沒有；GA 在 XFCE 裡 56% 的非同步操作隨即被 CPU 存取逼回同步。
尖峰強相關於小 pixmap 逐一升級成 AHB 並登記（PGA-GAP-5，每次 XFCE ~2006 次，89% ≤64×64）。709dfac 的門檻實驗（≤64×64 不升級）
讓尖峰消失（p99 9–10 ms、>100 ms 0 次）但凍結判準差 0.145 ms 判 NOT_SUPPORTED。修正方向（小的走 CPU vs AHB 池）待使用者決定。
上屏延遲未量。交接：HANDOFF-NEXT-SESSION-20260924.md。

**Why:** 這是第一個有實測收益的 GPU 路徑改動；判準與限制都寫在設計文件，別擴大解讀。
**How to apply:** 引用數字時註明「client 端延遲」；比較 XFCE 前先凍結新判準。相關：[[sync-exa-latency-decomposition]]
