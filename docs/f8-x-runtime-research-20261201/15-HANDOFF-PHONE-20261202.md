# 給手機本機 Opus 的交接（2026-12-02，雲端 Opus 撰寫）

> **這份文件不是授權。** 下面每一步，開跑前都要先向使用者確認一次。現役紅線照舊：
> - 不碰 Stable `com.termux.x11`／`:1`；
> - 不改現役 `out8/`、`shard2/`、`f8desk*`、`f8-offload`、`f8-shard`、`f8-git`、Hybrid 2.0；
> - 不重開已關閉的閘門，不改已發布的證據。
>
> 規則以 `AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation` 為準。

## 1. 使用者 2026-12-02 的決定

使用者看完 Fable 重新裁決的結果後說：「都同意，交接給手機那時要說清楚」。同意的是這四件事：

1. **D1 改走 B2**：v2 派送 daemon 整支用 Rust 重寫，即 `f8d7`。
   - C 版 `f8d6` **不部署**，只當差分對照。
   - Fable 改判的理由見 ADR §7.5：手機有 Rust；兩天內審查三次都找到缺陷；原本的 fuzz 有結構盲區；client 又找到一個記憶體錯誤，觸發 Fable 舊閘門第 6 條。
2. **允許一個固定版本的 crate**：`libc =0.2.191`，checksum 由 `Cargo.lock` 釘住。除此之外不用任何外部 crate。
3. **修 client 的溢位**：`f8c4.c` 已修。腳本太長時改在原地執行，不再寫出 128 KiB 緩衝區（雲端 ASan 紅綠對照）。
4. **fake-chroot-ng（`chroot-ng`）研究任務包 DP-FCNG**：只做研究比較，不部署。

**D1 與 chroot-ng 的關係（使用者 2026-12-02 補充）：兩者互補，不互相取代。**
- **D1** 處理「每個指令從 Claude 送到 PRoot guest」的派送成本：`f8-offload` 的 shell 編排與輪詢，手機實測約 200 ms。
- **chroot-ng** 處理 Linux 執行環境的底層成本：PRoot 對每個系統呼叫都要 ptrace 停兩次。
- 兩者可以並行研究，也可以同時採用。
- **要注意的耦合**：`f8d7` 的身分閘與啟動方式是以 ptrace tracer 為前提設計的：用 `TracerPid` 認定呼叫者，讀 `/proc/<T>/exe` 比對允許清單，複製 T 的 cmdline 選項與 `PROOT_L2S_DIR`。在 chroot-ng 底下沒有 tracer，`TracerPid` 是 0，`f8c4` 會直接在原地執行。所以若日後改用 chroot-ng，D1 的身分與啟動介面要另外設計（例如改以 chroot-ng 執行檔加上別的身分依據），派送本身的設計不受影響。


**沒有授權的事**：
- 任何部署：換掉 `f8-offload`、補丁 15 套到 `out8/`、`core.createObject=rename` 寫入 `/etc/gitconfig`；
- 任何現役變更；
- 以 chroot-ng 取代 PRoot（安裝到 `$PREFIX/bin` 或改 `PRUN_RUNTIME` 都算）。

## 2. 雲端已完成的部分（可以直接用；都是 `CLOUD-x86_64-VM`，不是手機實測）

| 項目 | 位置 | 狀態 |
|---|---|---|
| `f8d7`（Rust daemon） | `device-packs/ca1/f8d7/`（說明見 `device-packs/ca1/README-ca1-packs.md` 的 `f8d7` 節） | 雲端 G1–G6 與 F1–F5 全部通過：`evidence/session/f8-x/cloud-lab-20261202c-rust-b2/README.md` |
| `build-f8d7.sh` | 同上 | 建置後用 `readelf` 等檢查 7 項，任一項不過就以非 0 結束 |
| `layout.c`＋`cargo test layout` | 同上 | 雲端 x86 的 60 行逐行相同。**手機的 aarch64-android 還沒比**（G2） |
| `f8c4.c` | `device-packs/ca1/` | 修了兩次：拒絕路徑的 SIGPIPE、溢位 |
| `dp-ca1b-run.sh` v3 | `device-packs/ca1/` | FREEZE 設 `V2_DAEMON=f8d7`，v2 臂就改用預先建好的 `ca1/v2/f8d7`。雲端完整乾跑見下面第 5 節 |
| DP-FCNG 任務包 | `device-packs/dp-fcng-*`（說明見 `device-packs/README.md` 的 DP-FCNG 節） | 判讀用替身乾跑與離線自測驗證（第 5 節）。chroot-ng 本身已用 ARM64 交叉編譯加 qemu 做部分驗證：App Installer 的固定版 `a41aa92` 與上游 v1.6.0 都能建置；本包 guest 腳本的 W3、W4 內容正確；上游測試套件在 qemu 上的失敗項目見 `evidence/session/f8-x/cloud-lab-20261202e-chroot-ng-qemu/` |

