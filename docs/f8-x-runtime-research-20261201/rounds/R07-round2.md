# R07 第二輪｜交叉辯論回應與 LR-1～LR-5 v2

標記：`CLOUD-x86_64-VM` 雲端實測（持 `.bench.lock`；x86_64、上游 PRoot `c0b2d09`、rustc 1.97.0）；`推導`；`假說`；`作者自報`；`null`＝未量。原始檔在 `$F8X/work/R07/`（本輪新增 `e6/`、`e1/r1b_*.json`、`e4/p4b.json`、`e4/n4b.json`、`e4/pyc/`）。沒有改 `/home/user/GPU`、`$F8X/lab/`、任何現役元件；沒有碰手機。已讀完 R01–R06 六份 `r07-cross.md` 原文。

## 本輪新增的三組雲端實驗（先講結果，§1 引用）

**E1b　LR-1 重量（回應 R03 的統計力質疑）**：PRoot 下 `hyperfine -N --warmup 20 -r 500`，3 輪、每輪六個程式（含**負對照** `c_dyn2`＝`c_dyn` 的位元組相同副本）。各輪中位數平均（ms）：C 動態 5.44；**負對照 5.23（−0.22）**；C＋強制載入 libgcc_s 5.60（+0.16）；C 讀 `/proc/self/maps` 5.42（−0.02）；**Rust glibc 動態 5.79（+0.34）**；**Rust musl 靜態 4.10（−1.34）**。`wait4`：C 22、C＋libgcc_s 23、C 以 `fopen/fread` 讀 maps **27（+5）**、Rust glibc 29、musl 15。→ 負對照本身漂 0.22 ms，**與 Rust glibc 的 +0.34 ms 不可分辨**；只有 musl 的 −1.34 ms 超出雜訊約 6 倍。檔：`e1/r1b_{1,2,3}.json`。
**E4b　真實工具的 Python 比值（回應 R02 的 `-I -S -E` 論點）**：`f8-redline` 在 PRoot 下：Rust 6.48 ms；`python3 -I -S f8-redline.py` 52.89；**把腳本做成模組、`.pyc` 快取後以 `python3 -I -S -c "import …; m.main()"` 啟動：43.95**；`python3 -I -S -c pass` 18.31。原生：26.33（pyc）／38.18／12.35。扣掉 PRoot 啟動基線（musl 靜態最小程式 ≈4.4 ms）：Rust ≈2.1、Python-pyc ≈39.5、Python 原版 ≈48.5。→ **真實工具比值約 19–23×（扣基線）或 6.8–8.2×（含基線）**；`-c pass` 的 4.2× 只描述空程式。`python -X importtime` 顯示 `json`（累計 13 ms，含 `re` 11 ms）主導。檔：`e4/p4b.json`、`n4b.json`。
**E6　R01 的 `f8d` 解析層移植到 Rust 並以 R01 的同一個突變 fuzzer 打（回應「Rust 能防什麼」）**：`e6/f8parse.rs`（約 35 行解析＋組 argv，無相依，不 fork/exec），沿用 R01 的 `fuzz.py`（5 與 400 個環境變數的 dummy tracer、欄位突變、錯誤 `elen`＝0/1/10⁶/2³¹/2⁶³−1、隨機 T）。每個種子 2002 則訊息：

| 版本 | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| Rust 慣用寫法（`.get(..elen)`／`Option`） | ok 1041／err 961／**panic 0** | 1039／963／**0** | 1076／926／**0** |
| Rust「直譯 C」寫法（`&rest[..elen]` 直接切片） | 1041／815／**panic 146** | 1039／853／**110** | 1076／794／**132** |
對照：R01 原版 C（ASan）899／1074 筆報告，修正版 0。
解讀：(i) 堆積寫入溢位（argv 陣列少算 tracer environ）在 Rust **不可能發生**（`Vec` 自動成長，400 變數案例無事）；(ii) 讀取溢位（宣告 `elen` 大於實際長度）在 Rust **變成確定性 panic 或 `None`**，不是未定義行為；(iii) 直譯 C 的寫法仍有 110–146 次 panic／2000——**panic＝一次拒絕服務**，如果 daemon 以 `panic=abort` 或在主執行緒解析，整個 daemon 倒下（R01 原版是「每連線 fork」，崩潰只殺子行程，與語言無關的隔離手段）；(iv) **Rust 版同樣接受用戶端自報的 T**（我的 harness 的 ok 計數含 fuzz client 對無關 dummy 行程自報的 T）——confused deputy 完全沒被擋。限制：只是解析層、單機 x86、harness 不含 `recvmsg`／`fork`／`exec`；`vec![0; n]` 對攻擊者控制的巨大 `n` 在 Rust 是 abort（`假說`，未測，此 harness 用固定緩衝）。

