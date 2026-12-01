# F8-X 三輪討論紀錄（含 R07 交叉輪、Haiku 反證與 Fable 裁決的承接）

> 本檔是**索引與結論流向**，不是原文。代理之間沒有原生通訊：每一輪由 Opus 以檔案轉交簡報、原文與交叉意見，本檔不虛構代理間對話。原文一律以 [`rounds/`](rounds/README.md) 與 [`reports/`](reports/README.md) 為準；若本檔與原文不符，以原文為準。
> 全部雲端數字為 `CLOUD-x86_64-VM`（上游 PRoot `c0b2d09`、x86_64），手機數字 `null`。

## 0. 流程與獨立性限制

| 階段 | 參與者 | 簡報 | 產出 |
|---|---|---|---|
| 第一輪（獨立探索） | R01–R06、Opus | [`ROUND1-BRIEF.md`](rounds/ROUND1-BRIEF.md)、[`LAB-MANUAL.md`](rounds/LAB-MANUAL.md) | `R0x-round1.md`、[`OPUS-ROUND1.md`](rounds/OPUS-ROUND1.md) |
| 第二輪（交叉辯論） | R01–R06、Opus | [`ROUND2-BRIEF.md`](rounds/ROUND2-BRIEF.md) | `R0x-round2.md`、[`OPUS-ROUND2.md`](rounds/OPUS-ROUND2.md) |
| Haiku 第一輪 | H1–H4 | [`HAIKU-BRIEF.md`](rounds/HAIKU-BRIEF.md) | [`04-HAIKU-COUNTER-EVIDENCE.md`](04-HAIKU-COUNTER-EVIDENCE.md) |
| 第三輪（架構競爭） | R01–R06、Opus | [`ROUND3-BRIEF.md`](rounds/ROUND3-BRIEF.md) | `reports/R0x-FINAL.md`、`R0x-matrix.json`、[`OPUS-ROUND3.md`](rounds/OPUS-ROUND3.md) |
| 試算表特派研究 | H5–H8（使用者追加） | 使用者提供的私人試算表 | `04` 的 H5–H8 段 |
| R07 三輪（使用者追加） | R07 ↔ R01–R06 | [`R07-BRIEF.md`](rounds/R07-BRIEF.md)、[`R07-CROSS-BRIEF.md`](rounds/R07-CROSS-BRIEF.md) | [`R07-round1.md`](rounds/R07-round1.md)、`R0x-r07-cross.md`、[`R07-round2.md`](rounds/R07-round2.md)、[`reports/R07-FINAL.md`](reports/R07-FINAL.md) |
| Haiku 第二輪 | H1–H4 | [`HAIKU-R2-BRIEF.md`](rounds/HAIKU-R2-BRIEF.md) | `04` 的第二輪段 |
| 最終裁決 | Fable 5.2 | [`FABLE-BRIEF.md`](rounds/FABLE-BRIEF.md) | [`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md)、[`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) |

**已知獨立性限制**：Opus 在第一輪前做的 t1–t3 放在共用 `lab/`，研究員可見（R05 明確引用 `lab/t2`）。第一輪中與 Opus 相同的發現（例如 `.l2s` 來自 `core.createObject=link`）只能算「可能的獨立重現」。

## 1. 第一輪：獨立探索

每位研究員提出 3–5 條假說並做雲端原型。對後續影響最大的是：

