---
name: proot-kompat-traps-futex
description: 日常 PRoot 追蹤器真正的負擔是 kompat（--kernel-release 啟用）無條件攔 futex/epoll_pwait 等 33 個 syscall 並拿掉 vDSO；proot-fast2 修掉
metadata:
  type: project
---

2026-09-24 查到：proot-distro 帶 `--kernel-release` → kompat 擴充把 futex、epoll_pwait、fcntl、pipe2、openat(exit)… 全加進 seccomp 攔截，
但處理全是 no-op（最高門檻 2.6.29，手機核心 6.x）；還在 execve 後拿掉 vDSO。日常 PRoot ptrace-stop 抽樣：futex 28%＋epoll_pwait 21%。
proot-fast2（`~/build/proot-fast/out2/bin/proot-fast2`，sha 8a30e9d6，= v1 socket 修補＋kompat-lean）：futex 31.6→0.23 µs、epoll 31.9→0.21、
fcntl 63→0.22、vDSO 回來；`PROOT_KOMPAT_FULL=1` 是對照開關。功能 smoke 與 stock 逐字相同。
證據：`evidence/session/proot/PROOT-KOMPAT-OVERHEAD-01.md`；Cursor 實測 PROOT-BENCH-02（判準同 01）。

**Why:** v1（只拿掉 socket 攔截）判 NO_BENEFIT，因為真正的大頭不是 socket，是 kompat 白攔的鎖與事件迴圈。
**How to apply:** 日常切換用 proot-distro 內建的 `PD_PROOT_BIN`（f8desk／f8desk-external），不要替換 $PREFIX/bin/proot。
別刪 `~/build/proot-fast/out2`（loader 路徑編死在那）。相關：[[proot-tracer-saturation]] [[proot-socket-syscalls-trapped]]

PROOT-BENCH-02（20:48）：`PROOT_FAST_NO_BENEFIT (rep02:FRAMES_NOT_WORSE)`——追蹤器 24.7→1.5 s、S −24%、閒置 0.83→0.20 核，但 r02-3-pf 捲動 p95 33.3 ms（高一格）。
日常切換已寫進 f8desk（PD_PROOT_BIN 區塊），`~/.f8-proot-stock` 預設關閉；捷徑 08 開／07 關。

APP-IDLE-01（23:5x）：日常程式閒置 v2 對 P0——chatgpt −50%、chatgptweb −10%、hermes −35%、cursor −58%（16/16 兩兩比較 v2 較低），
但凍結 noise 項使 3/4 NO_BENEFIT → `DAILY_ENABLE false`，日常仍預設原版。chatgpt-web 閒置 ~1 核，ChatGPT 桌面版 0.04–0.1 核。

2026-09-25：使用者已開日常加速版（08）。日常追蹤器 0.36 → 0.013 核（同情境 30 s）、平均 0.28 → 0.004 核（描述性）。切回用 07。

2026-09-25 v5（已設為日常，重開桌面生效；V5-SANITY-01 五個程式正常）：stat 類在 seccomp 進入時由追蹤器代答（省掉離開 stop）：stat −41%、fstat −45%、工作 −29%。arm64 的 newfstatat 在 PRoot 表是 PR_fstatat64（第一版只認 newfstatat 所以沒生效）。

2026-09-25 v6（已設為日常，重開桌面生效）：statx 也在進入時代答（真 statx＋同一個 STATX_SYSCALL 通知）：statx −37%、相對 v5 −16%；smoke 相同、v6b 必紅抓到、五程式正常。
裝置端長測試要 `setsid nohup` 脫離 adb（ADB 常斷）。