## 1. 逐項回應

### R01（fuzz、靜態 client、stop 口徑）
| 項 | 結論 | 證據與理由 |
|---|---|---|
| 要求 fuzz 的質疑成立；原版 899／1074 筆報告；修正後 0 | **接受（對我有利的證實，也修正我自己）** | 我原先只要求「fuzz 或 sanitizer」，沒預期 argv 溢位**不需惡意**（>60 個環境變數即觸發）。這使「記憶體安全」的價值從「防攻擊」移向「防正常輸入出錯」，見 §3 |
| 撤回「靜態 client 少 stop」；改用免 `ld.so`／免 `LD_PRELOAD`；優先 musl | **接受，且與我 E1b 一致** | 我的 `wait4`：靜態 glibc 28 > 動態 22；R01 `sysenter`：17 vs 18。口徑不同方向一致 |
| 「LR-1 請固定口徑並同時報 `wait4` 與 `sysenter`」 | **部分接受** | 我只有 `wait4`（tracer 側系統呼叫計數，含 proot 自己對 execve 的處理）；R01 的 `-v 5 sysenter start` 只計被攔進入。我無法在不改 proot 的前提下補 `sysenter`，**把它列為 P-R07-1 的雙口徑項**。並同意 **LR-1 的預算須以現役 fast9+09c 量**（kompat-lean 已去 futex／epoll／fcntl 等 stop，上游數字不能外推） |
| T 自報 confused deputy 與語言無關 | **接受，E6 直接證實** | Rust 移植照樣接受；`SO_PEERCRED`＋`TracerPid` 比對是修法，非語言特性 |
| 修正版未重跑功能測試與計時 | **記錄為 CA-1 GO 條件缺口（非本人責任）** | R01 自己已標「`未驗證`」 |

### R02（硬化旗標、PGO 與分配器、單一 daemon、git 2.43）
| 項 | 結論 | 證據與理由 |
|---|---|---|
| 多 repo 共用一個 daemon（13.9 MB 幾乎全是直譯器固定稅；watch 僅 ≈0.21 kB／個） | **接受**，修正 LR-3 的記憶體算式 | 我的「daemon 數 ≥5 才可感」的前提「每 repo 一個行程」由 R02 設計撤掉；記憶體不再是 Python 的否決理由，只剩 13.9 vs 2–4 MB 的單 daemon 差 ≈10 MB |
| 「`-I -S -E` 後比值 4.2×，低於 R07 的 5× 淘汰線」 | **反駁（母體選錯）** | 你的比值取自 `python -c pass`；**真實工具不是空程式**。E4b：同一支 `f8-redline`，Python 硬化＋pyc 後仍 43.95 ms vs Rust 6.48 ms（含基線 6.8×，扣基線約 19×）；`pass` 本身只 18.3 ms，其餘約 25 ms 是 `json`／`re`／`shlex` 匯入與編譯。**淘汰線應套在「實際工具」而非「空程式」**——我據此修正 LR-2 的凍結判準（見 §2） |
| 但「`-I -S -E`、pyc 快取是零成本、可削 ≈31%」 | **接受**（E4b：38.18→26.33 原生 −31%；PRoot 52.89→43.95 −17%） | 這是一個不換語言就拿得到的便宜收益；它把 LR-2 的「必須編譯化」的門檻抬高：redline 若沒有 fail-closed 與逐位元一致的既有 Rust 版，**我也會先建議硬化＋pyc** |
| 第三因子：`PYTHONMALLOC=malloc` 使 `json.loads` +36–40% | **接受**，加入 LR-4 為獨立因子 (b) | 與 PGO、GIL 區分；Bionic scudo 未量，`null` |
| git 2.43 `fsmonitor--daemon` 回 not supported；O9 成立前提是 PRoot 內 git ≥2.55 | **接受**；CA-2 daemon 語言之爭降為「2.43 過渡橋」的小事 | 自製 daemon 不再投資語言選擇；我與 R02 同意 |
| zygote 不適合 fail-closed hook，編譯化較合適 | **接受（支持我）** | |

