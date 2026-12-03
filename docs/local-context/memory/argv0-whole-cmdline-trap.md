---
name: argv0-whole-cmdline-trap
description: "termux-x11（Stable 與實驗版）和 Claude Desktop 把整串命令列（空格分隔）塞進 argv[0]；用 NUL 分隔比對 /proc/*/cmdline 會永遠找不到"
metadata:
  node_type: memory
  type: project
  originSessionId: d0354b1c-856f-4dd6-8246-700fb7b116c8
  modified: 2026-09-25T06:20:45.367Z
---

2026-09-25 實測：`/proc/<pid>/cmdline` 對這些程序是「一整串帶空格的字串＋一堆 NUL 補位」，不是一個參數一段 NUL：
- Stable X：`termux-x11 com.termux.x11 :1 -legacy-drawing\0\0\0…`
- 實驗 X3：同一種寫法（`termux-x11gpu com.waydefu.x11gpu :3 …`）
- Claude Desktop 主程序：`/usr/lib/claude-desktop/claude-desktop --password-store=… --ozone-platform=x11\0`

`v6_probes.x3_pid` 一開始用 `startswith(b"termux-x11gpu\0com.waydefu.x11gpu\0:3")`，在裝置上會永遠找不到 X3，
Part B 每一格都會 INVALID；是在主機上用 test-mode 跑時發現「Claude 沒在跑、x1 找不到」才抓到的。

**Why:** 主機上沒有 X3，只用 NUL 格式的假資料測，永遠綠；bug 要到裝置才會爆。
**How to apply:** 比對命令列一律先 NUL→空格（跟 runner 的 `tr '\0' ' '` 一樣），再比「前綴＋空格或結尾」（`:3` 不能吃到 `:30`）；
取執行檔路徑用 `text.split(" ",1)[0]`。現成函式 `tests/xfce_v6/v6_probes.py` 的 `cmdline_text()`／`find_pid()`，測試 `test_proc_match.py`。
測試資料兩種格式都要放。相關：[[x3-must-run-untraced]]、[[device-run-hazards-20260923]]。
