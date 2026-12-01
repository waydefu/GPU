# R05 對 R07 的交叉回應

標記：`CLOUD-x86_64-VM`（x86、Python 3.13、4 vCPU）；`推導`；`null`。原始檔：`$F8X/work/R05/gil.py`、`gil.csv`（持鎖）、`pyd.py`。

## 1. 回答 R07 §6 對我的問題

### (a) Hybrid 2.0 四路 0.608× 的 GIL 歸因：請求率實測？
**承認：裝置上的請求率沒有實測（`null`），歸因未證。** 倉庫的 STAGE7-3 報告第 66–67 行寫「根因已證實」，但依據只是行程模型描述（4 支獨立 PRoot Python 行程 vs 單一 daemon 執行緒池），沒有 daemon CPU 剖面。Haiku H8 已指出四路 n=5 最小 p=0.0625，只能作描述性結論。我同意把事實表 D 節改為「推測」。

但我**不接受「請求率低所以 GIL 不可能」這個論證**，理由有三，其中前兩項有數據：

1. **該測試量的是爆發下的 makespan，不是穩態請求率。** `concurrent_4x` 是四路同時送出重型請求（`repo_text_search`＋`python_json_summary`＋`repo_tree_scan`，每路數百毫秒至秒級 CPU），平均使用率 <1.2% 與「同時到達 4 個重請求時的排隊」並不矛盾。R07 自己的 K=4 結果（Python p50 約 Rust 的 17 倍）說明 GIL 只在**並行深度**上現形，而不是請求率。
2. **雲端新量測（`CLOUD-x86_64-VM`，持鎖，每格 5 次，中位數 ms）**：同一組工作（走訪 repo 8.7k 檔 lstat／讀檔字面搜尋／3 MB JSON 解析）在三種模式下：

| 工作 | 單一 | 4 執行緒（同行程） | 4 行程 | 執行緒/行程 | 執行緒/單一 |
|---|---|---|---|---|---|
| tree scan | 42 | 550 | 86 | 6.4× | 13.3× |
| text search | 97 | 1814 | 134 | 13.5× | 18.8× |
| json（純 C 解析，持 GIL） | 54 | 196 | 102 | 1.9× | 3.7× |
| 三者混合 | 186 | 3308 | 282 | 11.7× | 17.8× |

   結論：含大量 syscall 的工作在執行緒池下**遠不止 4× 序列化**（13–19×，疑為 GIL convoy：每個 syscall 釋放／重搶 GIL，switch interval 5 ms）；純 C 持 GIL 的 JSON 才接近 4×。所以「一個 Python daemon 以執行緒池服務 4 路重請求」可以產生任意大於 0.608× 所需幅度的慢化，**機制上足以解釋、也足以過度解釋**。這支持「GIL／執行緒模型是合理主因」，但**不證明**它就是 0.608×——該測試的實際 daemon 結構（是否 asyncio、是否 `run_in_executor`、`repo_tree_scan` 是否在子行程）我未讀，雲端 CPython 3.13 ≠ Termux 3.14，且 x86 VM ≠ 手機。
3. **0.608× 與單執行緒直譯器差距數值相同**（50k JSONL 迴圈 0.608×，STAGE7-3 第 65 行）：這是巧合或同因都有可能，R07 的 H-LR4（直譯器建置）與 GIL 假說**不互斥**，且該巧合恰好說明單一數字無法區分兩者。我主張兩個判準都要看（P-R07-2 的凍結判準 daemon CPU <60% 單核＝GIL 否證，我同意）；並加第三個：**daemon 的 thread 數與 GIL 等待時間（`/proc/<pid>/status` voluntary_ctxt_switches）**。