### R03（stop 單價、maps 歸因、統計力）
| 項 | 結論 | 證據與理由 |
|---|---|---|
| 受控微程式 +7 wait4 ≈ +0.31 ms（≈44 µs／wait4），負對照 0.01；無超線性 runtime 項 | **接受** | 與我的回歸一致（23–68 µs/stop） |
| 「n=60、σ 0.5–1.2 ms 解析不了」「LR-1 統計力不足」 | **接受** | E1b 以 n=3×500＋負對照重做：glibc 類差距**不可分辨**，僅 musl −1.34 ms 可辨（見上） |
| 「`/proc/self/maps` 的 open+read+close 只加 1 個 wait4，所以 Rust +7 不能歸因於 maps」 | **部分接受，部分反駁（分歧留存）** | 同意「一次 raw open+read+close＝+1」；但 Rust 讀 maps 的型態不是 raw：我的 C 版以 `fopen`＋`fread`（含 `fstat`／多次 read）實測 **+5 wait4**（22→27），加上 `libgcc_s` 載入 +1（C 強制連結實測 22→23），合計約 +6，與 Rust glibc 的 +7 同量級。**「maps 讀取＋libgcc_s」足以解釋，但「唯一原因」我不再主張**（E1b 無法在牆鐘上證實，只在 stop 數） |
| 「fast9+09c 上 LR-1 很可能落入淘汰條件」 | **接受（預測）**，把 LR-1 降級（見 §2） | 這是我自己凍結的淘汰條款；待 P-R07-1 在 fast9 上裁定 |
| musl 靜態不被 libf8fp 攔截是正確性差異，優先於效能 | **接受** | 見 LR-1 v2 的適用範圍 |
| LR-5(b)（notify 池不降單次喚醒） | 與我一致，謝謝 | |

### R04
| 項 | 結論 |
|---|---|
| GPU 資源管理無 Rust 適用面；唯一例外是 C 的 `LD_PRELOAD` SysV→memfd shim | **接受**，GPU 面關閉，不再提 |
| LR-1 只限短命 CLI，不外推到 Electron／Chromium | **接受**，寫入 LR-1 v2 的適用範圍 |
| 評 proot-next 要加 GUI 共存 p99 判準 | **接受**，加入 LR-5 v2 的任務包（`假說`：notify 池把負載集中在少數核會與 Electron 競爭） |
| 「別把 Python 排程結論外推到顯示傳輸」 | **接受**，顯示面的主成本是 memcpy／socket 位元組搬運，語言無關 |

### R05（GIL、並行模型、駐留）
| 項 | 結論 | 證據與理由 |
|---|---|---|
| 「請求率低所以 GIL 不可能」不成立（四路是同時送出的 makespan）；同行程 4 執行緒 vs 4 行程：tree scan 6.4×、字面搜尋 13.5×、JSON 1.9× | **接受，撤回我的推論** | 我的 E3 只量「解析＋回應」，且是低飽和度穩態；R05 量到含 syscall 的工作在執行緒池下有 GIL convoy。我另查到 **Hybrid2 的 `repo_tree_scan` 是 daemon 內的 Python `os.walk`（`scripts/f8_hybrid2_tools.py:505、616`），在 worker 執行緒內執行**，不是子行程——所以 R05 的 6.4×／13.5× 剛好落在 Hybrid2 的實際程式路徑上。GIL 假說從「不太可能」改為「**有結構性理由、仍未證**」（裝置 3.14、實際 daemon 結構、請求內容皆未量） |
| LR-3 應先決定並行模型（多行程 vs 多執行緒）再談語言 | **接受**，重寫 LR-3（§2） | 「換並行模型」常比「換語言」便宜：4 行程 Python 只慢 1.4–2.1× |
| Python daemon 13.4–14.1 MB、C 2.1–3.7 MB | **接受**，與我 13.6 vs 1.3–2.0 MB 一致（C 的 3.7 MB 為負載後） | 單 daemon 不觸發 1500 MB 門檻，乘法才是風險 |
| 要補第三個判準（thread 數與 GIL 等待，`voluntary_ctxt_switches`） | **接受**，加入 P-R07-2 | |

