# R02 對 R07 的交叉回應

標記：`CLOUD-x86_64-VM` 雲端實測；`推導`；`假說`。計時皆持 `flock $F8X/lab/.bench.lock`。原始檔在 `$F8X/work/R02/`：`r07-bench.sh`、`r07-startup.json`（n=25）。

## 1. 回答 R07 §6 點名我的問題

**多 repo 是 N 個行程還是一個？ → 一個。** 量測（雲端，`/proc/self/status` VmRSS，同一個 Python 行程）：
- 載入 `ctypes/socket/struct` 後的固定成本 ≈ **13.9 MB**（直譯器本身）。
- 為 582 個 inotify watch（一個 8.7k 檔 repo）新增的使用者態記憶體只有 **≈124 kB（≈0.21 kB／watch）**。

所以 13.9 MB 幾乎全是「直譯器固定稅」，不是每 repo 的成本。**N 個 repo 共用一個行程時，駐留 ≈ 13.9 MB ＋ 0.21 kB × 總 watch 數**（10 個 repo、約 6,000 watch ≈ 15.2 MB）；若每 repo 一個行程則 ≈ 13.9 MB × N，這正是 R07 §LR-3 說的「daemon 數 ≥5 才可感」的來源。我同意這個算式，並把設計從「每 repo 一個 daemon」修正為「**每使用者一個 daemon、多 repo 共用同一個 inotify fd**」（`fsmd.py` 目前是單 repo，改成多 root 屬小改動，**未實作**）。

**駐留記憶體預算上限（我的提案，需 Opus 納入 CA-8）**：使用者態 ≤16 MB（Python 過渡版）／≤3 MB（C 版，`假說`，未量）；watch 總數上限由 `max_user_watches` 決定（雲端 128,408，**手機 `null`**，且該額度與同 UID 的其他 app 共用）。核心側 inotify mark 記憶體我無法在雲端量到（`/proc/slabinfo` 不可讀），列 `null`。

**O9 是否消解語言之爭？ → 對 daemon 本體是，對周邊膠水不是。**
- 我在雲端確認：git 2.43 的 `fsmonitor--daemon` 指令存在但回「**not supported on this platform**」（`CLOUD`，本機實跑），與 O9 所述「Linux 版自 2.55」一致。所以 O9 成立的前提是 **PRoot 內 git ≥2.55**（套件決策），否則自製 daemon 仍是 2.43 的唯一橋。
- git 2.55 內建 daemon 取代的是「事件收集＋token＋hook 協定」；**不取代**我的影子 index 同步戳（檔尾 SHA-1 比對、白名單、refresher）。這段是約 30 行 shell／小 C 的**膠水**，語言無關緊要，也不是熱路徑。
- 因此：自製 daemon（Python／C／Rust）全降為「2.43 過渡橋」；**不再投資語言選擇**。我同意 R07 的 LR-3 決策規則，並補一條：**能用上游內建功能時，先於任何自製 daemon，語言問題隨之消失**。
- 未驗證：內建 daemon 與 `GIT_INDEX_FILE` 影子 index 是否相容、`.git/fsmonitor--daemon/` cookie 寫入是否算違反唯讀承諾（Opus 已點出）。雲端沒有 2.55，我未驗證。

## 2. 從編譯器角度挑戰 LR-2（Python 熱路徑短命工具編譯化）

**主張部分成立，但門檻比 R07 想的更靠近邊界。** R07 自己凍結的淘汰條件是「Python 對最慢編譯形式 <5× → 淘汰 LR-2 在裝置的動機」。我在雲端 PRoot 下量（持鎖、n=25、中位數）：

| 指令 | 時間 |
|---|---|
| 編譯的 C（動態，空 main）in PRoot | 5.2 ms |
| `python3.13 -c pass` in PRoot | 32.0 ms（6.2×） |
| `python3.13 -I -S -E -c pass` in PRoot | **21.8 ms（4.2×）** |
| 同上加 `-B`（不讀寫 pyc） | 20.9 ms |
| 原生 `python3.13 -c pass`／C | 14.2／1.4 ms |