## 3. 手機要做的事（依序；每一步開跑前先問使用者）

### 步驟 1：B2 在手機上建置與檢查（只建置，不啟動 daemon）
對應 Fable 閘門 G0、G2、G6（手機部分）。
1. **G0 工具鏈**：記錄 `rustc -vV`、`cargo -V`。
   - 在 `docs/f8-x-runtime-research-20261201/device-packs/ca1/f8d7/` 執行一次 `cargo fetch --locked`（需要網路）。
   - 之後的建置都加 `--locked`。
   - 若工具鏈版本低於 1.77（`Cargo.toml` 的 `rust-version`），先停下來回報。
2. **允許清單的值**：
   - 從 Bash 工具讀出：`readlink /proc/$(sed -n 's/^TracerPid:\s*//p' /proc/self/status)/exe`。
   - **讀 `/proc/self/status` 一律用 `sed`，不要用 `grep`**（`grep` 會被改寫成 `rtk grep`，見第 4 節）。
   - DP-CA1B 用的是**job 內**的 `out8/bin/proot-fast8`（`readlink -f`），不是現役那支。
3. **G6 建置**：`bash build-f8d7.sh <out> <allowlist>`，必須 7／7 PASS；保留 `<out>.hardening.txt`。
4. **單元測試與 G2 佈局**：
   - `F8D_TRACER_EXE=<allowlist> cargo test --release --locked` 要全部通過。
   - 比對 `cargo test --release --locked layout -- --nocapture` 中 `LAYOUT-BEGIN`～`LAYOUT-END` 的輸出，和 `clang -O0 -o layout layout.c && ./layout` 的輸出，必須逐行相同。
   - 應紅對照：`clang -O0 -DLAYOUT_RED -o layout-red layout.c` 的輸出必須不同。
   - 若佈局不同，**停下來回報**，不要改 `sys.rs` 去湊。
5. 證據放到新的 `evidence/session/f8-x/f8d7-device-build-YYYYMMDD/`，只新增檔案。

### 步驟 2：G7，DP-CA1B 新 attempt（v2 臂改用 `f8d7`＋`f8c4`）
1. job 準備方式同第二輪 A4（`13-DEVICE-RUNBOOK.md` §5），另外：
   - 把步驟 1 建好的 `f8d7` 放到 `<J>/ca1/v2/f8d7`，`hardening.txt` 放到 `<J>/ca1/v2/f8d7.hardening.txt`。允許清單必須是 `readlink -f <J>/out8/bin/proot-fast8`，runner 會核對。
   - 把 `f8c4.c` 放進 job。
   - FREEZE 用 `dp-ca1b-FREEZE.template.md`，設 `V2_DAEMON=f8d7`，釘 `ca1/v2/f8d7`、`ca1/v2/f8d7.hardening.txt`、`f8c4.c`，拿掉 `f8d4.c`、`f8c3.c` 兩行。
2. **門檻不變**：p50 比 ≤ 0.40、stop 比 ≤ 0.10、G 類語意全部 PASS、daemon 每 100 次請求死亡 ≤ 1。
3. `f8d4` 的 A4 `GO` **不轉移**給 `f8d7`。
4. 開跑前請使用者關閉效能模式，並用 `burst-probe.py preflight 2` 預檢（`13-DEVICE-RUNBOOK.md` §1 第 3 項）。
5. 一律經 `launch.template.sh` v3 啟動（`termux-bg-run <J>/launch.sh`）。

### 步驟 3：DP-FCNG（另外徵得使用者同意；需要網路）
步驟寫在 `device-packs/README.md` 的 DP-FCNG 節。要點：
1. **取得與建置 chroot-ng**：照 App Installer 的做法，以固定 commit 取得原始碼（預設 `a41aa92e183adbb7806f269369393f229ccdba52`），核對 `rev-parse HEAD`，再 `make CC=clang`。
   - 另外在 Termux 原生跑一次上游的 `make test`，保存摘要與失敗項目，對照雲端 qemu 的結果。
   - **安裝前驗收**：`--probe` 要同時有 `LIKELY VIABLE` 與 `filter RET_ERRNO WORKS`，而且能在 job rootfs 跑 `/bin/true`。任一不過就判 NO-GO-COMPAT，不開跑計時。