| 來源 | 主張 | 第一輪狀態 | 最終去向 |
|---|---|---|---|
| Opus O1／R03 H1 | 同核配置：每 stop 成本主導項是跨 CPU 會合；真 PRoot `git status` 643 → 304 ms | 雲端成立 | 第二輪大幅削弱 → CA-4 條件式開關（ADR D3） |
| Opus O3／R01 H-R01-2 | `.l2s` 大宗來自 git 的 `core.createObject=link`；改 `rename` 寫入快約 1.6× | 雲端成立（非完全獨立） | CA-3 → ADR D2（只取向前部分） |
| Opus O4 | PRoot 吞掉 tracee 自己的 seccomp SIGSYS（`event.c` `case SIGSYS`） | 原始碼定位＋雲端重現 | 措辭經 Haiku H4-07 修正為「原始碼定位的機制＋雲端重現；裝置未驗」 |
| R01 H-R01-1 | 移除 PRoot heap 模擬 | 原型 | 降為雜項（約 0.1%） |
| R02 H1／H3 | Python zygote；inotify fsmonitor＋untrackedCache | 原型 | zygote 縮限（5 缺陷）；fsmonitor 併入 NCL v2 → 最終延後 |
| R04 H1 | SysV shm 缺席造成 PutImage 稅 | 推導 | 第二輪自行大幅削弱；CA-7 最終撤銷架構身分 |
| R05 H1 | 原生變更日誌服務（NCL） | 原型，正確性全過 | 併入 CA-2 → 自製 daemon 最終淘汰 |
| R06 H1–H4 | libc 站點分派、Tier Router、AVF Tier-V、粗粒度遠端卸載 | 原型／可行性 | 站點分派降為覆蓋保險；AVF 永久關閉；遠端卸載淘汰 |

## 2. 第二輪：交叉辯論

規則：每位研究員攻擊指定對象，並回答點名問題；Opus 的結論不享豁免。

| 被攻擊主張 | 攻擊者 | 攻擊重點 | 結果 |
|---|---|---|---|
| O1 同核砍掉大半 stop 成本 | R03 | 目標核放忙迴圈後跨核成本不降 → 雲端跨核成本主要是 IPI 虛擬化；綁忙核慢 1.38×；4 路全綁同核慢 2× | **Opus 接受削弱**；O1 改為「每 shard 一顆閒核、可重挑、不碰 GUI」 |
| `wait_task_inactive()` 解釋自旋矛盾 | R03 | 第 1 次 ptrace 請求只多 0.3–1.3 µs，30,000 stop 無 jiffy 峰 | **部分推翻**，降為次要項 |
| 同核對 GUI／Electron | R04 | Cursor scroll 0.96、type 1.33 核，單核綁定必然飽和 | 同核限 CLI shard（<0.7 核） |
| R06 libc 站點分派取代 LD_PRELOAD | R01、R02、R03 | 紅色對照成立（靜態 C、Go 必漏），但 `resolve()` 驗證下限約 1.15 µs，不比現役快 | 「取代」被推翻；降為覆蓋保險 |
| R02 zygote 37× | R01 | hash seed、env／argv、併發序列化、孤兒、BrokenPipe 共 5 個缺陷；tracer 歸屬把共用 tracer 做回來 | 部分成立，縮限為可預載的解譯器 |
| R01 `createObject=rename` 對 F13–F15 | R05 | 原生 `git fsck` 在 link 模式報 bad sha1；F13 可在遷移後退場，F14／F15 必須保留 | 成立；「F13 退場」最終被 Fable 否決 |
| NCL 推廣到 rg／find | R06 | 只吃枚舉；內容搜尋推翻 | NCL 收斂到 git |
| H-IDLE（cpuidle 為跨核主因） | R06 自攻 | VM 上推翻 | 手機無法判定 |

Opus 本輪新增：**O7**（Claude Code 的 git 呼叫：`GIT_OPTIONAL_LOCKS` 0／1 混用、私有 `GIT_CONFIG_GLOBAL`＋`GIT_CONFIG_NOSYSTEM=1`）與 **O8**（手機 IPI 可能經 Gunyah EL2；後來被 Fable 判為「對決策不必要」）。

**第二輪後的轉折**：R02 與 R01 量到冷開 PRoot 只約 5 ms、純 bash 編舞空殼 shard p50 101.5 ms（`tail` 輪詢約 25 ms）→ **派送固定成本才是 P1 之後的主導項**。這是本研究最重要的發現（專案內部盲點，非業界首創），見 [`ROUND3-BRIEF.md`](rounds/ROUND3-BRIEF.md) 第 1 點。

## 3. Haiku 第一輪（夾在第二、三輪之間）

四位 Haiku 分工：H1 引用與數據核對（28 項成立、8 項反證）、H2 統計方法、H3 邊界條件與紅線、H4 原創性與先前技術。實質改變結論的條目：

