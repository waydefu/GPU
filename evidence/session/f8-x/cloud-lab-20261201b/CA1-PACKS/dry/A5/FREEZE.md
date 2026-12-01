# DP-CA1a FREEZE（範本；ET-07、V2：f8-offload 派送分解）
# 在看到任何資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 ca1a-judge.py 依本檔計算；看到資料後不得修改。

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：電源模式＝平衡；Stable `:1` PID＝（記錄，結束時再核對不變）；現役 f8-offload／f8-shard／shard-daemon／shard-run 的 sha256＝（記錄，結束時核對不變）

## A. 參數與門檻（runner 以 freeze_num 讀；缺一即停）
CA1A_N=6                    # ABBA 輪數；每輪 v1i 兩個有效樣本（共 ≥60）
CA1A_ROUNDS_PER_CELL=3       # 每個 cell 的輪數
CELL_TIMEOUT_S=120           # 單格逾時；逾時先送 SIGQUIT
CA1A_STOPS_N=4               # 介面 tracer stop 數的標記法樣本數（每臂）
CA1A_RED_N=2                 # 應紅對照（移除 S3 的 arm）的輪數
CA1A_MIN_VALID=8            # 有效 v1i 樣本下限（五段齊全且單調）
STAMP_OVERHEAD_MAX_MS=40     # |median(v1i 牆鐘) − median(v1p 牆鐘)| 上限（時間戳本身的擾動）
CLOCK_STEP_MAX_MS=2          # cell 期間 EPOCHREALTIME 與 CLOCK_MONOTONIC 的差上限；超過該 cell 作廢
CHOREO_FRAC=0.5              # (S2−S1 + S5−S4) / (S5−S1) ≥ 此值 → 編舞主導
HANDOFF_FRAC=0.5             # (S3−S2) / (S5−S1) ≥ 此值 → 交接（daemon／am／新 tracer 啟動）主導
AM_SHARE_MIN=0.5             # 走 am 後備路徑（VIA=am*）的樣本占比 ≥ 此值，且交接主導 → Android 專屬轉向
ORPHAN_GRACE_S=5             # 收尾中的 tracer 的寬限（秒）；之後仍存在才算孤兒（失去 tracer 的程序會空轉）
CLOUD_DRYRUN=1               # 裝置必須為 0；1 只在雲端乾跑（會讀 cloud.env，已被雜湊釘住）

## B. 判讀（ca1a-judge.py，先寫死）
- 每個 v1i 樣本必須同時有 S1..S5 且 S1≤S2≤S3≤S4≤S5，否則該樣本作廢；cell 的牆鐘跳動超過 CLOCK_STEP_MAX_MS 該 cell 作廢。
- **INVALID（整包）**：有效樣本 < CA1A_MIN_VALID；應紅對照（移除 S3 的 v1x arm）產生任何「五段齊全」的樣本（代表判讀看不見缺段）；時間戳擾動超門檻；`orphan-check` 發現失去 tracer 的程序（先清除再回報，原判決作廢重跑）。
- **HANDOFF_DOMINANT+ANDROID_AM_PATH**：交接段占比 ≥ HANDOFF_FRAC 且 am 占比 ≥ AM_SHARE_MIN → D1 轉向該 Android 專屬項，v2 不進 V3。
- **HANDOFF_DOMINANT**：交接段主導但不是 am 路徑 → v2 仍進 V3，但 V3 必須檢查其直接 fork 是否消除該段。
- **CHOREO_DOMINANT**：編舞占比 ≥ CHOREO_FRAC → v2 進 V3。
- **MIXED**：其餘 → v2 進 V3。
- 同時報告：介面 tracer 每條指令 sysenter stop 數（v1p、v1i 的中位數），各段 p50。
- **重跑**：只限基礎設施造成的 INVALID（逾時、溫度或記憶體中止、雜湊不符、孤兒）且為新 attempt、新 job、新 FREEZE；原判決保留。

## C. 檔案雜湊（guard_init 逐一驗證；由 ca1-freeze-fill.sh 計算後填入；`run-copy-l2s.sh` 內容含過濾後的 tracer 環境，**不發布**）
INPUT_SHA256=2eebc19491c70a06845dbd5a53dc98b5b3f73b9b7ff3df2214efec72f4ba8e79  dp-ca1a-run.sh
INPUT_SHA256=1a4f9c24d3bf49099a83eee80887898c2ee14a46c2d62254f3361a6f73df68b5  f8x-guard.sh
INPUT_SHA256=b89aca0fddbbe59cfa72349fbf173d94790d5a77d6dda76e9a420b0800658afb  ca1-gen.py
INPUT_SHA256=409eb7b0500ed1dc843ad3bccb1653e1b8216b73b18bf3f109762ddda611be4c  ca1a-guest.sh
INPUT_SHA256=1c68b634e9203f9a431c38f4086c17e2cce49ad73e8fa67701531028c7c5a544  ca1a-stops-guest.sh
INPUT_SHA256=372e6515818cb953650ef3871517f61668410db1774b7f6cef3c42e3838f2805  ca1a-judge.py
INPUT_SHA256=c76a81f174f5962ab6aba799566b6fd4568f6556bddddf4798f5c162bc8c4302  count-stops.py
INPUT_SHA256=1818e5593d723d2fbe5aabcdd9b8421e380d8f143ccec9acaa18a8895a4d1888  monots.c
INPUT_SHA256=e0640953ebbb9b2bbccc5f0c5f47b2cebbf111be86e88b2811e6a4b9ff5b5b88  src/f8-offload
INPUT_SHA256=7158e011aa07db1c4b5031dd64b3e2529e6aace3c99445768bda830d96fa2e3d  src/f8-shard
INPUT_SHA256=03a249873b4e29a04546d78ab96fbb1a4b4f04330f104c168dcbc9d490a35955  src/shard-run.sh
INPUT_SHA256=8becae04d2d1e58b544727741f87b6af8fd7d72a230d56dd138ab63af9bd2c87  src/shard-daemon.sh
INPUT_SHA256=f65bb7f159b4906092e57f82a18b7f921f028b87456de6d966aafc4bbb5488c6  run-copy-l2s.sh
INPUT_SHA256=923d4d13f1acc8009d76504da5aa3e6150247bc333a75a855f17257ddb4334c3  out8/bin/proot-fast8

## D. 已知限制（不是門檻）
- 時間戳用 bash 的 `EPOCHREALTIME`（CLOCK_REALTIME，µs）而非直接的單調時鐘（在不增加 exec 的前提下）；以 cell 前後的 `monots`（CLOCK_MONOTONIC 對 CLOCK_REALTIME）差檢查跳動。每個時間戳是一次 `printf >>`，其擾動由 v1p 對照量出。
- 只量 `true`；輸出轉送階段（S4→S5）對大輸出會不同。
- caller tracer 是 job 內的 fast9+09c 副本（`run-copy-l2s.sh`），其 L2S 是 job 私有；f8-shard 副本以 `F8X_ROOTFS` 取 rootfs（只改副本，diff 在 `ca1/*.diff`）。
- 裝置上 `am` 後備是否被走到由 VIA 時間戳記錄；daemon 熱／冷的差異由樣本內的 VIA 區分，不另設冷啟動 cell（若要量冷路徑，需另案：先停 daemon）。
CA1A_N=1