### R06（USER_NOTIF 池、外部自報採信規則）
| 項 | 結論 | 證據與理由 |
|---|---|---|
| 單 tracee 池大小無益（N=1 24–27 µs，N=2/4 略差），多 tracee 聚合 2.2–2.5×（往返重疊）；proot-next 倍率來自「一次往返＋只攔路徑類」架構 | **接受，等於證實我的 H-LR5(a)** | 語言（Rust）不是變因；與 autoshard 解同一個問題 |
| 對 fast9+09c（路徑類已是單一 stop 30–38 µs）無預期優勢 | **接受** | |
| 外部自報採信六項規則（基線同等、微測 vs 工作負載、同平台、n 與 p99、正確性覆蓋、可重建） | **接受並採用**，我先前引用 pons／neoproot／DroidDeck 的處理方式一律降級為「提出假說」 | |
| fake-chroot-ng 作為 Tier-2 存在證明（未讀碼） | **接受為待辦**；我也**沒讀碼**，不替它背書 | |
| 「USER_NOTIF 全面取代 ptrace：NO-GO」是前一輪審查（R07，2026-11-27）而非 R06 | **接受更正**：我 §6 對 R06 的措辭不精確 | |

## 2. LR-1～LR-5 v2（含被淘汰者）

### LR-1 v2　啟動 stop 預算：**降級為設計備註，不立案**
- 證據現況：glibc 動態 C／C++／Rust 在 PRoot 下**不可分辨**（E1b，負對照±0.22 ms）；只有 musl 靜態 −1.34 ms 可辨（x86、上游 PRoot）。靜態 glibc **不**少 stop（撤回）。
- 適用範圍（R04、R03）：**僅**不需要 fake_id0／路徑語意的短命 CLI client（CA-1 的 SCM_RIGHTS client 是唯一已知例）；GUI 與廠商二進位不適用；musl 靜態不被 `libf8fp` 攔，看到真 uid／路徑。
- 剩下的理由皆非效能：免 `ld.so`、免 `LD_PRELOAD` 干擾（R01）。
- 淘汰條件（沿用，不變）：fast9+09c 上 musl 靜態對 glibc 動態 C 的牆鐘差 <5%（或 ≤負對照漂移 2 倍）→ **關閉**。最大可能影響本來就 ≤6%（對 CA-1 v2 16.8 ms）。
- 被撤回：「靜態＝少 stop」「`/proc/self/maps` 是 Rust 多付的唯一原因」。

### LR-2 v2　對「每次工具呼叫都會執行」的 Python 工具：先硬化＋pyc，再看編譯化；**以實際工具、非空程式裁定**
- 假說 H-LR2'：對 per-call、fail-closed 的工具，Python **硬化後（`-I -S -E`＋pyc）**仍比編譯版慢 ≥10×（扣基線）→ 編譯化；<5× → 只做硬化。
- 證據：E4b：f8-redline 硬化＋pyc 後仍 ≈19×（扣基線）；硬化本身即可省 17–31%。
- 凍結的裁定母體：**實際工具腳本**（含其匯入），不是 `python -c pass`（R02 的 4.2× 與我的 5× 淘汰線所描述的是不同母體；二者分歧留存，見 §5）。
- 已知母體：repo 內 per-call Python 只找到 `f8-redline`（已 Rust 化）；Hybrid2 relay 屬 per-session。**其他 per-call Python 工具：repo 外（`~/.claude/hooks` 等）`null`，需實機清點**。
- 維護成本：Rust 4,135 行 vs 778 行（5.3×，n=1）、綁 CPython 3.12.3 字元表；drift guard 與差分測試須續存。**不建議為其他工具複製這條路，除非先量到 ≥10×**。
- 淘汰：呼叫頻率 <1 次／分鐘，或硬化後比值 <5×。

