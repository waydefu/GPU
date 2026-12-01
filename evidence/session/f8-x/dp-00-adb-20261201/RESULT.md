# DP-00 ADB `getprop` 補跑（第二輪，2026-12-01 深夜，手機本機，唯讀）

- 依據：`13-DEVICE-RUNBOOK.md` §5 第 4 項。使用者確認後，先開無線偵錯再執行。
- 方法：依 `ADB-CONNECT.md`，先起獨立的 `-L tcp:5038 server nodaemon`，以 `-H 127.0.0.1 -P 5038` 連手機的 Wi-Fi IP 加 `f8-adb-port` 找到的埠，核對 `get-state=device`、`ro.product.device=myron` 後只讀 `getprop`，最後 `kill-server`（server rc 0）。沒有碰 5037。
- 端點不發布，`run.log` 已遮蔽。前兩次嘗試失敗，都是腳本錯誤（連 127.0.0.1、沒有先起 server），沒有讀到任何屬性。

## 結果（`getprop-hv.txt`，16 行）

- `ro.boot.hypervisor.version=gunyah`
- `ro.boot.hypervisor.protected_vm.supported=true`
- `init.svc.virtualizationservice=stopped`
- 沒有 `ro.boot.hypervisor.vm.supported`（非受保護 VM）。

另有一行 MIUI 的雜湊屬性（`…uncrypt`）看起來像機器識別值，發布時已濾掉。

這只是 H-O8 與 H-AVF 的旁證：系統確實跑在 Gunyah 上，而且只支援受保護 VM，跟 2026-11-30「AVF 被 Gunyah 擋」的結論一致。它不決定 H-O8。
