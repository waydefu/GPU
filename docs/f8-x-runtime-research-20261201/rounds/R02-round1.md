# R02 第一輪報告｜編譯器與程式分析：哪些執行期運算可以提前、合併或省略

標記：`CLOUD-x86_64-VM` = 雲端實測（機制／相對排序，非手機）；`推導` = 由既有紀錄或實測數字計算；`假說` = 未驗證。
原始資料全在 `$F8X/work/R02/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。

---

## 1. 研究範圍與技術模型

### 1.1 核心問題改寫
成本公式（每個工作負載）：

```
T_wall = T_cpu(user 計算) + N_stop × c_stop + T_exec × N_exec + T_io
```
- `c_stop`：PRoot 每個被追蹤 syscall 約 30–38 µs 純 stop、路徑類實測 55–63 µs（事實表 B）；fast path 上約 3 µs（事實表 C）。
- `N_stop`：被 ptrace 或 BPF 陷入的 syscall 數。**這個數字本身就是「重複運算」的度量**：同一路徑被問第 2…k 次、輸入沒變卻每次重做的 stat／ENOENT／getdents，都是可以被提前、合併或省略的運算。
- R02 的立場：**fast path（降低 `c_stop`）和我的方向（降低 `N_stop`）是乘法正交的**。Amdahl 上，fast path 把每個 stat 壓到約 3 µs 後，剩餘大宗不再是「每次 stop 多貴」，而是「這 9,403 次 stat 為什麼每次都要做」。

### 1.2 雲端量測：冗餘到底有多少（`CLOUD-x86_64-VM`，strace -f，不計時，不需鎖）
工具：`census.py`（解析 strace、處理 unfinished/resumed）、`census.sh`；原始：`st-*.txt`、`census-result.txt`。
工作目錄：合成 repo（8,700 檔）、Python 3.13、node 22、pnpm 安裝 eslint@9（148 個 pnpm 套件目錄）。

| 工作負載 | 總 syscall | 路徑類 | ENOENT | 同一(call,路徑)重複次數 | 解讀 |
|---|---|---|---|---|---|
| `git status` | 13,050 | 11,454 | 278 | 1,284（11%） | **9,403 次 newfstatat ≈ 每個追蹤檔一次**，幾乎全是「不同路徑」→ 冗餘在**跨呼叫**（兩次 status 之間輸入沒變），不在單程序內 |
| `git grep` | 51,937 | 18,048 | 597 | 21 | 單程序無冗餘，O(N) 開檔（9,305 openat） |
| `rg` | 49,606 | 13,431 | 2,959 | 1,180 | 同上；2,970 statx |
| `python3 -c pass` | 444 | 156 | 45 | 57（37%） | |
| python stdlib 8 模組 | 1,732 | 714 | 72 | 404（57%） | 475 `stat` |
| python `requests+pydantic` | 4,080 | 1,500 | 122 | **816（54%）** | 983 `stat`，其中 **592 次是目錄（FileFinder mtime 檢查）、391 次是 .py 原始檔（pyc 驗證）** |
| node 純啟動／內建模組 | 573–682 | 20 | 2 | 2 | **node 啟動幾乎沒有路徑冗餘**（其成本在 mmap/futex，kompat-lean 已處理） |
| node `require('eslint')`（pnpm 樹） | 6,141 | 3,680 | **1,715（47%）** | **2,150（58%）** | 3,220 statx；ENOENT 中 **805 次是 `package.json` 向上找**，`eslint/lib/package.json` 單一路徑被問 231 次；ENOENT 的 67%（1,155 次）是重複 |
| `/bin/true` | 30 | 4 | 1 | 0 | |

結論（雲端實測的 syscall 計數，與 CPU 型號無關，可較放心外推到 aarch64 的 *數量*，不可外推 *單價*）：
1. **git/rg 的冗餘是跨呼叫的，不是單程序內的** → 需要**持久化的失效式快取**（fsmonitor 類），不是 LD_PRELOAD 層的記憶化。
2. **Python 的冗餘是單程序內的**（54–57% 路徑 syscall 重複）→ 可以在程序內記憶化。
3. **Node 的冗餘集中在 pnpm 樹的 package.json 向上搜尋 ENOENT**，啟動本身乾淨。
4. 負向 ENOENT 記憶化（我原先預期的「路徑翻譯記憶化」）對 git/rg/python **幾乎無用**（重複 ENOENT 15／3／6／2 次），只對 node 解析有用。這推翻了我進場時的直覺。

---

## 2. 盲點清單

| # | 盲點 | 證據 | 為何既有工作沒看到 |
|---|---|---|---|
| B1 | **「降低每次 stop 成本」與「減少 stop 次數」被當成同一件事**；fast path 只做前者，fast path 之後 git status 剩餘的 ≈23 ms（49.6 vs 26.8，事實表 C）幾乎等於 9,403 × ~3 µs = 28 ms（推導） | 本報告 §1.2、§4 | 既有分析以 syscall 單價為座標，沒有以「同一輸入被重算幾次」為座標 |
| B2 | **`git status` 的 O(N) lstat 在 PRoot 上是 ≈0.5 s，在 fast path 上仍是 ≈28 ms，用 fsmonitor 可降到 O(改動數)** | 雲端：PRoot 704 ms → 31.6 ms（22×）；lstat 9,428 → 59–109 | f8-git 只把 git 移出介面 tracer（搬走成本），沒有消除成本；Opus 的 `fsmon-null.sh` 是上界 stub，沒有真實 watcher 的正確性證據 |
| B3 | **`GIT_OPTIONAL_LOCKS=0` 會讓 fsmonitor 失效**（status 不寫回 index，token 不前進；實測：該環境下 token 若已存在則仍 72 次 lstat，若 index 的 token 被任何無 fsmonitor 的 git 重寫則永遠全掃）。IDE／背景 status 常設此變數（`HANDOFF.md:62` 提到的桌面版 git 即屬此類——**未驗證**其實際環境變數，列為待查） | 本次實驗中第一版測試即因此誤判（見 §4.3 工具出錯留痕） | 單一變數就能讓正確的優化靜默失效，且不會報錯 |
| B4 | **Python 每個 `import` 都對 sys.path 每個目錄做 mtime stat**（FileFinder.find_spec），且 `.py` 與 `.pyc` 每模組各驗一次 | 983 stat 中 592 目錄＋391 .py | 這是為了「執行中新增模組」的語意；對唯讀 rootfs 是純浪費，但沒有人針對「PRoot 下 stat=55 µs」重新評估這個語意 |
| B5 | **ld.so 預連結／靜態連結在 PRoot 下不是槓桿** | 雲端：`t-static` 6.4 ms vs `t-dyn` 6.2 ms（PRoot）；原生 1.3 vs 1.5 ms；ld.so 重定位僅 2.6 萬–12 萬 cycles（<0.06 ms），占啟動 1.7–29% | 直覺上「動態連結很貴」。實際上 PRoot 每次 exec 固定約 +4.8 ms（雲端 x86 lab proot），與連結方式無關，是 exec 路徑翻譯／loader 注入本身 |
| B6 | **進程啟動 CPU 成本（import）遠大於其 syscall 成本，且完全可由 fork-server 吃掉** | 雲端：`python -c 'import requests,pydantic'` PRoot 358 ms → zygote client 9.7 ms | 既有 Hybrid／offload 設計把整個命令搬到原生 Termux，沒有挑戰「每次都重新 import」 |
| B7 | **JSON 0.669× 的歸因不明**。雲端兩個同版 CPython 3.13（PGO+LTO+BOLT 無 computed goto／vs computed goto 無 PGO）對 C 加速的 json 只差 ±20%，pure-Python 迴圈差約 1× | `jb-result.txt` | 事實表 G4：版本與建置未分離（3.14 vs 3.12） |

---

## 3. 候選假說

> 標記格式：既有技術／原創組合／原創實作／未驗證假說。**我沒有宣稱任何首創**，先前技術查證僅憑記憶，未用 WebSearch 驗證，一律寫「未查證」。

### H1｜Python zygote（預載 import 的 fork-server）
1. **盲點**：Agent 反覆 `python -c ...`／小腳本，每次付 100–350 ms import（PRoot 上）。
2. **根因**：Python 沒有跨進程的 import 結果持久化；`.pyc` 只省編譯，不省執行 module body、不省 stat/open。
3. **可反駁假說**：「對 ≥50% 的 agent Python 呼叫，預載模組集合命中，且 fork-from-zygote 的端到端時間 ≤ 冷啟動的 25%，且輸出／exit code／stderr 與冷啟動逐位元相同」。**反證條件**：(a) 命中率 <30%；(b) 裝置上 fork 大型 CoW 位址空間的成本（含 ZRAM 壓力、Android lmkd）使端到端 >50% 冷啟動；(c) 任何預載模組有 fork-unsafe 狀態（執行緒、OpenSSL RNG、`random` seed、`os.getpid` 快取）導致結果差異。
4. **分類**：既有技術（Android Zygote、`multiprocessing` forkserver、Nailgun 等；**未查證**其在 PRoot 情境的使用）；組合（zygote＋PRoot 內 SCM_RIGHTS 傳 stdio）為**原創組合（未驗證首創性）**。
5. **理論上限與成本模型**：`T ≈ T_connect + T_fork + T_run`，`T_fresh ≈ T_exec + T_import + T_run`。雲端：fresh 358 ms／zygote 9.7 ms（PRoot，import 型負載 **37×**）；去掉 T_run 後的純啟動上限。**Amdahl 警告**：這是「只有 import 的腳本」的上限；真實腳本 `T_run` 才是主體。對 Hybrid 2.0 的 JSON 0.669× 無幫助（那是計算）。
6. **最小原型**：已做（`zyg/zygote.py` 約 30 行＋`zyg/zc.c` 約 20 行 client）。
7. **正向／負向／差異測試**：正向：`print("ok", requests.__version__)` 輸出正確。**紅色對照**：`sys.exit(3)` 回傳 3、`raise ValueError` 回傳 1 並印 traceback（均驗證）。差異測試（未做）：stdout/stderr/exit code 與冷啟動 diff；環境變數、argv、cwd、umask、rlimit、信號遮罩繼承。
8. **相容性與失敗條件**：argv/`__main__`/`sys.path[0]`/環境變數不同於冷啟動（原型未處理 env、argv，這是**已知缺口**）；預載模組若在 zygote 啟動後被升級 → 舊程式碼（失效條件：對所有已載入模組檔案的 (dev,ino,mtime,size) 做簽章，client 發現不符即拒絕並回退冷啟動）；安全：socket 權限、同 UID 以外不可連；fork 後 zygote 的 stdin/fd 洩漏。
9. **可重現方法**：`zyg-bench.sh`（持鎖，hyperfine n=20；`zyg.json`）。
10. **回退／淘汰**：client 連不上 zygote → exec 冷啟動（原型 client 目前回傳 111，未實作自動回退，需補）；命中率低或記憶體常駐（預載 requests+pydantic 常駐 RSS 未量，`null`）超過 Hybrid 治理 PSS 門檻 → 淘汰。

### H2｜唯讀樹的 import 目錄 stat 記憶化（程序內）＋ unchecked-hash pyc
1. **盲點**：B4。
2. **根因**：`FileFinder.find_spec` 每次都 `_path_stat(dir).st_mtime` 以偵測目錄變動；`SourceFileLoader` 每個模組 `stat(.py)` 驗 pyc。
3. **假說**：「對 `/usr/lib/python3*`、`dist-packages`、`site-packages` 這類唯讀前綴，目錄 stat 記憶化可移除 ≥40% 的 `stat` 且不改變 `sys.modules` 結果集」。**反證**：任何在程序內於 RO 前綴下新增模組並期待立即可 import 的場景。
4. **分類**：目錄 stat 記憶化＝**原創實作的小 monkeypatch（既有技術在概念上等同於 `importlib.invalidate_caches` 的反向使用；未查證是否已有公開套件）**；unchecked-hash pyc＝**既有技術（PEP 552）**，在 PRoot 的價值是新評估點。
5. **成本模型**：移除 ΔN 個 stat 省 `ΔN × c_stop`。雲端實測：stat 983 → 559（−424，−43%）；PRoot 370.5 → 335.9 ms（中位數，−9.3%），sys 128 → 98 ms，**與 424×~90 µs≈38 ms 吻合**（持鎖，n=15）。裝置推導：424 × 55 µs ≈ 23 ms／次大型 import（`null`：未實機）。unchecked-hash 另可去 391 次（推導，**未原型**）。**上限**：僅占 import 的 ≈7–10%；H2 是小槓桿，**H1 才是大槓桿**；H2 只在 H1 不適用（一次性腳本、首次載入）時才有意義。
6. **原型**：`proto/sitecustomize.py`（前綴白名單＋`importlib.invalidate_caches` 時清空；ENOENT 例外不記憶）。
7. **測試**：正向：`import requests,pydantic` 結果相同（`sys.modules` 差異**未逐一 diff**，只比對成功載入）。**紅色對照（已做）**：`red.py`——在白名單目錄內「先 import 失敗→建立檔案→再 import」：基線 `late import OK`，原型 `late import FAILED (stale dir cache)`（3/3）；`invalidate_caches()` 後恢復（3/3）。證明原型**確實會錯**，白名單必須只含真正唯讀的前綴。
8. **失敗條件**：`pip install`／`pip uninstall`、`python -m compileall`、動態產生模組的測試框架。必須以前綴＋不可寫入偵測（`os.access(W_OK)` 啟動時檢查）限定。
9. **方法**：`h2-bench.sh`、`h2.json`、`st-h2-*.txt`。
10. **回退**：環境變數 `PYTHONPATH` 移除即回退。淘汰：若 `sys.modules` diff 非空或收益 <5%。

### H3｜inotify 驅動的 fsmonitor 常駐程式 ＋ untracked cache（git 工作樹快照）
1. **盲點**：B1–B3。
2. **根因**：git 沒有「這棵樹自上次以來沒變」的資訊來源，每次都以 lstat 全掃驗證。
3. **假說**：「在 8.7k 檔 repo 上，以真實 inotify watcher 供給 fsmonitor v2 hook，`git status` 的 lstat 次數降到 <3% 且輸出與無 fsmonitor 逐字相同」。**反證**：任一差異測試 FAIL；watch 數超過 `fs.inotify.max_user_watches`（裝置**未知**，`null`）；Android 上 inotify 在 `/proc`、sdcard/FUSE 不可靠。
4. **分類**：既有技術（git fsmonitor hook v2、Watchman、Git 內建 fsmonitor--daemon；**Linux 版內建 daemon 在 git 2.43 是否存在：未查證**）。我的貢獻是**原創實作＋量測**：一個 ≈70 行的 Python daemon＋≈15 行 C hook，以及在 PRoot 情境下的**相對量測與失效式正確性測試**。不宣稱首創。
5. **成本模型**：`T_status = T_fixed + N_lstat×c + N_getdents×c_d`；fsmonitor 使 `N_lstat: 9,403 → O(Δ)`；untracked cache 使 `getdents: 1,168 → 4`。**雲端實測（持鎖，n=15，中位數）**：PRoot 704.5 ms → **31.6 ms（22.3×）**；原生 18.1 → 8.4 ms（2.2×）。Opus 的上界 stub 為 28.3 ms，**真實 watcher 與上界差 3 ms**。**裝置推導**：fast path 上 9,403×3 µs≈28 ms 可再被消除（49.6 ms → 約 22 ms，已低於 Termux 原生 26.8 ms 的「git 本體 CPU」——**不可信的外推：樣本是不同機器**，只作方向）。
6. **原型**：`fsm/fsmd.py`、`fsm/hook.c`；日常啟動：daemon 在 PRoot 外（Termux 側）跑，hook client 只做一次 unix socket round-trip。
7. **測試（已做，雲端）**：12 項差異測試對 `GIT_INDEX_FILE` 拷貝上的無 fsmonitor 參考：baseline、modify、touch-only、create-untracked、create-dir-with-file、delete-tracked、rename、chmod、revert、delete-dir、symlink-create、after-commit，**12/12 PASS**，同時記錄每次 lstat 數（59–109；新增目錄／revert／commit 後退回全掃 9.4k＝保守回退，正確）。**紅色對照（已做）**：「什麼都沒變」stub 在修改檔案後輸出與參考**不同**（正確變紅）。
8. **失敗條件**：daemon 掉線→hook 回傳 `/`（全掃，安全）；inotify queue overflow → epoch 換新（全掃）；daemon 啟動前的改動（token 不認得→全掃）；rename 跨 watch 邊界；**bind mount／symlink 目錄**（PRoot `-b` 內的路徑 inotify 看不到 host 側變動：**未測**）；watch 上限；Android 對 app 的 inotify 限制（**未測**，事實表 A 僅知 `termux-bg-run` 使用 inotify）。
9. **方法**：`fsm/fsmd.py`、`fsm-bench2.sh`、`fsm2.json`；正確性腳本見 §4.3 指令（內聯，未存檔）。
10. **回退／淘汰**：移除 `core.fsmonitor`；若 inotify 在裝置上漏事件（以差異測試偵測）→ 淘汰。

### H4｜Node 解析結果持久化（`package.json` 向上搜尋與 `node:module` compile cache）— 假說，未原型
1. 盲點：node `require('eslint')` 805 次 `package.json` ENOENT、58% 路徑呼叫為重複（雲端實測）。
2. 根因：Node 22 的 package-scope 查找對同一 `lib/` 目錄下每個檔案重新向上走訪；pnpm 樹加深（多層 symlink）。
3. 假說：「`module.enableCompileCache()`（既有）＋ bundle（esbuild/ncc）可使 `node -e require('eslint')` 的路徑 syscall 降到 <10%」。反證：bundle 破壞動態 require／原生模組。
4. 既有技術組合；PRoot 上的收益**未量**。
5. 模型：1,715 ENOENT × c_stop；在 fast path 上 × 3 µs ≈ 5 ms（推導），**對 node 的 757 ms 微不足道**；事實表 C 說 node 瓶頸是 pnpm 連結（498）、`.l2s` 開檔（385），**與我的重複 ENOENT 不是同一件事**，故 H4 在 fast path 下優先度低。
6–10：略（第二輪若有人需要再展開）。**我把它列為「低優先、先做 census 就夠」**。

---

## 4. 雲端實驗紀錄

> 全部 `CLOUD-x86_64-VM`；計時一律以 `flock $F8X/lab/.bench.lock` 持鎖；未持鎖者標 `NOISY`。

### 4.1 Syscall census（不計時）
`census.sh <名稱> <cwd> <指令…>` 產生 `st-<名稱>.txt`，`census.py` 統計。結果 `census-result.txt`（§1.2 表）。樣本數 = 1 次執行（計數是確定性的，不是計時）。紅色對照：`/bin/true`（應近 0）與 `py_S`（`-S` 應比 bare 少）——`py_S` 路徑類 97 < `py_bare` 156，符合；`true` 4 次。

### 4.2 實驗表
| 實驗 | 指令（摘要） | n | 持鎖 | 原始檔 | 結果 |
|---|---|---|---|---|---|
| H2 目錄 stat 記憶化 | `h2-bench.sh`：hyperfine `import requests,pydantic`，native／proot × base／h2 | 15 | 是 | `h2.json` | native 208→203 ms（中位數，±噪音大）；**proot 370.5→335.9 ms（−9.3%）**；stat 983→559（`st-h2-*.txt`）|
| H1 zygote | `zyg-bench.sh`：fresh vs `zc` client，native／proot | 20 | 是 | `zyg.json` | native 163.8→3.6 ms；**proot 359.4→9.7 ms（37×）**；功能測試 rc 0／3／1 正確 |
| H3 fsmonitor | `fsm-bench2.sh`：`git status --porcelain`，native／proot × 無／有 fsmonitor＋untracked cache | 15 | 是 | `fsm2.json` | **proot 704.5→31.6 ms**；native 18.1→8.4 ms；lstat 9,428→59 |
| 靜態 vs 動態 exec | `execstat.json` | 300 | 是 | `execstat.json` | proot-static 6.4 vs proot-dyn 6.2 ms；native 1.3 vs 1.5 ms：**無差**（雲端 proot 是未打 fast-path 補丁的上游，且 x86） |
| JSON 建置影響 | `jb.sh`：/usr/local/bin/python3（PGO+LTO+BOLT，無 computed goto）vs /usr/bin/python3.13（computed goto，無 PGO） | 3 輪×7 重複，取最小 | 是 | `jb-result.txt` | dumps 3.2–3.8 vs 3.9–5.3 ms；loads 3.3–3.9 vs 3.5–3.8 ms；pyloop 10.8 vs 9.8 ms。**C 加速 json 對建置選項不敏感（≈±20%）；樣本小，噪音大（首輪 pyloop 18.7 ms 離群）** |
| ld.so 統計 | `LD_DEBUG=statistics`，各程式 | 1 | 否（非計時判決） | `ldstats.txt` | 重定位 2.6 萬（true）–12.3 萬（node）cycles ≈ <0.06 ms |

### 4.3 工具出錯留痕（不抹除）
1. 第一版 `census.py` 未處理 `<unfinished ...>`／`<... resumed>`，把 git status 的 9,403 次 newfstatat 算成 108。**已修正並重跑**，上表是修正版。
2. 我首次用 `strace -o st-*.txt` 時 cwd 在 `$F8X/lab/repo`，在唯讀 repo 內留下 3 個檔案（`st-gitgrep.txt`、`st-gitstatus.txt`、`st-rgsearch.txt`）。**已確認只刪除這 3 個自己產生的檔案**，`git status --porcelain` 恢復乾淨。Opus 請知悉（若其他研究員在該時間窗內看到 repo 髒，原因在此）。
3. 第一版 H3 正確性測試**無效**：參考指令 `git -c core.fsmonitor= status` 會重寫 index、抹掉 fsmonitor token，使每次都是全掃（lstat≈9.4k），12 項 PASS 沒有檢驗到增量路徑；同時 `GIT_OPTIONAL_LOCKS=0` 使 token 不被持久化，紅色對照第一次「沒變紅」。**修正**：參考改用 `GIT_INDEX_FILE` 拷貝；fsmonitor 側不設 `GIT_OPTIONAL_LOCKS=0`；並驗證增量路徑確實走到（lstat 59–109）。最終 12/12 PASS＋紅色對照變紅是修正版。
4. 首次計時 `t-static`/`t-dyn` 未持鎖（`NOISY`，6.0/6.1 ms），已丟棄，改用持鎖 n=300 版。

### 4.4 為什麼不能直接外推
雲端 proot 是 x86 上游版（無補丁 01–09c，無 fast path）；數字只回答機制與排序。裝置上 `c_stop` 與 enter-time stat 自答（補丁 07 之類）會改變 H2 與 H3 的絕對收益；H3 在現役 fast9+09c 上收益會小於 22×（部分 stat 已由 tracer 自答），**需實機任務包**。

---

## 5. 實機任務包草稿（不執行）

### P-R02-1｜fsmonitor＋untracked cache 在裝置上的真實收益與正確性
- **目的**：驗證 H3 在 fast9+09c 與 fast path 兩條路上的收益，以及 inotify 在 Termux/Android 的可靠性。
- **前置**：只在隔離前綴，不碰 `:1`、不改 `f8-git`。8.7k 檔 repo（或同形狀合成 repo）。
- **指令**：(1) `cat /proc/sys/fs/inotify/max_user_watches`（可能無權讀，記 `null`）；(2) 在 Termux 側啟動 `fsmd.py`（需 Python；或改寫成 C/Rust 避免依賴），hook C 靜態編譯；(3) 在 PRoot 內與原生 Termux 各跑 `git status --porcelain`，ABBA 交錯，n=10，記 wall、CPU、tracer CPU、lstat 次數（`strace -c` 不可用則以 `PROOT_VERBOSE` 或 proot 計數代之）；(4) 12 項差異測試 + 紅色對照（沿用 §H3-7）；(5) 檔案由 Termux Native 與 PRoot 兩側各寫一次，檢查 inotify 事件是否都到達（**bind mount 一致性**）。
- **控制變因**：同一 repo、同一 git、關閉 `GIT_OPTIONAL_LOCKS=0`；固定電源模式（平衡）；記錄溫度。
- **預期**：PRoot 現役路徑 ≥8×；fast path ≥1.5×（推導 49.6→~22 ms）。
- **失敗條件**：任何差異測試 FAIL；漏事件；daemon 常駐 RSS 超過 PSS 預算；watch 數超限。
- **回退**：移除 `core.fsmonitor`；停止 daemon（明確 pid）。

### P-R02-2｜Python zygote 在裝置上的 fork 成本與記憶體
- **目的**：量 `T_fork`、常駐 RSS、ZRAM 壓力下的尾延遲。
- **指令**：在 PRoot 內啟動預載 `json,re,pathlib,subprocess,requests,pydantic` 的 zygote；`zc` client 以 hyperfine 對冷啟動 ABBA n=20；記 p50/p95/p99、zygote RSS/PSS。
- **預期**：端到端 ≤冷啟動 25%；RSS `null`（雲端未量）。
- **失敗條件**：p99 > 冷啟動 p50；PSS 超 Hybrid 預算；差異測試（stdout/stderr/rc）有一項不同。
- **回退**：停止 zygote。

### P-R02-3｜JSON 0.669× 歸因（同版對照）
- **目的**：分離版本、建置選項、malloc、執行環境。
- **做法**：在裝置上跑同一個 `jb.py`，(a) Termux Python 3.14.6；(b) Ubuntu PRoot `python3.12`；(c) `uv` 的 python-build-standalone aarch64 glibc（PGO+LTO）3.14 於 PRoot（**可行性未驗證**，需 uv 與網路）；(d) 加 `PYTHONMALLOC=malloc`／`pymalloc` 對照。n≥7 取最小與中位數；`python -c "import sysconfig;print(sysconfig.get_config_var('CONFIG_ARGS'))"` 與 `HAVE_COMPUTED_GOTOS` 留痕。
- **預期**：若 (c) ≈ (b) 且 (a) 落後 → 建置歸因成立，可「路由」到 PBS（在 PRoot 內純計算不吃 ptrace）；若 (a)≈(c) → 歸因在 Bionic malloc／libc 或測試構成，不是建置。
- **失敗條件**：差距落在噪音（σ）內。

---

## 6. 我想挑戰其他領域研究員的問題

- **R01（OS/Runtime）**：你若主張去掉某類 stop，請回答：被省的 syscall 中有多少是 `N_stop` 本身可被消除的（重複／輸入不變），而不只是降單價？H3 顯示 git status 的 9,403 次 lstat 在 O(Δ) 下只剩 60–110 次；任何「讓 lstat 更便宜」的方案都應與此比較。
- **R03（微架構／IO）**：fsmonitor 常駐的 inotify 事件處理在 Android 上的喚醒與電量成本是多少？你能否量 inotify read 的跨核喚醒成本？
- **R04（GPU）**：我的方向與你無交集；但若你主張任何「每幀重算」可快取，請給失效條件。
- **R05（Agent）**：Agent 實際呼叫分佈中，「冷啟動 python/node 小腳本」與「git status」各占多少次？H1 的命中率取決於此，我只有推測（`null`）。你對 agent 的真實呼叫 trace 有證據嗎？另：你所說的「共享索引」若是 ripgrep／git index，是否能用 H3 的 daemon 同時失效多個消費者？
- **R06（替代架構）**：如果走 glibc 原生化，H1/H3 不需要 PRoot 就仍有 2.2×（native git status）與 47×（native python import）收益，這代表「去 PRoot」與「去重複計算」是相乘關係，不是互斥。你的替代方案是否把這兩者拆開評估？

---

## 7. 誠實界限

1. **全部是 x86_64 雲端**：H2/H3 的相對收益取決於 `c_stop`，裝置上現役補丁已有 enter-time stat 自答，我的 22×（H3）與 37×（H1）在現役路徑上**必然偏小**；沒有 aarch64 數字（`null`）。
2. **H1 原型不完整**：未傳遞 env／argv／`sys.path[0]`，無自動回退，無失效簽章；差異測試（與冷啟動 diff）**沒做**，只做了 rc 正反向。33 倍／37× 是上界，不是產品數字。
3. **H2 的收益小（約 9%）**且我只在 `requests+pydantic` 一個負載驗證；`sys.modules` 沒做逐項 diff；unchecked-hash pyc 只做 census，沒有原型。
4. **H3 未測**：bind mount/symlink 目錄上的事件盲區、inotify 上限、Android 對 inotify 的限制、daemon 常駐成本、daemon 與 Windows/Linux 內建 `fsmonitor--daemon` 的優劣（後者在 git 2.43 Linux 是否存在**未查證**）。12/12 PASS 是合成 repo、單一寫入者；**多寫入者競態（hook 查詢與寫入交錯）沒測**。
5. **「ld.so 無槓桿」只在 x86 雲端 proot 上量**；裝置 fast9 的 exec 路徑可能不同（`PTRACE-HOTPATH` 內有 exec 成本）。
6. **JSON 歸因**：兩個雲端 CPython 不同編譯器（clang vs gcc）、不同 malloc（mimalloc），不是乾淨的 A/B；小樣本。結論只能說「**C 加速 json 對 PGO/computed goto 不敏感**」，不能說 0.669× 不是建置造成。3.14 的 tail-call interpreter 在 aarch64/clang 的角色我沒驗證。
7. **先前技術查證全部未做（無 WebSearch）**：fsmonitor、zygote、PEP 552 為我記憶中的既有技術；不得據此宣稱任何首創。
8. **Node 的數字來自合成 pnpm 專案（eslint@9）**，不是裝置上的 Claude Code／Antigravity；`webpack` census 的路徑呼叫僅 63（疑似 require 失敗，未查原因），已不採用。
9. 未量：`inotify` 常駐功耗、zygote 常駐 RSS、fork 在 ZRAM 壓力下的尾延遲。