### LR-3 v2　常駐 daemon：**先決定並行模型與信任邊界，再談語言**（取代舊的「請求率」規則）
決策順序（每步可被反駁）：
1. **信任邊界**：輸入是否來自較低信任方（guest）？是 → 驗收必含 (a) sanitizer 突變 fuzz（R01 方法）0 報告，(b) 身分以核心提供者驗證（`SO_PEERCRED`＋`TracerPid`），不信客戶端自報。**這與語言無關**（E6）。
2. **並行模型**：最大同時在途「重」請求數 K 與單請求 CPU＋syscall 量。K≥2 且單請求 ≥1 ms → 不得用單行程多執行緒 Python（R05：6–19×）；改多行程 worker 或 C／Rust 單行程。**換並行模型常比換語言便宜**。
3. **共用**：多 repo／多 agent 優先共用一個 daemon（R02：13.9 MB 為固定稅）。
4. **語言**（最後才決定）：需 async-signal-safe、`LD_PRELOAD`、與 glibc 內部互動 → C；解析複雜不可信格式且會長期演化 → 記憶體安全語言或「C＋fuzz 閘」二選一；其餘看維護成本。
- 證據更新：E3（解析層）依舊——函式庫勝過語言（simdjson 勝 serde_json 7×，serde_json 勝 jansson 2×）；穩態 K=4 Python 約 10× CPU。**但 E3 不能用來否證 GIL**（R05 的反駁成立）。
- 淘汰：若 P-R07-2 顯示 Hybrid2 慢化主因是直譯器建置或分配器，則「為效能重寫 Hybrid2 daemon」關閉。

### LR-4 v2　Hybrid 2.0 慢化的歸因：**四因子設計**
因子：(a) 直譯器建置（PGO／LTO／computed goto；Termux 3.14 vs Ubuntu 3.12）；(b) **分配器**（Bionic scudo vs glibc；`PYTHONMALLOC`，R02 雲端 +36–40%）；(c) 版本（3.14 vs 3.12）；(d) **GIL／執行緒模型**（daemon 內 `os.walk` 在 worker 執行緒；R05 convoy 6.4–13.5×）。
- 設計：同一份 `f8_hybrid2_*.py`、同一組四路負載；格：Termux Py3.14（現行）／PRoot Ubuntu Py3.12／（可行時）Termux 上 `PYTHONMALLOC` 切換／daemon 改「多行程 worker」。記錄 daemon 的 utime＋stime、thread 數、`voluntary_ctxt_switches`（R05）。
- 先凍結：(b) 單獨解釋 ≥30% → 解法＝路由到 glibc Python（不改語言）；(d) 的多行程版把四路 makespan 恢復 ≥1.4× → 解法＝改並行模型；三者皆不達 → `ROOT CAUSE NOT PROVEN`。
- 淘汰：「Rust 重寫 Hybrid2」在 (a)(b)(d) 任一單獨解釋 ≥70% 時關閉。

### LR-5 v2　語言×架構：**不立案，保留為對照知識**
- R06 的雲端池實驗加我的推導：proot-next 相對上游 PRoot 的收益來自**架構**（每 syscall 一次往返＋只攔路徑類＋多 supervisor），與 Rust 無關；對已是單一 stop 的 fast9+09c 無預期優勢（單 tracee ≈25 µs≈一次 stop；池只提升多 tracee 聚合，與 autoshard 同題）。
- 補充觀察（原始碼，非量測）：proot-next 20,265 行 Rust 有 308 處 `unsafe`（grep，含 shim／測試）；README／ARCHITECTURE 無 Android／Termux 描述；自述「tracee 自己執行的少數 syscall 仍走主機路徑，競態可落在 symlink 指向處」，與 F8 的 F14／F15 驗證紀律不同——**我未建置、未執行它**。
- 重開條件（任一）：(i) 裝置上可啟動且 `git status` 8.7k 檔 ≤0.8× fast9；(ii) 多 tracee 聚合 notify ≥2× 優於同 M 的 ptrace 多 shard（R06 的凍結判準）且同核／跨核比 >0.6。加 R04 的 GUI 共存 p99。
- 被淘汰：「採用 proot-next」「以 Rust 重寫 PRoot」（無證據支持其價值來自語言；`PTRACE_O_EXITKILL` 之類的上游問題是一行 C 補丁，O10）。

