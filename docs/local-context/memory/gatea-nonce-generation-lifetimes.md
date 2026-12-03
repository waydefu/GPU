---
name: gatea-nonce-generation-lifetimes
description: Gate A 的 (sessionNonce, generation) 兩半生命週期不同，且有兩個獨立的 tuple 權威
metadata:
  type: project
---

2026-09-21 R9 DESIGN FREEZE Q3 source trace（tree `f8-ahb-gatea-r7-p1-arm` @ `14caa7b`）
的結論。PR #7 的設計沒寫這件事。

**兩半的生命週期不同：**
```
sessionNonce  一個 X process 一次   InitOutput.c:523-525 (getrandom)
              沒有任何路徑會重新 roll。clean close 把它歸零（InitOutput.c:3335），
              之後 Gate A 在該 process 內永久死亡 —— 因為 lorieActivityConnected()
              被 sessionNonce != 0 擋住（InitOutput.c:567），再也進不去。
generation    一次 Activity share 一次，1-based、單調遞增
              唯一 allocator 是 lorieActivityConnected()（InitOutput.c:584-586）
              UINT64_MAX 時飽和成永久停用，不 wrap（InitOutput.c:580-582）
```

**兩個獨立的 tuple 權威（這才是 R9 真正要設計的東西）：**
```
權威 1  shared mapping  state->gateA.{sessionNonce,generation}    X 寫
權威 2  renderer 本地    gateABound{Nonce,Generation}              activity.cpp:137-139
        只在 EVENT_SHARED_SERVER_STATE 時 latch 一次（activity.cpp:504）
```
**renderer 的 admission 一律比對自己 latch 的那份，從不比對 shared field**
（renderer.cpp:494 / 767 / 851 / 1735 / 1777 / 2446）。

**Why:** 危險窗口就在 `InitOutput.c:586`（shared 被 bump）到 `activity.cpp:209-211`
（renderer 才 latch 新 tuple）之間 —— 這段時間兩個權威不一致。

**Q5 已經證明這個窗口對 READY imports 不可利用**（2026-09-21 source trace）：
`lorieGateAImportBusy()` **有**把 `gateAReady[i].occupied` 算進去（renderer.cpp:292），
所以 stale READY 上的 rebind 是 `r-rebind-busy` **fatal halt**（activity.cpp:204-207），
不是無聲通過。加上 draw-time lookup 會跳過 tuple 不符的 entry（renderer.cpp:857）、
retirement 要求 exact (id, nonce, generation)（renderer.cpp:718-720）、
X 端每次使用都重驗 tuple + REG_READY + fingerprint（InitOutput.c:2695-2699）。
§8.2 把 Q5 叫做「最危險的 UAF 面」**沒有 source 支持**。

真正的殘留是**生命週期洞、不是 UAF**：`gateADestroyReadyImport()`（renderer.cpp:444）
只有**一個** caller（renderer.cpp:783，UNREGISTER handler）。其他所有出口都靠 process
死掉回收 GL objects。這是 Q10（same-process reset）的第二個硬限制。

**陷阱：** re-share bump 會把 `generationFatal` 清回 0（`lorie.h:505`，
`lorieGateAProtocolInit` 順手清掉 firstFailedSerial／firstFailureCode／fatalReason）。
所以「bump 之後沒有 fatal」什麼都不能證明 —— 真正擋住舊世代的是 generation 數字本身，
不是 fatal flag。

**How to apply:** 任何 R9 packet 要製造 generation boundary，只能去驅動
`lorieActivityConnected()`（沒有別的 allocator）；而且證據必須同時記下**兩個權威**的
tuple，不能只記 shared 那組。Q10（same-process reset）已被這份 trace 預先回答：
clean close 之後不寫新 code 就不可能 reset。

相關：[[gatea-only-accelerates-pictopover]]、[[master-plan-version-authority]]
