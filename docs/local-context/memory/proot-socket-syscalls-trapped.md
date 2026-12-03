---
name: proot-socket-syscalls-trapped
description: Termux proot 5.1.107.92 起把 send/recv 全攔給單執行緒追蹤器（為了 bwrap netlink）；socket send+recv 慢 35 倍，Electron IPC 全中
metadata:
  type: project
---

2026-09-24 `evidence/session/proot/PROOT-TRACER-OVERHEAD-01.md`：termux/proot commit `4abc88b5c`（2026-05-23，bubblewrap `--unshare-net` 的 NETLINK 模擬）
把 sendto/sendmsg/recvfrom/recvmsg 加進 seccomp 攔截；同批 `064617fa1` 加了 clone/clone3。安裝的 5.1.107.92 包含它們。
PRoot 內實測：socket send+recv 55.5 µs／組 vs 同 socket write+read 1.56 µs。沒有環境變數可關。
本機 bwrap 有裝但看不到在用（Claude Code sandbox 未設、Codex 無 sandbox 設定）。

**Why:** 這是「PRoot 追蹤器滿載」的一個可證明、可修的來源；GPU 專案碰不到它。
**How to apply:** 修法候選：自編 proot 讓 socket／clone 攔截改成 env 開啟（先做成獨立 proot-fast A/B，不動系統 proot）；
量追蹤器要在 PRoot 外抽樣（adb run-as＋Termux python），PRoot 內的量測程式本身會被追蹤而干擾。見 [[proot-tracer-saturation]]。