### 被淘汰／撤回清單（本輪新增）
GPU 資源管理 Rust 綁定（R04 關閉）；「靜態連結以減 stop」；「`/proc/self/maps` 為 Rust 多付的唯一原因」；「請求率低 ⇒ GIL 不是主因」；「Rust 重寫 Hybrid2 daemon（無歸因前）」；「語言決策規則以請求率為第一條」。

## 3. 記憶體安全在 F8 常駐 daemon 的實際價值（依 R01 的 fuzz 與 E6 重新評估）

**威脅模型**：呼叫者是**同 uid 的 guest 行程**（PRoot 不是安全邊界）；daemon 在 PRoot 外、帶 Termux 原生視角，被設計成「為呼叫者起新 tracer」。若 daemon 被記憶體錯誤劫持，對手得到的是**PRoot 路徑翻譯之外的原生程式碼執行**——這不是新權限等級（同 uid），但等於**繞過 rootfs 限制與 F14／F15／fake_id0 的保護語意**（章程紅線：不得為效能放寬安全限制）。所以價值不是零，也不是「防遠端攻擊」。

**R01 的兩類真實缺陷與 E6 的對照**

| 缺陷類 | C（原版） | Rust（慣用） | Rust（直譯 C） | 修補成本 |
|---|---|---|---|---|
| ① argv 陣列未計 tracer environ 項數，堆積寫入溢位；**>約 60 個變數即觸發，非惡意** | 899／1074 筆 ASan | **不可能**（`Vec`） | 不可能 | C：算式一行＋fuzz 驗收 |
| ② 宣告 `elen` > 實際長度，讀取溢位 | ASan 報告 | `.get()`→錯誤，0 panic | **panic 110–146／2000**（確定性崩潰） | C：`memchr` 邊界；Rust：必須用 `.get()` |
| ③ client 自報 T → confused deputy | 存在 | **照樣存在**（E6 證實） | 照樣存在 | `SO_PEERCRED`＋`TracerPid`（語言無關） |
| ④ `exe` 白名單、TOCTOU（檢查後讀 `/proc/<pid>`）、環境注入等邏輯錯誤 | 存在 | 存在 | 存在 | 設計與測試 |
| ⑤ FFI 區段（`recvmsg`／`cmsghdr`、`fork`／`execve`） | C 本身 | **`unsafe`，同樣有 C 級風險**（std 無穩定 SCM_RIGHTS，E2 §1） | 同左 | 縮小 `unsafe` 面＋fuzz |

**Rust 能防**：①（整類）、②（轉為確定性失敗而非 UB）。**Rust 不能防**：③④、⑤、以及「確定性失敗＝拒絕服務」——慣用的邊界檢查把 UB 變成 `Err`，但**偷懶寫法變成 panic**；daemon 以 `panic=abort`（f8-redline 的 `Cargo.toml` 用 `unwind` 就是為了這個）會整個倒下，R01 的「每連線 fork」才是真正限制爆炸半徑的東西，而它與語言無關。

**C＋sanitizer／fuzz 的替代成本（雲端實證，非手機）**：R01 的 ASan＋突變 fuzzer 數分鐘內找到 ①②（兩個種子 899／1074 筆）；修正後 3 種子各 2000 則 0 筆。成本：一份 `fuzz.py`＋ASan 建置＋一段 CI 紀律。`ASan 在 Termux/Bionic clang 是否可用：未查證`；但解析層邏輯與平台無關，**在雲端 x86 對解析層做 sanitizer fuzz 即可覆蓋 ①②**，不必在手機上跑。覆蓋不到：aarch64／Bionic 的 ABI 與 `cmsghdr` 佈局差異。Bionic 的 scudo 對堆積溢位有額外執行期偵測（`假說`，未驗）。