| ID | 內容 | 改變了什麼 |
|---|---|---|
| H2-01 | R03「派送中喚醒成本 <1%」未乘次數：539 stop × 2 喚醒 × 13–20 µs ≈ 14–22 ms | 成本模型 §5 修正；CA-1 與 CA-4 交互改列待測 |
| H4-03 | git 2.55 已內建 Linux fsmonitor daemon | Opus 做 O9 驗證（282.4 → 21.3 ms，跨 PRoot 邊界）；自製 daemon 降為過渡，最終淘汰 |
| H3 F-1 | tracer 被殺時 tracee 存活 | Opus 做 O10：SIGTERM／SIGKILL 不清、SIGQUIT 清、`PTRACE_O_EXITKILL` 讓 SIGKILL 也清（每臂 n=5） |
| H3 F-2 | CA-1 fd 直通改變背景工作語意（`cmd &` 讓讀端阻塞 3005 ms） | Fable 裁定 CA-1 預設改 relay |
| H3 F-3 | `checkStat=minimal` 漏報同大小、還原 mtime 的改寫 | CA-1N HOLD 的理由之一 |
| H4-07 | 「PRoot 吞 SIGSYS」稱根因超出證據 | 措辭修正（部分反駁） |

試算表特派研究 H5–H8：**H5-1** 核對到 DroidDeck 在同 SoC（SM8850）記錄了同核效果（stat 25.8 → 14.0 µs），使 CA-4 從「雲端推導」變成「有同 SoC 第三方證據但 F8 app UID 未驗」；H6、H7 大量降級原創性主張；H7 使 O10 不列上游投稿。

## 4. 第三輪：架構競爭

Opus 把候選整理為 CA-1～CA-8，每位研究員主筆一項並給全部候選評分（[`07-CANDIDATE-MATRIX.md`](07-CANDIDATE-MATRIX.md)）。Borda（七人）：CA-1 46、CA-3 43、CA-2 36、CA-5 28、CA-4 15、CA-8 12、CA-7 9、CA-6 7。

| 候選 | 主筆 | 第三輪的關鍵量測或論點 | 主要挑戰 |
|---|---|---|---|
| CA-1 派送重構 | R01 | 151 → 16.8 ms（v2，n=20）；編舞約 24 exec、539 stop 在介面 tracer 上 | Haiku F-2 背景語意；R07 記憶體安全 |
| CA-1N 簿記 git 直通原生 | R01（Opus 提出） | uid 翻轉全量重算 70.2 vs 19.6 ms，`checkStat=minimal` 消除 | 拒絕清單式安全閘；只兩人評分 |
| CA-2 NCL v2 | R02 | 672 → 28.7 ms；影子 index 兩個紅色對照（靜默丟失 `git add`） | `.git` 寫入政策；基準錯置（Fable 指出） |
| CA-3 源頭消除 | R05 | 1.61×（原生 1.05×）；遷移器拒絕指向 `/etc/passwd` | 遷移器未對裝置 `PROOT_L2S_DIR` 驗 |
| CA-4 條件式同核 | R03 | 1.58–1.70×；並行各綁不同核 1.46×；P1 後邊際 2.5–19% | 門檻三處不一致（Fable 指出） |
| CA-5 攔截覆蓋 | R06 | `__xstat` 補齊後 0 → 219 次 | 對 P1 零影響 |
| CA-6 逃生口 | R06 | AVF 依本機總表關閉；`sigsys-probe` 只查 | — |
| CA-7 顯示 | R04 | MIT-SHM 開／關 0.30／0.68 核，上限約 0.04 核 | 顯示線已暫停 |
| CA-8 Agent 資源治理 | R05 | 量測與治理規則 | 非效能架構 |

## 5. R07 交叉三輪（Rust 適用性，使用者追加）

