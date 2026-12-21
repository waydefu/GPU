## 做了什麼


## 驗證

<!-- 寫實際跑過的指令與結果；沒量到的寫 NOT_RUN，不寫 0 或 PASS。 -->

```bash
python3 scripts/check-governance.py scan
GITHUB_EVENT_NAME=push GITHUB_SHA=$(git rev-parse HEAD) COMPARE_BASE=$(git rev-parse origin/main) python3 scripts/check-governance.py freeze
python3 scripts/test-governance.py
python3 scripts/check-governance.py syntax
```

## 檢查

- [ ] `evidence/` 只新增；沒有改動、刪除或改名已發布檔案，也沒有在已關閉目錄加檔
- [ ] 沒有 raw logcat、金鑰、帶 port 的區網端點
- [ ] 沒在 Stable `com.termux.x11`／`:1` 做救不回來的事（見 `AGENTS.md`）；有裝置操作或現役部署時寫明授權與範圍
- [ ] 改了 `HANDOFF.md` 就同步手機本機那一份
- [ ] 合併方式：merge commit

CI 綠燈只代表文件與衛生檢查通過，不代表裝置驗收。