**我的重新評估（結論有條件，可反駁）**
1. 對 **CA-1 現有的 C daemon**：**C＋ASan fuzz 閘＋`SO_PEERCRED` 閘＋每連線 fork 已足夠**；Rust 的邊際價值＝免去「未來每次改解析層都要重跑 sanitizer」的紀律成本，**只有當解析面會長大才值得**。因此**我不主張把 f8d 換 Rust**。
2. **記憶體安全的真實價值被 R01 的發現重新定位**：它主要擋「正常但多變的輸入」（>60 個環境變數）造成的**可靠性缺陷**，不是遠端攻擊；這使「為了安全改寫」的成本效益比低於我第一輪的暗示。
3. **重開條件（任一）**：解析面新增不可信格式（JSON 控制訊息、多欄位協定）；sanitizer fuzz 在修補後仍持續找到新類；daemon 需長期多人維護而無 fuzz CI。
4. 反證條件：若有人在 CA-1 的 C daemon 修正版找到 fuzz 漏掉的記憶體缺陷（黑箱突變 ≠ 覆蓋導向，R01 已自述），則上述結論往 Rust 傾斜。

## 4. 是否有值得獨立成候選的 Rust／混合語言方案？

**結論：目前沒有；我不提 CA-9。** 理由：每一個我曾想過的 Rust／混合方案，在證據下都落在「語言以外的變數」上：
- CA-1 daemon 換語言：效能無差（E2），安全面 C＋fuzz 可達（§3）。
- Hybrid2 重寫：成因未分離（LR-4 的四因子）；若成因是 (a)(b)(d)，修法是換直譯器／分配器／並行模型。
- proot-next 類 Runtime：收益來自架構（R06），對 fast9 無預期優勢。
- 單一整合 daemon（CA-1＋CA-2＋工具路由）：記憶體節省已由「單 daemon 共用」取得（R02／R05）；整合會把不同信任等級（CA-1 處理 guest 輸入；Hybrid2 有凍結治理）放進同一爆炸半徑，且 O9 讓 CA-2 daemon 趨近消失。**淘汰**。

**唯一我願意留的「條件式 CA-9」（不是現在）**：*新的 fail-closed、每次呼叫都執行、且與 CPython 語義無耦合的 hook／client，在設計時直接以編譯語言寫（Rust 或 C）*。
- 範圍：僅**新增**工具，不移植既有 Python。
- 重開／採用門檻：先量該工具的硬化＋pyc 比值 ≥10×（扣基線）。
- 淘汰：<5×；或需要 CPython 語義對等（正則／JSON／shlex 的逐位元對照）——此時 f8-redline 的 5.3× 行數與版本耦合成本會再現。
- 這其實就是 LR-2 v2 的規則，不獨立成候選。

## 5. 保留的分歧（誠實列出）

1. **R02 vs R07（LR-2 母體）**：R02 以 `-c pass` 的 4.2× 主張低於淘汰線；我以實際工具（E4b，≈19× 扣基線）主張高於。不是數據衝突，是母體選擇；**裝置上兩者都要量**（P-R07-1 加一格：實際工具硬化版）。
2. **R03 vs R07（`/proc/self/maps` 的歸因）**：同意 raw open/read/close＝+1；我的 `fopen/fread` 型態實測 +5、加 libgcc_s +1 ≈ +6 ≈ Rust 的 +7；R03 認為證據不足。牆鐘上兩者都無法證明（負對照漂移與效應同量級）。留存為 `未決，影響 ≤0.3 ms`。
3. **R05 vs R07（GIL）**：我接受「不能因請求率低否定」；但**仍不接受「已證 GIL 是 0.608× 主因」**——裝置 daemon 實際結構（in-process `os.walk` vs 子行程）、3.14 vs 3.13、x86 vs 手機都未量。四因子設計（LR-4 v2）才能裁定。
4. **R01 vs R07（Rust 的價值）**：R01 認為缺陷「靜態可由 sanitizer 在數分鐘內找到、修好後乾淨」；我同意，但保留：**黑箱突變 fuzz 的 0 報告≠安全**；而 Rust 把類別①整類消除是**結構性**的，不依賴 fuzz 覆蓋率。這是「成本結構」的分歧（紀律 vs 語言），**不是結論分歧**：我同意 CA-1 維持 C。
5. **Opus／R06 vs R07（proot-next 價值）**：我與 R06 同意「來自架構」；但**我仍無法排除**它在 Android 上因「一次往返」對**上游未補丁 PRoot**（非 fast9）的 Termux 使用者有價值——對 F8 現役無關。以 `無法判定（需手機）` 保留，且我**未建置**它。
6. **外部自報數字**：全部降為假說；我沒有任何一項重現。
7. **自己的未決**：Termux 上 rust／clang／ASan／simdjson 套件可用性、`aarch64-linux-android` 目標的連結器、所有裝置數字——`null`。