1. **R07 第一輪**：語言與架構分離；提出 LR-1（啟動 stop 預算）～LR-5；量到 simdjson 對 serde 在 300 鍵約 7×、小負載約 1.4×（差距來自演算法而非語言）；Rust std 啟動會開 `/proc/self/maps`。
2. **六位研究員回應**：最重要的是 **R01 對自家 CA-1 daemon 做 ASan／UBSan fuzz，找出 heap 寫入越界、stack 讀取越界與 confused deputy（T 由 client 自報）**，修正為 `SO_PEERCRED`＋`TracerPid` 身分閘後同一 fuzz 0 報告；R01 同時撤回「靜態連結＝少 stop」。R06 做了 USER_NOTIF 執行緒池原型。
3. **R07 第二輪**：Rust 版解析層 fuzz；LR-1 降級（口徑會翻轉結論）；Opus 裁定 LR-2 入場判準為「實際工具、雙方硬化旗標、扣除 PRoot 啟動基線的端到端比值」。「19×」無法重現，改引 6.8–8.2×（PRoot）、21.3×（原生）。
4. **結論**：沒有獨立 Rust 候選；Rust 的價值在「記憶體安全閘」，而 confused deputy 與語言無關。

## 6. Haiku 第二輪

複核 Opus 處置、O9、O10、R07。實質影響：

- **H1R2-2**：矩陣中位數表貼錯（Opus 操作錯誤），已以彙整腳本輸出重寫。
- **H2R2／H3R2**：DP-01 的溫度感測器讀不到時靜默放行 → 改為任一讀不到即停；加執行時限與 `STOP` 檔。
- **H3R2**：EXITKILL 的生命週期取捨列為裁決題（Fable 判為比所述輕，§2.8）；O9 內建 daemon 在 `.git` 內留 socket／cookie。
- **H4R2-04**：「記憶體安全只防可靠性」不成立——daemon 以原生身分處理 guest 可控輸入，記憶體錯誤即沙箱外程式碼執行。Fable 據此加強 C 語言閘門。

## 7. Fable 最終裁決如何承接三輪

見 [`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md) §8。Fable **不採用 Borda 排序作為依據**（評分早於 DroidDeck 證據、CA-1N 只有兩人評分、評分是判斷不是量測），並從第一性原理改判：

| 三輪後共識 | Fable 改判 |
|---|---|
| CA-1 第一，價值在 8.6× 牆鐘 | 仍第一，但價值在「把編舞從介面 tracer 上拿走」（stop 數、p99）；預設 relay；須先與 v1.5 shell 瘦身版比較 |
| CA-2 第三順位 | 延後：雲端倍率對的是無 fast path 的 PRoot；自製 daemon 與影子 index 淘汰 |
| CA-1N 第 3′ | HOLD：拒絕清單維護成本無界 |
| CA-3 含遷移器與 F13 退場 | 只取 `createObject=rename`，放 guest `/etc/gitconfig`；F13 不退場 |
| CA-4 以 IPI 單價判定 | 只由端到端比值判定；新增 H-FREQ |
| EXITKILL 生命週期代價顯著 | 部分否決：存活 tracee 本來就不可用 |

## 8. 未解的爭點（交給實機或補件）

| 爭點 | 為何未解 | 去向 |
|---|---|---|
| 手機「自旋無效」vs DroidDeck「自旋有效」 | 條件不同（app UID vs adb shell、量法）；H-FREQ 未測 | S4（R03）＋DP-01／DP-PT 跨核自旋臂 |
| 裝置 200 ms 派送的組成 | 雲端關掉了 `am` 路徑 | P-CA1(a) |
| v1.5 能否逼近 v2 | 沒人量過 | S1（R01） |
| relay 能否同時「不阻塞」與「背景不收 SIGPIPE」 | 原型只有 fd 直通 | S2（R01） |
| Claude 的 git 是否讀 system 層設定 | O7 看到部分呼叫帶 `GIT_CONFIG_NOSYSTEM=1` | 實機任務 6 |

後續規劃見 [`10-MVP-AND-EXPERIMENTS.md`](10-MVP-AND-EXPERIMENTS.md)、[`11-ENGINEERING-TASKS.md`](11-ENGINEERING-TASKS.md)、[`12-REJECTED-AND-FAILURES.md`](12-REJECTED-AND-FAILURES.md)。
