# F8-X｜Experimental Runtime Research：研究章程（2026-12-01）

> **性質**：研究、討論、架構裁決與受治理的隔離實驗。**不是**部署授權，**不是**閘門驗收，**不是**手機實測。
> 正式部署、現役替換與本研究 PR 的合併，一律依 [`AGENTS.md`](../../AGENTS.md) 與 [`HANDOFF.md`](../../HANDOFF.md) 另行處理。

## 1. 研究目標

以第一性原理找出 POCO F8 Ultra（非 Root、Android 16、kernel 6.12.23、Termux＋PRoot Ubuntu 24.04 ARM64）作為 AI Agent 工作站時，Linux Runtime、GPU 與 Agent 工作負載的**架構級**效能上限與盲點。允許質疑、推翻或淘汰現有架構（`fast9+09c`、`f8-shard`／`f8-offload`、Hybrid 2.0、fast path 原型），不受沉沒成本限制。

不以追上游、修單點問題或搬移現成技術作為主要產出；搬移既有技術只在「原創組合」或「消除根因」時才列為候選。

## 2. 組織與流程

| 角色 | 模型 | 職責 |
|---|---|---|
| 首席研究員 | Opus 5.5 | 親自研究（雲端量測、成本模型、盲點）、統整矛盾證據、防止集體確認偏誤、提交 Fable |
| R01 作業系統與 Runtime | Sonnet 5.5 | PRoot、glibc／Bionic、ABI、syscall、相容層；哪些成本可從架構上消除 |
| R02 編譯器與程式分析 | Sonnet 5.5 | 預計算、部分求值、動態連結、重複運算消除；哪些執行期工作可提前或省略 |
| R03 ARM 微架構與記憶體 | Sonnet 5.5 | ns 級成本、快取、跨核喚醒、排程、I/O；哪些額外成本可量測可消除 |
| R04 GPU 與即時圖形 | Sonnet 5.5 | Adreno、Mesa、提交／合成／同步、幀時間與輸入延遲 |
| R05 AI Agent 與異質運算 | Sonnet 5.5 | 多 Agent 工作負載、重複 I/O、共享索引、記憶體、CPU/GPU/NPU 調度 |
| R06 替代架構與第一性原理 | Sonnet 5.5 | 不預設其他五人的架構成立；glibc 原生化、替代 Runtime、混合架構 |
| R07 Rust 適用性（使用者 12-01 追加） | Sonnet 5.5 | Rust／C／C++／Python／Shell 在 Runtime、原生 daemon、事件驅動 IPC、記憶體管理、共享索引、多 Agent 調度、GPU 資源管理、Android ARM64 原生化的效能上限、相容性與維護成本；不得預設 Rust 優於 C |
| 反證團隊 | Haiku 5.5 | 驗引用與數據、找邊界條件、統計與基準缺陷、原創性主張查核（≤5 輪） |
| 最終裁決 | Fable 5.2 | 獨立第一性原理裁決：`RESEARCH-REQUIRED` 或 `ARCHITECTURE-DECISION` |

流程：Sonnet 三輪（獨立探索 → 交叉辯論 → 深化與架構競爭）→ Haiku 反證 → Opus 統整 → Fable 裁決（必要時回補研究再交裁）。代理之間沒有原生通訊；所有交叉意見由 Opus 以檔案轉交，每輪原文保存在 [`rounds/`](rounds/)，不得虛構代理間對話。

## 3. 研究領域（下限，不是上限）

X01 奈秒級效能解剖、X02 零冗餘執行架構、X03 工作負載專用 Runtime、X04 替代 Linux 執行架構與 glibc 原生化、X05 GPU 與顯示管線極限、X06 AI Agent 專用運算環境、X07 SoC 異質運算與資源調度、X08 自我分析與自我最佳化 Runtime。研究員可自行擴展。

## 4. 每項候選方案的十項必備內容

1. 技術盲點及問題定義
2. 現有架構產生該問題的根本原因
3. 可被反駁的研究假說（寫明什麼結果會推翻它）
4. 原創技術或新的架構組合（標明：既有技術／原創組合／原創實作／未驗證假說）
5. 理論效能上限與成本模型
6. 最小可行原型設計
7. 正向、負向（應紅）及差異測試
8. 相容性與失敗條件
9. 可重現的實驗方法
10. 回退及淘汰條件

缺乏先前技術查證時，不得宣稱全球首創。

## 5. 統一比較基準

基準組：原版 PRoot（`termux/proot` `c0b2d09`）、現役 `fast9+09c`、最新 fast path 原型（補丁 10–14＋`libf8fp.so`）、Termux Native（Bionic）、glibc 原生化或其他替代 Runtime 候選。

量測：單次操作 ns/µs、完整工作負載時間、p50/p95/p99、CPU 時間與上下文切換、記憶體與頻寬、GPU 幀時間與輸入延遲、並行吞吐、功耗／溫度／持續效能、相容性、可靠性與維護成本。不得把 syscall 局部加速直接等同應用程式整體提升（Amdahl）。

## 6. 證據紀律（沿用專案，違反即作廢）

- **雲端 ≠ 手機**：雲端結果一律標 `CLOUD-x86_64-VM`。本研究的雲端機是 Firecracker VM（Intel Xeon 2.1 GHz，4 vCPU，kernel 6.18，Ubuntu 24.04），沒有 ARM64、沒有 qemu、沒有 Android seccomp／SELinux。雲端只能回答「機制」與「相對排序」，絕對數字與裝置行為須由實機任務包回答。
- `null ≠ 0`；`INVALID ≠ FAIL`；門檻先凍結再看資料；不會失敗的對照組不是對照組；工具出錯留痕不抹除。
- 既有凍結證據（`evidence/` 已發布檔、`gate-a-a1/` 等關閉目錄）不改、不重判、不重跑。
- 雲端計時實驗一律在 `flock` 量測鎖下序列執行，避免六位研究員同時跑基準互相干擾；未持鎖的計時結果標 `NOISY` 且不得作為判決依據。

## 7. 紅線與授權邊界

- 不碰 Stable `com.termux.x11`／`:1`；不覆蓋現役 PRoot（`out8/`）、`shard2/`、`f8desk*`、`f8-shard`、`f8-offload`、`f8-git`、Hybrid 2.0 部署。
- 不重開已關閉閘門（P0/P1/P2-A/P2-B.1/P2-B.2/R6/R7/R8–R10）；Production Gate A 維持 BLOCKED。
- 不為效能放寬安全限制（例如去掉 F14/F15 路徑防護、放寬 fake_id0 語意）。
- 所有原型只在雲端隔離目錄或實機任務包的隔離前綴執行；實機任務包只產出指令、控制變因、預期與回退，**本研究不執行任何實機操作**。
- 研究授權不含部署授權；研究 PR 合併依治理另行處理。

## 8. 交付物

見 [`README.md`](README.md) 索引。目錄放在 `docs/`（可修訂、受連結與語法檢查）；雲端量測原始資料另存 append-only 的 `evidence/session/f8-x/`。
