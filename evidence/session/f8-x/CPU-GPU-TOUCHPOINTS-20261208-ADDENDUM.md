# CPU 與 GPU 接點：補記（2026-12-08 晚）

接續 [`CPU-GPU-TOUCHPOINTS-20261208.md`](CPU-GPU-TOUCHPOINTS-20261208.md)。原檔不改，這裡補兩件當時還沒有的事。

## 一、守門 hook 已部署

使用者於 2026-12-08 晚執行 `core-src/claude-hooks/f8-redline-rs/install.sh`（原始碼為 [#134](https://github.com/waydefu/GPU/pull/134) 合併後的 `main`）：

- 安裝時的測試：cases 282／282、client cases 108／108；差分測試 seed `106143306`，4,374 筆輸入，0 個不一致。
- 安裝結果：binary SHA-256 開頭 `5b9e49cf331c9f4d`，參考用 `f8-redline.py` 開頭 `7fe54fb594dfb94c`。

安裝後把六條指令的文字直接餵給已安裝的 binary（不執行指令本身），判定如下：

| 指令 | 判定 |
|---|---|
| `DISPLAY=:1 glxgears` | deny |
| `f8-gpu vkcube`（沒指定 DISPLAY） | deny |
| `DISPLAY=:1 xkill -id 0x1` | ask |
| `DISPLAY=:1 setxkbmap us` | allow |
| `DISPLAY=:1 xinput list` | allow |
| `DISPLAY= f8-gpu vulkaninfo --summary` | allow |

## 二、Stable `:1` 的 X 延伸功能（原檔第八節「沒量到的」第二項）

以 `xdpyinfo` 與 `xrandr -q` 唯讀查詢，沒有建立任何 GL 或 Vulkan context：

- X.Org 21.1.99，螢幕 1920×1080、59.96 Hz、depth 24。
- 延伸功能共 23 個：BIG-REQUESTS、Composite、DAMAGE、DOUBLE-BUFFER、**DRI3**、**GLX**、Generic、MIT-SCREEN-SAVER、**MIT-SHM**、**Present**、RANDR、RECORD、RENDER、SHAPE、SYNC、X-Resource、XC-MISC、XFIXES、XINERAMA、XInputExtension、XKEYBOARD、XTEST、**XVideo**。
- MIT-SHM 版本 1.2，shared pixmaps: yes。

判讀：`:1` 雖然以 `-legacy-drawing` 啟動，仍然宣告 DRI3 與 Present。這只代表 X server 會回應這些協定；GPU client 實際在 `:1` 上能不能上屏、成本多少，沒有量過，而且屬於紅線內的 GPU 實驗，不在 `:1` 上試。
