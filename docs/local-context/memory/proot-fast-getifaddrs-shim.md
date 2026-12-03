---
name: proot-fast-getifaddrs-shim
description: proot-fast 讓 getifaddrs 失敗（Node networkInterfaces 丟例外、zeroconf/ip 壞）；/etc/ld.so.preload 的 f8ifaddrs 後備修 Node/C，Python ifaddr 仍壞
metadata:
  type: project
---

2026-09-25：日常切到 proot-fast2 後，rtnetlink 模擬半套（socket 被換成 AF_UNIX、收發不再被攔）→ getifaddrs EINVAL。
Android 連讀 netlink 都拒（v3 實驗 EACCES），所以不能靠真 netlink。修法：`/usr/local/lib/libf8ifaddrs.so` 經 `/etc/ld.so.preload`，
真的失敗才用 SIOCGIFCONF 組 IPv4 清單；Node 恢復、smoke 同環境有無 shim 相同。Python `ifaddr`（zeroconf）仍失敗（ctypes 繞過 preload）。
證據 `evidence/session/proot/PROOT-FAST-NETLINK-01.md`。

**Why:** 功能 smoke 沒測網路介面列舉，回歸是使用者換日常後才被 mdns 探測撞到。
**How to apply:** proot 相關修補的 smoke 要加 `node -e os.networkInterfaces()` 與 `ip addr`；還原刪 /etc/ld.so.preload。
ADB 探測 mdns 失敗時：UDP connect 取 IP＋掃 30000–50000 埠（見 [[device-run-hazards-20260923]]）。相關 [[proot-kompat-traps-futex]]
