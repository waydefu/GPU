# 授權範圍

[`LICENSE`](LICENSE)（MIT）只涵蓋本倉庫中 waydefu 原創的程式與文件。

任何衍生自、摘錄自、複製自或用來修補第三方專案的內容，**不論放在哪個目錄、有沒有授權標頭**，都依原專案的授權，不因本倉庫的 `LICENSE` 而改變。這類內容的授權以原專案與檔案標頭為準；下表是目前已知的位置，不保證完整。

| 位置 | 來源 | 授權 |
|---|---|---|
| `core-src/f8-proot-fast/patches/` | [PRoot](https://github.com/termux/proot) 的修補 | GPL-2.0-or-later |
| `core-src/` 根層檔案、`core-src/r7-fatal-propagation/` | [Termux:X11](https://github.com/termux/termux-x11) 摘錄、修補與其測試 | GPL-3.0；檔案另有標頭者依標頭 |
| `core-src/present_execute.c`、`present_priv.h`、`present_vblank.c` | X.Org Server | 檔頭所載（Copyright © 2013 Keith Packard） |
| `core-src/xserver.patch` | 對 X.Org Server 的修補（經 Termux:X11） | 依 X.Org 與 Termux:X11 原授權 |
| `evidence/` 內的原始碼快照、patch 與第三方程式輸出 | 各自的上游 | 依各自上游 |
