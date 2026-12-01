# Opus 首席研究員 第二輪紀錄（2026-12-01）

> 本輪 Opus 的角色：轉交原文、補充新事實、回應對 Opus 第一輪結論的攻擊。所有雲端結果標 `CLOUD-x86_64-VM`。

## 對 Opus 第一輪結論的攻擊與回應

| 原主張 | 攻擊者 | 攻擊內容（摘自原文） | Opus 回應與修正 |
|---|---|---|---|
| O1 同核配置可砍掉大半 stop 成本 | R03 第二輪 | 在目標核放忙迴圈後，跨核成本（C1 段約 8 µs）不降 → 雲端的跨核成本主要是 **IPI 虛擬化**（vmexit），不是 idle 退出；外推到手機更弱。綁到忙核比未綁慢 1.38×；4 路並行全綁同核慢 2×，各綁不同核仍快 1.46×；P1 上線後邊際收益推導約 7–19% | **接受削弱**。O1 改為條件式：「每個 shard 一顆閒核、可重挑、不碰 GUI」（與 R03 H1 v2 一致）；P1 上線後的收益上限下修。但見下方 O8：手機本身可能也是 VM 式 IPI。 |
| 「`wait_task_inactive()` 解釋自旋矛盾」（第二輪簡報中的機制假說） | R03 第二輪 | 第 1 個 ptrace 請求只比第 2 個多 0.3–1.3 µs；30,000 個 stop 沒有 jiffy 峰；8 µs 花在放行呼叫本身 | **部分推翻**。這個機制存在但量小，在雲端不是主導項，也解釋不了手機自旋無效。保留為次要項。 |

## O7　Claude Code 的 git 呼叫環境（二進位靜態觀察，`CLOUD`）

本研究容器內 Claude Code 2.1.333（`/opt/claude-code/bin/claude`）的字串顯示：一般 git 讀取設 `GIT_OPTIONAL_LOCKS="0"`；一條 `status --porcelain=v2 -z --untracked-files=normal --ignored=no --no-renames --ignore-submodules=all` 設 `GIT_OPTIONAL_LOCKS="1"`（會寫回 index，fsmonitor token 可前進）；另有一組呼叫帶私有 `GIT_CONFIG_GLOBAL` 與 `GIT_CONFIG_NOSYSTEM=1`，所以 `core.fsmonitor` 必須寫在 repo 本地 `.git/config`。R05 第二輪已在雲端驗證：私有 `GIT_CONFIG_GLOBAL` 下本地設定仍生效。**手機上的 Claude Desktop 版本未確認**，列入實機任務（讀其 git 子程序的 `/proc/<pid>/environ`）。

## O8　新假說：手機上的跨核喚醒本來就是「VM 式」的（Gunyah／EL2 虛擬化 GIC）

**動機**：R03 證明雲端的跨核成本主要是 IPI 虛擬化，因此「VM 數字不能外推到裸機手機」。但手機不一定是裸機：
- Qualcomm 公開資料：Gunyah 是 Type-1 hypervisor，「GIC 在 hypervisor 層（EL2）虛擬化」、「中斷由 hypervisor 處理後路由到指定 VM」，並列出「de-privileged VMs, including the primary VM」為其特色；Qualcomm 也表示在自家晶片上以 Gunyah 取代 pKVM 支援 AVF。
- 裝置既有量測：`PTRACE_CONT` 8.2 µs（`PROOT-STAT-COST-01`），與雲端 VM 的 C1 段 8.7 µs 同量級；裝置每 stop 30–38 µs 也與雲端跨核 27–31 µs 同量級。裸機 ARM 的 SGI 發送是一次系統暫存器寫入，若真是裸機，很難解釋 8 µs 的放行呼叫。

**假說 H-O8**：POCO F8 Ultra（SM8850）上 Android 以 Gunyah primary VM 執行，跨 CPU 的 IPI 需經 EL2 處理；因此手機的「跨核 W」與雲端 VM 同屬虛擬化量級，同核配置在手機上的相對收益**不會**因「手機是裸機」而消失。

**可反駁**：DP-00＋DP-01 量到 (a) 手機同核／跨核 pipe ping-pong 單程差 < 3 µs，或 (b) 手機 mechbench `ptrace-secc` 同核／跨核比 > 0.6 → 推翻 H-O8（手機跨核便宜），O1 在手機上只剩小收益。

**實機判定（唯讀、便宜）**：`ls -l /dev/gunyah /sys/hypervisor 2>&1`、`getprop | grep -i -E 'hypervisor|gunyah|virt'`（ADB lane 5038，與 R06 AVF 查詢 P1 合併）；R03 的 `r03probe pp` 同核／跨核／跨叢集三組。

**先前技術**：Gunyah 與 GIC 虛擬化是既有技術；把「hypervisor 下的 IPI 成本」與「PRoot ptrace 會合成本」連起來的解讀未見先前討論（查證不完整，不宣稱首創）。

## 本輪 Opus 的協調紀錄

- R04 第一輪晚交，R04 第二輪單獨啟動，並追加 MIT-SHM 深化題：PRoot 的 sysvipc 是 PRoot 內模擬，PRoot 外的 Termux:X11 可能看不到 SysV 區段；MIT-SHM 1.2 的 fd 傳遞是否可繞過。
- O7 中途補給 R02、R05（兩人都在處理 NCL 的 token 持久化）。
- R02 第一輪曾誤寫入共用 `lab/repo` 後自行清除；Opus 已確認 `lab/repo` 為乾淨狀態（`git status --porcelain` 無輸出）。
