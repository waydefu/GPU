# PRoot P00/P01 與 Hybrid 2.0 隔離工程驗收

**裁決：A＝HOLD，不開補丁；B＝GO 保留隔離工程候選，公開發行 NO-GO。** 限本機隔離測試；不觸碰現役部署、上游投稿或公開發行。初始基線及規格沿用上輪，本輪沒有重做 fork 普查。

## A｜PRoot `c0b2d09` 的原生基線

- [固定來源](https://github.com/termux/proot/tree/c0b2d098469a64a88c0a7e240b1a1dc252988cdb)，封存 SHA-256 `192da4ee65a8ee73768069ba232c706f97a2002864e6d29ea35024075529abfd`。Android 16／ARM64，核心 `6.12.23-android16-5-g5a0e85dd9db0-ab14499855-4k`，TermuxService runner 的 `TracerPid=0`，clang 21.1.8、GNU Make 4.4.1、talloc 2.4.3。不是套件發布版、不是現役 Fast9，也不是未獲准更換的 `master`。
- **P00**：`make -C baseline/src -j2 CC=clang`＝0，執行檔 SHA-256 `5ea437e9d22afa93fdc7825e65ec080332894d796f7f1fc8a68c8f9edf75817e`，內建 `process_vm` 和 `seccomp_filter` 都是 yes。封存沒 Git 標籤，這次 binary 的 `--version` 字串是 `5.1.0`，來源以封存 SHA 綁定。第一次樹外相對 make 路徑重複 VPATH，exit 2；在隔離來源樹內改用官方 build 入口後成功，未改 PRoot 源碼。
- **P01**：`proot -v 5 -r / -w <isolated fixture>` 跑相同原生 Termux `find`（144 普通檔案）、`tar`（普通樹封裝，輸出丟棄）、`git status`（合成暫存索引）及 `stat`（同一個自己擁有的檔案），對照不帶相關擴充與 `-0 -l`。全部八次 exit 0。下列是 `sysenter start`／`sysexit end` 記錄數，不是時間效益，亦不是已證可跳過的比例。

| 負載 | 無擴充進入／退出 | `-0 -l` 進入／退出 | `AT_FDCWD`、flags=0 的進入上界 |
|---|---:|---:|---:|
| find | 79 / 0 | 79 / 79 | 66 |
| tar | 239 / 0 | 239 / 239 | 82 |
| git status | 282 / 0 | 282 / 282 | 96 |
| stat | 87 / 0 | 87 / 87 | 86 |

`git` 的 `sysexit start` 280 與 `sysexit end` 282 並不等同，退出表統一採 `sysexit end`；上界沒有推定原始 pathname 為絕對或擴充無工作。固定基線 `src/syscall/sysnums-arm64.h:83` 將 AArch64 系統呼叫 79 轉為內部 `PR_fstatat64`，不是擬議限定的 `PR_newfstatat`；`PR_newfstatat` 在取樣軌跡為零。`src/extension/fake_id0/stat.c:22–79` 會依核心寫回的 UID/GID 判定是否轉譯所有權；Probe 的 `stat -c '%u:%g:%s'` 無擴充回非零 UID/GID，`-0 -l` 回 `0:0`，檔案大小同為 19。不需揭露真實 UID/GID 數值。`link2symlink.c:2284–2340` 同樣需要成功結果及已翻譯路徑才決定後續工作。

**HOLD：**實際存在額外退出，但沒有前置證明指出安全且屬於原核准內部符號的子集；退出後沒觀察到變動也不等於可安全省略。未追加 ABI alias、未改 `fstatat64`、未實作 P02–P07。第二 Android 核心族、Linux x86_64／compat、候選語意／效能／CI 均沒有證據。原 #430 不重投，`statx`、`fstat` 繼續 HOLD。

## B｜獨立候選與安全邊界

隔離分支 `feat/hybrid2-standalone-pilot`，base [`68d60fd097c33f77b198ab567d2e85dddcd8457d`](https://github.com/waydefu/GPU/tree/68d60fd097c33f77b198ab567d2e85dddcd8457d)。程式提交 `a4ab55bb0aa9b268d37d904e788903dd668144e4`（僅本機），位於 `tools/hybrid2-standalone/`；最終內容雜湊 `7583d4093fcd86a873263d17fe90fa1815ec3aaa1754ece72c9a315474845862`（`hybrid2.py`）、`dce1cdf4d30dcd5b3ec17859d08bec9a959c061ac9ce00a1a9799ba99d3f6322`（`install.py`）。沒有搬用權利未明的既有腳本；來源清冊仍不等於經權利人選定公開授權。

僅 `repo_tree_scan` 與字面 `repo_text_search`；原生守護程序、stdio／本機 Unix socket、中繼不走 guest 本地讀。只服務操作員控制的預先批准、不可變且不含敏感資料的快照；政策預設拒絕、各路徑元件固定、禁止跟隨符號連結與穿越不同 mount，保留 F14/F15 的拒絕保護；不實測舊漏洞重現。要求私有 socket 目錄、檔案節點身分與對端 UID 一致。拒絕不換路，斷線不重送。沒有 `git_ro`、regex、遠端、任意命令、auto-start、hook 或常駐整合。

**已獨立複審，不代表安全認證。** Terra 指出路徑來源不可變假設、連線兩側身分、`TracerPid` 單一訊號、EOF 及租約生命週期。固定程式補上綁定私有執行目錄、對端身分雙向驗證、讀取前後檔案指紋及租約清理；正常半關閉（只關輸入）仍須在有界時間送完已受理工作的回覆。同 UID 非隔離。原生判定與唯讀權限位元不是任意平台防護，也不證明同 UID 不能改快照；最終發行仍需要驗證受支援平台及工作模式。Luna A、Luna B 首次獨立複審逾時，B writer 已停止且無落盤改動；主代理接手唯一 writer，Terra 獨立唯讀審查正常結束。未以代理程序啟動或退出取代測試。

## 真實測試與保留的失敗

1. **先紅後綠**：首輪只寫工具測試時因產品不存在 exit 1；隔離安裝測試因尚無安裝器 exit 1。原生第一輪 `O_RDONLY` 開 `/` 遇 Android `EACCES`；改以只穿越祖先的 `O_PATH` 到已檢查目錄，原生重驗通過。首次雙路容量測試輸出錯，根因是 `dup()` 共用目錄讀取位置；每請求從固定根開獨立描述後，雙／四路 600 秒有一組完整通過。獨立審查後因主程式雜湊變更另跑最終候選，不混用先前長測。另新增非私有通訊目錄的拒絕回歸測試；Termux 測試程式的 `umask 077` 原本把測試用 0755 目錄變成 0700，修正測試環境後確定驗到拒絕行為。
2. **Termux native 測試**：從本機候選封存解開再執行 `HYBRID2_TEST_NATIVE=1 python -B -m unittest test_hybrid2.py test_install.py -v`，12/12、exit 0（安裝、防覆寫、可逆回滾、雙工具、拒絕、取消、關閉及 socket 清除）。`git archive --format=tar <source-commit> -- tools/hybrid2-standalone | gzip -n` 隔兩秒重生比較一致，SHA-256 `c9b0b7b5080e5942ff30f2b41d9958b196f72219f6e34fd74bf99b09dea1d403`，**本機審查封存，非 Release**。PRoot 本地 8 過、4 原生限定未跑：加強檔案身分後，guest 直接執行私有開檔引擎可觀察到描述符中繼資料差異，未放寬保護；實際受支援的 guest 中繼到原生由下一項驗證。
3. **模型情境協定（MCP）**：真實 `mcp` Python SDK 2.3.0 經 PRoot 中繼連上 Android native daemon；協定 `2025-11-25`，initialize／list／兩個 call 成功，原生稽核各有一筆 `ok`，traced daemon 負對照 exit 2，清理時 socket 消失。原生另有獨立原始 JSON-RPC 測試器。SDK 初次驗證用錯 Python 欄名（`structuredContent` 而非 `structured_content`），修正載具後重驗；不改協定。這些是協定互通，**AI 未提示工具名稱的自動選用＝NOT_RUN**：沒有兩個已配置的隔離模型客戶端，不借現役設定或其他版本盲測。
4. **容量**：`soak.py --leases 2 --seconds 10` 本機最終候選 10.082 秒，196 次正確回應，峰值 76,433 KiB PSS／9 執行緒／44 FD。`soak.py --leases 4 --seconds 600` 退出 0，600.324 秒、24,420 次回應全正確，595 個資源樣本；峰值 109,552 KiB PSS／14 執行緒／52 FD。兩組測畢所有隔離行程退出且 socket 清除。資源加總含測試程式、守護程序與中繼；取樣無法證明每個瞬間絕不超標，不當成核心硬上限。可核對[去識別觀測資料](../evidence/session/proot/HYBRID2-STANDALONE-ENGINEERING-20261129.json)。
5. **效能不要外推**：在獨立審查修正前一版（`1be29dcd…`）用兩個合成檔案做 10 組交錯 A/B/B/A，資料一致，牆鐘比（PRoot 本地直讀 ÷ 原生經 MCP）中位 `0.639×`、95% 自助抽樣區間 `0.520–0.791×`。這是兩工具熱路徑、單路、未做跨平台的反例，不是代表性 H06，也不借用舊 Hybrid 的加速數字。**不宣稱加速**。
6. **既有治理**：`python3 -B scripts/test-zlogs-safe.py` 6/6、`python3 -B scripts/test-governance.py` 9/9、`python3 -B scripts/test_f8_hybrid2.py` 64/64，exit 0；`bash -n scripts/zlogs-safe.sh`、`python3 -m py_compile patches/run_tiny_pixmap.py tools/hybrid2-standalone/*.py`、`scripts/check-governance.py scan`／`git diff --check` 均有本機證據。這不是遠端 required CI；沒有把 #56 或舊快照的綠燈移用到本分支。

## 驗收矩陣：P00–P07／H00–H08

| ID | 全列狀態 | 已執行／阻擋 |
|---|---|---|
| P00 | PASS | 固定 SHA 封存驗證、Termux 原生，編譯及對照具版本和退出碼。第二設備屬 P01/P05。 |
| P01 | HOLD | 原生 AArch64 觀察支持有額外退出，但實際內部映射為 `PR_fstatat64`，且無前置等價證明；沒有第二核心族。 |
| P02 | NOT_RUN | 閘門未過，無候選。 |
| P03 | NOT_RUN | 無候選可做路徑／flags 回歸。 |
| P04 | NOT_RUN | 無候選或 compat／舊核心授權驗收。 |
| P05 | NOT_RUN | 只做 P01 同機基線；缺候選與第二 Android、x86_64。 |
| P06 | NOT_RUN | 無候選，不跑效能。 |
| P07 | NOT_RUN | 沒有上游候選、CI 或投稿。 |
| H00 | NOT_RUN | 有逐檔來源表；未獲權利人選定授權，平台矩陣尚缺。 |
| H01 | NOT_RUN | 單機原生及 PRoot SDK 結果吻合；保留其他平台及全部裁切邊界待驗。 |
| H02 | NOT_RUN | 合成路徑拒絕、原生與 guest 邊界的局部驗證；缺完整平台/防禦不變量驗收，不允許可變 workspace。 |
| H03 | NOT_RUN | 取消單元、正常終止、缺 daemon 不回退均有結果；沒有跑完所有背壓、斷線前後及重連格。 |
| H04 | NOT_RUN | `2025-11-25` 的 SDK／原始協定實跑；沒有驗完其餘協定或兩個獨立 AI 客戶端的自動選用。 |
| H05 | PASS | 最終程式雜湊上雙路及 600.324 秒四路通過；四路 24,420 次正確、峰值 109,552 KiB／14／52、完全收尾。僅所測 Android 裝置。 |
| H06 | NOT_RUN | 只有小型反例，代表性工作負載、第二裝置、冷／熱及單／2／4 路完整配對未完成。 |
| H07 | NOT_RUN | 本機可重現封存、原生隔離安裝／回滾已過；缺可公開分發授權與完整平台發行驗收。 |
| H08 | NOT_RUN | 無安全／跨平台／授權的全格或發行批准；發行 NO-GO。 |

17 格總計：**2 PASS／1 HOLD／14 NOT_RUN**。有局部驗證或診斷但缺完整環境的格不自動升為 PASS。

## 現役保護與下一道閘門

沒有以候選覆蓋 Fast9+09c、四路日用 Hybrid 或 Stable `:1`。既有 Fast9 二進位檔雜湊前後同為 `4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660`，X11 同一通訊端 inode 前後一致；未改現役客戶端或服務設定。現役不是本輪測試樣本。保留本機 Draft PR 說明與隔離分支，`waydefu/GPU` 是公開倉；本次沒有推送程式、公開開草稿 PR 或向上游投稿。回到決策點：保留 A 的 HOLD；B 先確定出庫權利與支援範圍、補第二 Android／Linux 及 AI 證據；不能以一次本機長測跨過正式發表授權。
