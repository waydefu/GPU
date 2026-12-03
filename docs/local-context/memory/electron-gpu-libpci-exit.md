---
name: electron-gpu-libpci-exit
description: Electron／Chromium 在 PRoot 開 GPU 會死，根因是 ANGLE 載入 libpci 找不到 /proc/bus/pci 就 exit(1)；LD_PRELOAD 藏掉 libpci 即可
metadata:
  node_type: memory
  type: project
  originSessionId: 2662c27a-0cd0-4e4d-862f-534d26ec49e2
  modified: 2026-09-24T05:26:17.695Z
---

2026-09-24 ELECTRON-GPU-PROBE（`evidence/session/gl/ELECTRON-GPU-PROBE-RESULT.md`）：
Cursor（Chrome 144）GPU 程序每次啟動 `exit_code=256`（＝exit(1)），最後一行 `pcilib: Cannot open /proc/bus/pci/devices`。
ANGLE dlopen `libpci.so.3` 列舉 GPU，libpci 預設錯誤處理 exit(1)。與 GPU 驅動無關（Ubuntu Mesa 也一樣死）。
修法：`/root/build/electron-probe/nopci/libnopci.so`（攔截 dlopen，libpci 回 NULL）。加上它＋`/opt/mesa-kgsl` 後，
`--use-angle=vulkan` 回報 Turnip Adreno 840、合成／光柵 enabled。只修 libpci 不換驅動 → llvmpipe，GPU 程序閒置吃約 2.6 核（09-09「空轉」）。

**Why:** 09-09 據此下了「Electron 只能軟體繪圖」的結論，其實是 libpci 與 llvmpipe 兩件事疊在一起。
**How to apply:** 讓任何 Chromium 系程式用 GPU 都要同時帶 libnopci.so 與 mesa-kgsl 環境變數；只帶其一會更糟。
在本機除錯 Electron 時不要用 `$!` 當 pgid，結束後一定要掃一次同設定檔的殘留程序。見 [[mesa-kgsl-ubuntu]]、[[device-run-hazards-20260923]]。