- 用 `-I -S -E` 啟動後，雲端比值掉到 **4.2×，低於 R07 自己的 5× 淘汰線**；絕對差仍有 16.6 ms／次。這個結論在手機上可能不同（裝置 45–50 ms，R07 報告值）；**需要實機同形對照**（`-I -S -E` 對編譯版）才能判定，我把它列為 R07 P-R07-1 的必加一格。
- **f8-redline 的 244 case 比對用的是 `python3 -I -S`**，所以它已經在比較「已硬化的 Python」，R07 的 5.3× 行數與 10× 的收益估計應以此為基準，而不是裸 `python3`。
- 替代解（不改語言）：(1) 硬化旗標（零成本，上表約 −32%）；(2) 我的 zygote 只適用「可預載的解譯器、無狀態」；R01 驗出的 5 個缺陷（hash seed、env／argv、併發序列化、孤兒、BrokenPipe）使它**不適合做安全相關的 hook**，所以對 redline 這類必須 fail-closed 的 hook，**編譯化比 zygote 更合適**——這裡我支持 R07。
- 維護面：R07 的 n=1（5.3×）；`CPython 版本漂移`（R07 自己承認 3.13 對 3.12 的表）是語義風險，應以 drift guard＋差分測試封頂。**結論：LR-2 成立，但排序規則要把「`-I -S -E` 後的比值」當入場條件，而非裸 Python。**

## 3. 從編譯器角度挑戰 LR-4（PGO 歸因）

LR-4 的假說「≥70% 由直譯器建置解釋」**在 json 這條路徑上我認為偏樂觀**，理由與數據：
1. `json` 的編解碼核心是 C 擴充（`_json`）。第一輪我比較了兩個同版 3.13 建置（PGO＋LTO＋BOLT 無 computed goto vs computed goto 無 PGO）：dumps／loads 差 ≈±20%，只有純 Python 迴圈差得多（`jb-result.txt`）。要解釋 0.669×（慢 1.49×）光靠 PGO 不夠。
2. **新數據：分配器敏感度**。同一個 `/usr/bin/python3.13`，只切 `PYTHONMALLOC=malloc`（繞過 pymalloc，直接走 libc malloc；n=3 輪、各取最小）：loads **3.36–3.63 → 4.72–5.04 ms（+36～+40%）**、dumps +8～+10%、純迴圈 +55%（`r07-bench.sh` 輸出）。→ **JSON 載入對分配器相當敏感**。Termux 的 Bionic 預設用 scudo（強化型分配器），與 glibc malloc 的差距我**沒有量**（雲端無 Bionic），但這是一條與「建置選項」「GIL」都不同的**第三因子**。
3. 因此我建議 P-R07-2 把變因拆成三格，而不是兩格：**(a) 直譯器建置（PGO/LTO/computed goto／tail-call）、(b) 分配器（Termux Bionic scudo vs glibc；同一個直譯器上切 `PYTHONMALLOC`）、(c) 版本（3.14 vs 3.12）**，並先凍結判準：若 (b) 單獨解釋 ≥30% 的差距，則「路由到 PRoot 內 glibc Python」（不重寫語言）就是成本最低的解。
4. 反對 LR-4 預設結論的一點：R07 §E3 用「請求率≤100 req/s ⇒ GIL 不是主因」是合理的，但它假設 daemon 側成本只有 60–120 µs；0.608×（四路）若來自**每路 JSON 計算本身變慢 1.49×**（非 daemon 序列化），GIL 在多執行緒 CPU 密集（四路同時 json）下仍可能生效。兩者不互斥，**LR-4 的 (a)(b)(c) 之外應再加 (d)：四路同時 CPU 密集時的單核飽和檢查**（R07 判準已有，我只是提醒要與 (b) 一起分離）。

## 4. 一句話：R07 結論是否改變我的候選？

**不改變 CA-2 的設計，但改變它的生命週期定位：** 若 PRoot 內 git 升到 ≥2.55（O9），自製 daemon 降為過渡橋、Python 與 Rust 之爭消失，CA-2 縮成「影子 index 同步膠水＋repo 本地設定」；排序不變（CA-1 ＞ CA-3 ＞ CA-2），但 CA-2 的工程投入下降。

## 5. 留痕與界限
- 雲端 x86；`proot` 為上游未補丁版；`-I -S -E` 與編譯版的比值在手機上 `null`。
- 分配器實驗只做 glibc 內 `pymalloc` vs `malloc` 的對照，**沒有 scudo 數據**；因此我只能主張「存在第三因子」，不能主張它解釋多少。
- 記憶體量測為單次 VmRSS 讀值；核心側 inotify 記憶體 `null`。
- 工具錯誤：本輪 `fsm/repo` 的 `core.fsmonitor` 設定在我跑 `fsmonitor--daemon` 測試後被我清除（只在自己的工作目錄副本）；未寫入 `$F8X/lab/`。