2. **rootfs 必須是 job 內的新副本**，不能用日常 proot-distro 的 rootfs。建議先用 Alpine aarch64 minirootfs（上游實機驗證的就是 Alpine），也可以用 proot-distro 下載快取裡的 ubuntu tarball。`PROOT_L2S_DIR` 放在 `<job>/rootfs/.l2s`。要不要在 job rootfs 裡裝 git、gcc，由使用者決定。
3. **兩個包裝腳本必須等價**：`run-A.sh`（proot-fast8 複本）與 `run-B.sh`（fake-chroot-ng）的 rootfs、bind、cwd、環境、假 root 選項都要相同；不同處要在 FREEZE §0 寫出原因。
4. **遇到環境限制要誠實記錄**：若 fake-chroot-ng 因 SELinux 不允許 `execmem` 或其他原因起不來，判 `NO-GO-COMPAT` 並如實記錄。**不得繞過**：不改 SELinux，不用 root。
5. **判決只是研究結果**：PROMISING 不授權取代 PRoot。

### 步驟 4（還沒授權，等使用者決定）
- **D1 部署設計**：
  - `f8-offload` 怎麼改走 `f8c4`；
  - daemon 由誰啟動、怎麼重啟；
  - 怎麼以**乾淨的訊號狀態**啟動 daemon（見第 4 節最後一點）；
  - 允許清單填現役 tracer 路徑；
  - 怎麼回退。
  寫完設計，請使用者對原生 daemon 的殘餘風險表態，再另外授權部署。
- **補丁 15（部署提案 A）**：先授權 dry-run，再授權換版。
- **`core.createObject=rename`（部署提案 B）**：要授權。

## 4. 這兩天踩過的坑（照做可以少犯錯）

| 坑 | 怎麼避免 |
|---|---|
| `termux-bg-run` 會**阻擋** SIGPIPE，並一路繼承給 guest，首輪的語意 FAIL 就是這樣來的 | 一律用 `launch.template.sh` v3；它會清空遮罩，仍被阻擋或忽略就拒絕開跑 |
| Bash 工具裡的 `grep` 會被改寫成 `rtk grep`；Rust 程式（rtk 也是）啟動時會忽略 SIGPIPE | 讀 `SigIgn`／`SigBlk` 一律用 `sed` |
| `patch --batch` 遇到已經套用的補丁，會**自動反向套用** | 一律加 `--forward` |
| 效能模式開著時，突發負載會讓溫度瞬間衝到 86–93 °C，guard 判 INVALID | 計時包開跑前關效能模式，並用 burst-probe 預檢 |
| 身分閘曾可被 comm 偽造（`strstr` 沒錨定行首） | `f8d7` 改成只比對行首。新寫的測試一律要包含對抗性的身分輸入 |
| `f8d7` 和 `f8d6` 一樣，只在 exec 前重設 SIGPIPE；daemon 自己被忽略的其他訊號（例如在背景啟動時的 SIGINT、SIGQUIT）會傳給 guest | 部署時讓 daemon 以乾淨的訊號狀態啟動，例如沿用啟動器 v3 的做法 |
| `f8d7` 只實作 relay 模式 | 用法和 `f8d6` 相同：`f8d7 <sock> relay [max_active] [ttl_s] [root_override]` |
| 測試工具本身也會出錯（雲端 Opus 這兩天就有多次，見 `12-REJECTED-AND-FAILURES.md` 第 3 節最後幾列） | 每個量測都配一個應紅的對照組；應紅的沒有紅，量測就判 INVALID |

## 5. 雲端乾跑結果（供手機對照）
- **DP-CA1B v3**（`V2_DAEMON=f8d7`）：見 `evidence/session/f8-x/cloud-lab-20261202d-packs-dryrun/`。
- **DP-FCNG**：用替身與合成資料驗證判讀程式（同一目錄）：
  - 替身：A 對 A 判 NOT-PROMISING；B 看到的 `/usr` 不同判 INVALID；B 的寫檔被 `ulimit -f 0` 擋住判 NO-GO-COMPAT。
  - 巢狀 PRoot 這個正向對照，在 A 跑相容性檢查時卡在 `seq | head -1`，600 秒逾時，判讀程式依規則判 INVALID。這是替身的問題，判讀行為正確。
  - PROMISING 等其餘方向改用 `dp-fcng-judge-selftest.py` 以合成資料驗證，6／6 正確。

## 6. 回報方式
- 每個步驟一個證據 PR。證據放在 `evidence/session/f8-x/<pack>-YYYYMMDD/`：只新增檔案、附 `PUBLISHED-SUBSET.md`，不放 raw logcat。
- 在 ADR §7 之下用新的小節追加結果。
- 每包前後都核對 Stable `:1` 與現役雜湊。
- kill 一律是 construction：記錄 pid 與指令列，不用 broad `pkill`。
