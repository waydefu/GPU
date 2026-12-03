---
name: mesa-kgsl-ubuntu
description: PRoot Ubuntu 程式可用 GPU 了：自編 Mesa 26.0.6（Turnip KGSL+Zink）在 /opt/mesa-kgsl；缺 UBWC 6 修補就會靜默 0 裝置
metadata:
  node_type: memory
  type: project
  originSessionId: 2662c27a-0cd0-4e4d-862f-534d26ec49e2
  modified: 2026-09-24T04:47:06.990Z
---

2026-09-24：Ubuntu 自帶 Mesa 25.2.8 與 termux-glibc 的 mesa-glibc 24.2.6 都沒有 KGSL 後端 → 0 個 Vulkan 裝置、GL 是 llvmpipe。
自編 `/opt/mesa-kgsl`（Mesa 26.0.6，`-Dfreedreno-kmds=kgsl -Dgallium-drivers=zink -Dllvm=disabled -Dglvnd=enabled`，
打 Termux 26.0.6 的 0017／0018／0019 修補）後：Vulkan 看到 Adreno 840、EGL renderer = zink on Turnip。
opt-in 環境變數與細節見 `evidence/session/gl/MESA-KGSL-UBUNTU-BUILD-01.md`；原始碼與編譯在 `/root/build/mesa-kgsl`。

**Why:** 這支手機的 KGSL 回報 `UBWC_MODE=6`，上游 26.0.6 只認 1–4，失敗時 release 版不印訊息、直接 0 裝置——很容易誤判成「PRoot 碰不到 GPU」。
0017 則決定 EGL（Chromium／Electron 用的路徑）會不會退回軟體。
**How to apply:** 升級或重編 Mesa 時一定要帶 UBWC 5/6 支援（或用已含此修正的上游版本）與 0017；用 meson 一律加 `--wrap-mode=nofallback`，否則它會自動下載子專案。見 [[gl-zink-turnip-feasible]]、[[bench-touch-invalidation]]。

2026-09-25：`/usr/local/bin/f8-gpu` 改成這組 mesa-kgsl 環境（舊版指向 Ubuntu Mesa，對 Ubuntu 程式是 0 裝置；備份 `.bak-20260925`），
`f8-doctor` 的 GPU 檢查改用 Ubuntu libvulkan 探測（紅色對照：舊環境同探測回空）。PATH 上的 `glxinfo`／`vulkaninfo` 是 Termux 版，
載入的是 Termux 的 Mesa，**不能當 Ubuntu 程式的證據**——09-06 的「f8-gpu glxinfo = Adreno」就是這樣誤判的。`hermes-gpu` 同日經使用者同意改成 `--disable-gpu`（舊環境本來就是軟體算圖；備份 `.bak-20260925`）。
