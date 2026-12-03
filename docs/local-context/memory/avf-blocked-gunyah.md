---
name: avf-blocked-gunyah
description: F8 Ultra 跑不了 Android 16 Linux Terminal／AVF 一般 VM：Gunyah 只開受保護 VM（2026-11-30 實查）；小米韌體不改就沒解
metadata:
  type: project
---

2026-11-30 在 PRoot 內用 `/system/bin/getprop` 實查（25102PCBEG、SM8850、Android 16）：`ro.boot.hypervisor.version=gunyah`、`ro.boot.hypervisor.protected_vm.supported=true`、`ro.boot.hypervisor.vm.supported` 空白。系統其實有 `/apex/com.android.virt`（crosvm、virtmgr、`priv-app/VmTerminalApp`），但 Linux Terminal 要非受保護 VM，Xiaomi 17 Pro（同晶片）實測報「non-protected VMs are not supported」。同晶片的 RedMagic 12 Pro 可以，所以是廠商韌體決定。

**Why:** 真 VM（原生 syscall、真核心）是唯一能整個甩掉 ptrace 的路，查過就不要重查。
**How to apply:** 不 root 無解；HyperOS 大改版後只要重跑一次 `getprop ro.boot.hypervisor.vm.supported`，變 true 再評估。下一階段改走「熱路徑去 ptrace」，見 [[user-goal-unleash-phone]]、[[research-sheet]]。
