# 現役 zip 對標籤 `v5.1.107.92` 的整棵樹比對（2026-12-01，手機本機，唯讀）

`13-DEVICE-RUNBOOK.md` §5 第 2 項的替代做法：比對 `deploy-proot-candidate.sh` 的 `BASE_ZIP` 與 git 標籤 `v5.1.107.92` 的整棵原始碼樹，相同就讓首輪 DP-EXITKILL 的 `D4 PASS` 直接適用。

- zip：`~/build/proot-fast/proot-5.1.107.92.zip`，sha256 `29385d1ddb619a9c4449ab512bfd55032034b22f724ddf98fc95ff300ea32135`。
- 標籤：本機 `src/termux-proot-upstream` 的 `v5.1.107.92` → `7266fb3e8516535682f5a9c8f3a7e70f6506eddb`。這就是首輪 DP-EXITKILL A3 用來建置的 commit。
- 方法：見 `compare.sh`。zip 用 `unzip` 解開，標籤用 `git archive | tar`，再逐檔算 sha256，並比對路徑、類型與執行位元。

## 結果

**完全相同**：
- 兩邊都是 316 個檔案，逐檔 sha256 完全一致（清單見 `tree-sha256.txt`；兩邊清單的 sha256 都是 `8aa16c1a…`）。
- 路徑與類型（目錄、檔案）一致，兩邊都沒有符號連結。
- 執行位元一致：兩邊都只有 2 個檔案有執行位元。
- 唯一的差別是解壓後的目錄與檔案權限（例如 700 對 755）。這來自兩種解壓方式的 umask，不是原始碼差異。

## 結論

首輪 DP-EXITKILL A3 用標籤建置的基準版與 EXITKILL 版，原始碼和用現役 zip 建置的完全相同，所以首輪的 **`D4 PASS` 直接適用於現役來源**。依手冊，DP-EXITKILL v4 可以不跑。這仍然只是實驗判決，部署提案 A 需要另行授權。
