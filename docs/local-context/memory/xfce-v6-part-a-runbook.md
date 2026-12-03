---
name: xfce-v6-part-a-runbook
description: XFCE-V6-BASELINE-01 Part A 進行中的步驟與進度（跨桌面重開接手用）；使用者只負責重開後打開 Claude 叫我
metadata:
  node_type: memory
  type: project
  originSessionId: d0354b1c-856f-4dd6-8246-700fb7b116c8
  modified: 2026-09-25T06:55:08.130Z
---

2026-09-25 使用者選「放養」：Part A 三格由 Claude 在日常桌面內自己跑；使用者只在桌面被關掉後用「F8 工作站」開回、打開 Claude（keyring 密碼）、叫我繼續。
凍結依據：`evidence/session/xfce-v6/XFCE-V6-BASELINE-01-FREEZE.md` §6、§9 偏差 3、補充 7。

每一格的步驟（照順序，一格做完才下一格）：
1. 先確認 `/proc/self` 的 TracerPid → exe sha：v6 格要 `2d5596dc…`，stock 格要 `ea47e17d…`（不對 → 沒切成功，先別跑）。
2. 前提：Claude 開著；Cursor／Hermes／其他 Electron 都沒開；MemAvailable ≥ 4500；ADB 連上（重探 endpoint；PRoot 內起 adb server 要 `ADB_VENDOR_KEYS`）；螢幕亮、不鎖。
3. 跑（約 5 分鐘，手機不碰）：`python3 src/f8-ahb-exa-async/tests/xfce_v6/daily_sampler_v2.py --kind <v6|stock> --out evidence/session/xfce-v6/part-a/<格> --serial <SERIAL> --close-launched`
4. 驗該格：`xfce_v6_judge.py` 的 `capture_a(<dir>, kind)`；無效可補跑 1 次（`<格>-r1`），原目錄保留。
5. 換下一格：stock 格前 `touch ~/.f8-proot-stock`；回 v6 前 `rm ~/.f8-proot-stock`（Termux home `/data/data/com.termux/files/home`）；
   再經 `tests/xfce_v6/untraced_run.sh` 用 TermuxService 跑 `/data/data/com.termux/files/usr/bin/f8stop`（會關掉 XFCE＋Stable X，也會關掉我）。
   關之前先把「下一格是哪一格」更新到本條的進度欄。
6. 三格都有效後：`xfce_v6_judge.py part-a part-a/v6-1 part-a/stock-1 part-a/v6-2 [slot=dir]`，結果寫進凍結文件的結果段、推 PR。
   最後確認 `~/.f8-proot-stock` 不存在（停在 v6）。

進度（2026-09-25 16:53 **Part A 已結案**）：
- v6-1 有效 E=48；stock-1 有效 E=148；v6-2 INVALID（觸控 533）保留；**v6-2-r1 有效** S1=13、S2=1、S3=0、E=14（補跑已用掉）。
- 判定 `part-a/part-a-judge-r1.json`：**JUDGED**；A0 `CONTROL_REPRODUCES`、A1 `DAILY_STUTTER_REMAINS`（max E_v6 48 > 37）、A2 `X_SERVER_STALLS_PRESENT`（v6-1 S3=1）。
  舊 `part-a-judge.json`（INCONCLUSIVE）原樣保留。結果寫在凍結文件 §10（只追加），PR waydefu/GPU#30。
- 描述：S2 57→1/1（X 往返卡頓幾乎消失）；剩下的 E 幾乎全是 S1（fstatat >100 ms），getppid p99 6 µs → 不是整機滿載，原因未量。
- `~/.f8-proot-stock` 不存在，日常停在 v6。**本條不再有下一格**；Part A 不得再補跑。

**Why:** 每次切換都會關掉 Claude，接手的 session 要能只靠這條就知道做到哪。
**How to apply:** 使用者說「繼續」且這條進度未完成 → 從「下一格」接著做；每做完一格就更新進度欄。相關：[[latest-handoff]]、[[mainline-priority-20260925]]、[[argv0-whole-cmdline-trap]]。