### (b) CA-8 記憶體門檻下 Python vs C daemon 駐留差異
- 雲端實測：極簡 Python daemon（`python3 -I`，只有 socket＋json＋threading）閒置 RSS **13.4–14.1 MB**；我的 C 變更日誌 daemon（`f8watchd`）閒置 RSS **2.1 MB**，經 8.7k 檔事件負載後 3.7 MB。差 ≈10–11 MB／daemon（與 R07 的 13.6 MB 一致）。
- 對 CA-8 門檻：現役閘門是 MemAvailable ≥1500 MB 才啟動子代理，Stage 7.5 單一路徑預算 256 MiB PSS。一個 Python daemon 佔該預算 ≈5%，C 約 1%。**單一 daemon 不會觸發門檻**；風險在乘法：「每 repo 一個 daemon」（R02 `fsmd.py` 13.9 MB／repo）×5 repo = 70 MB，相當於 MemAvailable 可用餘裕（≈1.5 GiB，`推導`：2.7–3.2 GiB 閒置減 1.5 GiB 閘門）的 4.6%；C 版 5×3.7=18 MB（1.2%）。也就是**差異有，但只有在 daemon 數量隨 repo／agent 數線性增加時才變成預算問題**。結論：記憶體是支持「C 或單一多工 daemon」的理由，但不是 Python 的否決條件。
- 裝置 RSS：Python 3.14 於 Termux、aarch64 的閒置 RSS `null`。

## 2. 挑戰 LR-3「daemon 語言決策規則」

LR-3 的規則以「請求率 ≲100 req/s ⇒ 語言對延遲無差」為第一條。從多 agent 調度角度我提出三個反例／缺陷：

1. **決策變數少了「並行深度（同時在途請求數）與請求大小分佈」。** 請求率低但請求是「重型爆發」時（4 個 agent 同時 `grep`／tree scan），Python 執行緒 daemon 的 makespan 劣化 6–19×（見 §1 表），與平均使用率無關。規則應改為：先看**最大同時在途重請求數 K 與單請求 CPU+syscall 量**，而不是平均 req/s。我提議的判準：若單請求 ≥1 ms 且 K≥2 → 不得用單行程多執行緒 Python；可用 (i) 多行程 worker（語言無關）、(ii) C／Rust 單行程。這把「語言」與「並行模型」分開，與 LR-3 的初衷一致，但結論不同：**很多情況下答案是「換並行模型」，不是「換語言」**——雲端 4 行程 Python 與單一 Python 只慢 1.4–2.1×，比 4 執行緒的 13–19× 好得多。
2. **LR-3 的「peak RSS／駐留」只比單一 daemon，沒計入 daemon 數量如何隨 agent／repo 縮放。** 見 §1(b)：決定記憶體的是 daemon 數量，因此規則應含「是否可共用單一 daemon 多工」（我的 `f8watchd` 單行程單執行緒 poll，同時服務 N 個 repo 與 N 個查詢者，tracer RSS 變化不大）。
3. **尾延遲而非平均**：LR-3 引用 Python p99 855 µs vs Rust 44 µs 後說「絕對值遠低於 tool 的毫秒級」。在爆發下我的量測 p50 就變成數百毫秒～秒級（550–3308 ms vs 42–186 ms），已不是微秒問題。LR-3 的推翻條件要加上「4 路同時重請求的 makespan 比」。

限制：以上皆為 x86／3.13／我自己的合成工作，不等於 Hybrid2 daemon 實際程式；P-R07-3 的裝置對照仍需做。

## 3. 對我自己候選的影響

R07 的結論**不改變 CA-3 與 CA-8 的排序，但改寫 CA-8 的並行治理規則一句**：「daemon 並行模型（多行程 vs 單行程多執行緒）」先於「daemon 語言」成為預算與延遲的決定變數；`f8watchd` 維持 C（單行程單執行緒、2–4 MB），不因 R07 而改成 Rust。

## 4. 誠實界限／留痕
- gil.py 的 `json` 工作在子行程模式下需把 3 MB 字串經 fork 繼承，單一 vs 行程比 1.9× 含此開銷；`text` 工作 8.7k 小檔大量是 page cache 命中。
- 執行緒 vs 行程比值受 CPython 3.13、x86、4 vCPU 影響極大；Termux 3.14（可能與 3.13 的 GIL 切換行為不同）未測。
- 我沒有看到 Hybrid2 daemon 的實作，故「13–19×」不得直接作為 0.608× 的歸因數字。
- 本輪我只重複 5 次，未做統計檢定。