## 6. 更新後的實機任務包（只列變更；皆需授權、隔離前綴、不碰 Stable、不改現役）

- **P-R07-1′（縮小）**：對象僅 CA-1 client 的 {glibc 動態 C、musl 靜態 C／Rust}＋**實際 f8-redline 硬化＋pyc 版 Python**；**fast9+09c 副本**；n≥500、ABBA 三輪、含位元組相同的負對照；同時記 `wait4`（tracer）與 `sysenter`（R01）兩口徑（如能取得）。先凍結：musl 對 glibc 的差 ≤ 負對照漂移 2 倍 → 關閉 LR-1；Python-硬化對編譯 <5×（扣基線）→ 關閉 LR-2 的裝置動機。缺任一格 → `INVALID`。
- **P-R07-2′（四因子）**：如 LR-4 v2；加 (d) 多行程 worker 版與 `voluntary_ctxt_switches`／thread 數；先凍結判準見上；授權：隔離前綴、不改部署的 Hybrid 2.0。
- **P-R07-3′（縮小，條件式）**：僅當 CA-1 的裝置判準通過才做 daemon 語言對照；預先確認 Termux 的 `clang -fsanitize=address` 煙霧測試（唯讀）是否可行。
- **P-R07-4**：併入 R06 的 `notifpool.c` 裝置包（不重複）；加 R04 的 GUI 共存 p99。
- **P-R07-5（新，唯讀）**：清點 `~/.claude/hooks`、MCP shim 中的 per-call Python 腳本（只列檔名、行數、匯入），給 LR-2 的母體。

## 7. 誠實界限與工具錯誤

1. 全為雲端 x86_64、上游 PRoot；aarch64 實際執行、Bionic、app seccomp、fast9+09c 皆 `null`。
2. E1b：每格 3×500 次，負對照漂移 0.22 ms，**只有 musl（−1.34 ms）可辨**；其餘「差異」不得引用為顯著。
3. E4b：只有 `f8-redline` 一支工具（n=1 工具）；pyc 版以模組＋`sys.path` 啟動，**與實際部署方式（Claude 以指令呼叫）的差異未驗**。
4. E6：只移植**解析層**（不含 `recvmsg`／fork／exec／ASan 對 C 的重跑）；R01 的 C 數字為其自報（我讀了原文與日誌大小，未重跑）。Rust 兩個版本是我寫的；「慣用／直譯 C」的區分是我的設計，其 panic 數由 fuzzer 隨機產生（3 個種子）。
5. 我仍**未建置 proot-next**（上輪被權限分類器拒絕，未繞過）。Hybrid2 的 `os.walk` 位置來自靜態 grep（`f8_hybrid2_tools.py:505、616`），**未執行**該 daemon。
6. 工具錯誤留痕：(a) 本輪第一次嘗試把 `rm -rf target` 寫進指令被安全檢查擋下（上輪事）；(b) E4b 的 pyc 版需 `sys.path.insert`，我先用 `-I -S -c` 驗證輸出與原版一致（對 `killall` 輸入皆 deny）再計時；(c) E6 首次編譯無錯誤輸出（只過濾 error），以 `ls f8parse` 確認產物存在；(d) 上輪 E3 的 Python 紅對照缺陷已在第一輪聲明作廢。
