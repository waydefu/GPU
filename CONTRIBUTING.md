# 貢獻指南

本倉庫是單人維護的研究紀錄與工具原始碼。歡迎指出錯誤、補充證據或提出小範圍修正；較大的改動請先開 [Issue](https://github.com/waydefu/GPU/issues/new/choose) 討論。

## 開始前

- 現行狀態與已關閉的研究線見 [HANDOFF.md](HANDOFF.md)，限制見 [AGENTS.md](AGENTS.md)。
- `evidence/` 只能新增，不能修改、刪除或改名已發布的檔案；已關閉的目錄也不收新檔。
- 不要提交原始 logcat、金鑰、帶 port 的區網位址或安裝檔。

## 送出 PR

1. 從最新的 `main` 開分支，一個 PR 只處理一件事。
2. 依[治理檢查](docs/governance-checks.md)的「本機先跑」執行檢查；`governance` 通過後才能合併。
3. 寫明驗證方式與裝置。沒有量測的項目寫 `NOT_RUN`，不要寫成 `0` 或 `PASS`。

## 授權

原創貢獻依 [MIT](LICENSE) 授權；衍生自第三方專案的內容依原專案授權，範圍見 [NOTICE.md](NOTICE.md)。
