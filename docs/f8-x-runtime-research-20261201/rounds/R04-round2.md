# R04｜第二輪：交叉研究與技術辯論（2026-12-01）

標記：【原始碼】讀公開／本地 source；【雲端實測】`CLOUD-x86_64-VM`、持 `flock`；【推導】；【假說】。`null ≠ 0`。判定：成立／部分成立／推翻／無法判定（需手機）。

---

## 0. 先修正自己：第一輪 H1（SysV shm 缺席）被大幅削弱

第一輪我寫「PRoot glibc client 可能無法用 SysV shm，所以走 PutImage」。本輪讀 PRoot 與 lorie 原始碼後，**這個前提很可能是錯的**（細節見 §3）。雲端的 2.25×（SHM 開 vs 關）仍是真的，但「裝置上 client 沒有 SHM」從「合理猜測」降為「**無法判定（需手機）**，且設計上傾向有」。

---

## 1. 交叉攻擊

### 1.1 R06 H3（AVF／pKVM VM 作為 Tier-V）——顯示／GPU／輸入後果　結論：**部分成立（可行性與記憶體是致命點；顯示不是）**

**R06 問我：VM 內 GPU 只有 virtio-gpu，GPU 路徑還有價值嗎？「VM＋軟光柵」是否不吃虧？**

我的回答分三層：

1. **GPU 價值**：不吃虧。第一輪【推導】已示顯示路徑（X3＋Activity）占 Cursor session 僅 5.3–7.6%，GPU 合成實測只省 3.5%（0.963），`XFCE-NOTEL-01` 為 `NO_SEPARATION`。VM 失去 KGSL/Turnip（Chromium 本來就因 `/dev/dri` EACCES 退 SwiftShader／`--disable-gpu`）不損失日常收益。**損失的只是**：Zink/Turnip 的 GL/VK 應用（遊戲、WebGL、vkcube）與未來 llama.cpp Vulkan/OpenCL 推理（那條屬 R05，不是顯示）。
2. **顯示傳輸會退化，這是 R06 沒算到的真成本**。Termux:X11（lorie）是 Android app 內的 X server。VM guest 的 client 無法與它共享：
   - MIT-SHM（SysV 或 fd 傳遞）要求同一 kernel；VM 之間無法傳 fd／共享頁 → **強制核心 PutImage（經 vsock／TCP）**。
   - DRI3／dma-buf／AHardwareBuffer 不能跨 VM（lorie 的 `AHardwareBuffer_sendHandleToUnixSocket`，`buffer.c:365`【原始碼】）→ Mesa WSI 的 DRI3 路徑消失。
   - 我的雲端單位成本【雲端實測，Xeon VM，相對值】：同負載 PutImage vs SHM = 2.25×（0.677 vs 0.301 核）、約 1.3 ns/B（≈5.2 ns/px）。VM 的 vsock/TCP 還要加一次虛擬化邊界複製與 vCPU 喚醒，我預期更貴（`null`，未量）。
   - 對 Cursor 類文字編輯負載，我估 PutImage 流量約數十 MB/s【推導，未驗】→ 額外 ≲0.04–0.1 核，**可接受**；對 60 fps 全窗影片／動畫（約 288 MB/s）額外 ≥0.38 核，**不可接受**。
3. **輸入**：touch→lorie→X event 多一個 vsock 往返（微秒到百微秒級，遠小於 vsync 8.3 ms），本身不是問題。**真問題**是 AVF guest 的 vCPU 調度與 Android 的 EAS/WALT 互動：guest vCPU 是 host 上的執行緒，被當一般背景執行緒調度；互動延遲抖動（p99）會變差——【假說，無數據】，需用 T3（input-to-photon 分解）對 VM 與 PRoot 各量一次才能判。

**其餘攻擊（非我領域但直接影響顯示決策）**：R06 自己列的「VM 預留記憶體與 Android 搶，閒置 MemAvailable 僅 2.7–3.2 GiB」是致命傷，我同意；再加上上面的 PutImage 稅與 lorie 無法與 guest 共享 buffer，**若 P1（可行性查詢）通過，仍應把 H3 限定為「無 GUI 的 headless Tier-V」**（Docker／namespace 類需求），不要承諾桌面 GUI 在 VM 內。判定：H3 作為 headless 選項**成立（待 P1）**；作為桌面 GUI 載體**推翻**（除非 VM 內另有 virtio-gpu＋Wayland 直出到 Android surface，而 lorie 不支援這條）。

### 1.2 Opus O1／R03 H1（同核配置）對 X server、Electron、合成器的影響　結論：**部分成立：只適用 CLI shard；對 GUI shard 有害或無用**

**(a) X server／合成器**：Termux:X11 的 X server 與 renderer 在 **Android app 程序內**，在 PRoot 之外，沒有 ptrace stop，所以同核策略對它**零作用**。Present／vblank 是 lorie 的 Choreographer callback 驅動（`InitOutput.c:789-796,568-600`【原始碼】）。因此「綁核傷互動延遲」只可能發生在 **client（Electron）端**，或者因為被綁的核恰好是 lorie Activity／Choreographer／SurfaceFlinger 工作的核（搶核）。

**(b) 回答 R03：GPU 路徑有沒有依賴 ptrace stop？** Turnip 的 KGSL ioctl 屬 fast9 的 AArch64 ioctl BPF 白名單（事實表 B 節）→ 不陷入；fence 等待走 futex／poll／epoll，kompat-lean 後 0.2 µs；`/dev/kgsl-3d0` 開啟是一次性。以雲端 strace（第一輪實驗 D）看，Chromium 穩態每幀 syscall 為 futex／epoll／recvmsg／poll／write，路徑類幾乎為零 → **顯示管線的 CPU 側成本不依賴 ptrace stop**（單位成本；裝置 `ioctl` 白名單的完整性仍需 T 任務確認）。「timer slack」：X server 幀節拍由 Choreographer（vsync）而不是 timer，所以 slack 不影響 X 端；Chromium 自己的 compositor timer 是 ms 級，slack 50 µs 無感。

**(c) 雲端實驗：把 Chromium＋Xvfb 全部綁核，量幀時間（自旋矛盾以外的獨立問題：GUI shard 能不能被綁成 1 核）**——見 §5 實驗 F。負載＝每幀固定 busy-loop＋整窗滾動（Chromium 軟體合成＋PutImage/SHM）。

| 臂（n=2，持鎖，交錯） | 負載(總核) | fps | p95 | p99 |
|---|---|---|---|---|
| 輕載 busy=8 ms：free／pin 1 核／pin 2 核 | 0.75–0.78／0.60–0.64／0.72–0.74 | 60.0／59.9／59.7–59.8 | 16.7–16.8 | 16.8 |
| 重載 busy=13 ms：free | 1.03–1.06 | 59.8–59.9 | 16.7 | 16.8 |
| 重載：pin 1 核（taskset 2） | 0.94（飽和） | **59.1**／59.4 | 16.7／16.8 | **33.3**／16.8 |
| 重載：pin 2 核（taskset 2,3） | 0.95–0.98 | 59.4／59.9 | 16.8 | 16.8 |

解讀：
- 載荷 <0.8 核時，綁 1 核**沒有可見影響**（幀時間完全相同）——所以同核策略不會傷輕載 GUI。
- 載荷接近 1 核時，綁 1 核開始掉幀（fps −0.5～−1.3%、其中一次 p99 變成 2 倍 33.3 ms）；綁 2 核等同未綁。
- **Cursor 實測 scroll 0.96、type 1.33 核（第一輪 §1.1【推導】）超過 1 核**，單核綁定必然飽和，p99 惡化可預期；我的雲端只到「開始飽和」的邊緣（0.94），**更重載未測**（外推為推論，標「未驗證」）。
- 雲端沒有 PRoot 與 Android WALT，所以只回答「單核容量」問題，不回答「同核省 stop」問題。
- **結論**：O1／H1 應定義為「CLI shard（單執行緒為主、載荷 <0.7 核）」專用；任何 autoshard 出來的 Electron／終端機 shard 必須**排除**，或用 R03 H2 的動態解除（utilization >70% 就解綁）。我同意 R03 H2 的方向，反對「全面綁核」。

**搶核風險（【假說】，需手機）**：被綁的 M 核若同時承載 Activity／lorie renderer／SurfaceFlinger 的互動執行緒，會增加互動延遲尾端。對策＝固定把 tracer＋tracee 放在 cpu2–5 中**不是 lorie Activity 當前所在核**的核，並用 T3 的 p95/p99 作回歸判準（建議門檻：input-to-photon p95 退化 ≤5%）。

### 1.3 Opus O1 的「`wait_task_inactive` 假說」對顯示的啟示　結論：**無法判定（需手機）**
與顯示無直接關係；唯一影響是「若 stop 成本有 jiffy 峰」，Electron 這種多執行緒 shard 的 p99 會出現 4 ms 級尖峰，**這可能就是 TRACER-SHARD 記錄的 fstatat p99 71–80 ms（單 tracer）**之外的殘餘卡頓來源之一（事實表 D 的「1.1–1.5 s 卡頓」不是這個量級，不能解釋）。我不押注。

---

## 2. 點名問題的回答

- **R01 問**：「Chromium／Electron 在 PRoot 下的 brk、mremap 與 GPU 緩衝區 mmap 有多少？H-R01-1 對 GUI 程式是否真的 0 影響？」
  【雲端實測，x86】第一輪實驗 D（`strace -c -f -p` 附掛 browser／renderer／gpu 8 s）穩態：brk、mremap 在 scroll 窗**未出現在前 20 名**，idle 窗 `mremap` 1 次／8 s。Chromium 用 mmap 配置（PartitionAlloc／mmap），brk 幾乎不用 → **「移除 PRoot heap 模擬」對 Chromium 穩態沒有收益，也沒有風險**；但啟動期（載入 .so、V8 heap 增長）的數字沒量（`null`）。GPU 緩衝區 mmap 在 Electron 軟光柵下沒有（`--disable-gpu`）。結論：對 GUI **約 0 影響**，**成立**（僅限穩態，啟動期未測）。局限：strace 附掛可能漏部分執行緒、x86。
- **R03 問**：GPU 路徑是否依賴 ptrace stop／timer slack → 見 §1.2(b)：**不依賴**；slack 不影響幀節拍。
- **R05 問**：「日常 GPU 無淨收益，是否意味 X07 異質運算的主要目標應是 CPU 排程而非 GPU？」**成立（對顯示而言）**：顯示占應用 CPU 5–8%（第一輪【推導】）；GPU 的實際額外價值只在 (i) 非顯示的 GPGPU（llama.cpp Vulkan/OpenCL，R05 的 H3/H4 範圍）與 (ii) 大面積 60 fps 以上的動畫／影片。CPU 排程（尤其 idle 0.33 核的應用層成本、同核／分層綁定）才是主戰場。限制：我沒有 GPGPU 推理數據。
- **R02 問**：「若你主張任何『每幀重算』可快取，請給失效條件。」我**沒有**主張可快取的每幀重算；我的 H1 是傳輸格式，不涉及快取。
- **R06 問（AVF）**：見 §1.1。

---

## 3. 自身假說 v2（MIT-SHM 深化：三個子問題）

### (a) PRoot `sysvipc` 擴充是在 PRoot 內模擬——Termux:X11 看不到這些區段嗎？　【原始碼，`$F8X/lab/termux-proot/src/extension/sysvipc/`，唯讀】　結論：**部分成立：有兩種模式，現役很可能是「能看到」的那一種，但未驗證**

事實：
1. 擴充只在帶 `--sysvipc` 時啟用（`cli/proot.c:310`）；現役 tracer 的旗標包含它（`f8-git:66` 註明「flags this box's tracers use」；`test_f8_git_fp.sh:10`）。**無旗標時 PRoot 不處理 shmget，會落到 kernel → 被 Android 擋**（事實表：app seccomp）。
2. **模式一（預設，非 libandroid）**：`shmget` 在 PRoot 內自配 id（`IPC_OBJECT_ID(index,shm)`）、由 helper 行程以 ashmem 建區（`sysvipc_shm.c:195-260`）。此時 id 是 **PRoot 私有**，X server 呼叫 `shmat(shmid)` 會失敗 → 區段對 Termux:X11 **看不到**。
3. **模式二（`WITH_LIBANDROID_SHMEM` 編入且未設 `PROOT_DONT_SHARE_LIBANDROID_SHMEM`）**：`shm_use_libandroid=true`（`sysvipc.c:164-169`），`shmget` 轉由 helper 呼叫 Termux 的 libandroid-shmem（`SHMHELPER_LIBANDROID_SHMGET`，`sysvipc_shm.c:204-216`），回傳的是 **libandroid-shmem 的真 shmid**，其 id 內含 abstract-socket 位址（`shm/shmem.c:37,235`：`/dev/shm/%08x` abstract socket + 傳 ashmem fd）。Termux:X11 的 server 預設用同一個 libandroid-shmem 模擬（`-force-sysvshm` 是「**強制改用真 SysV syscall**」的選項，`InitOutput.c:293,335`）→ **兩邊使用同一套 id 空間，X3 可以 attach**。
4. 現役建置：`build8.sh:11`、`deploy-proot-candidate.sh:142`、`build-fp.sh:18` 都帶 `PROOT_WITH_LIBANDROID_SHMEM=true` → 現役 `proot-fast8` 屬模式二，**設計上 PRoot client ↔ X3 的 SysV MIT-SHM 是通的**。
5. Chromium 的呼叫序列（`ui/base/x/x11_shm_image_pool.cc`【原始碼，chromium main】）：`shmget(IPC_PRIVATE)`→`shmat`→**先 `shmctl(IPC_RMID)`（Linux 特有技巧）**→`shm().Attach(shmid, read_only=true)`→`Sync()`；任何一步失敗就 `return false`（退回非 SHM PutImage）。在模式二，PRoot 對 `IPC_RMID` 的處理：區段仍被本行程 attach 時只設 `rmid_pending`，直到 `shmdt`（`sysvipc_shm.c:612-626`），因此 server attach 仍應成功；**但**若 libandroid 模式「未被 PRoot 內任何行程映射」就直接轉送 RMID（`:608-615`），Chromium 先 shmat 再 RMID，所以走 pending 分支，OK。
6. 殘留疑點（**不能排除 SHM 在現役其實失敗**）：`GL-PRESENT-01-RESULT.md`「`x11_xcb_display_supports_xshm` 沒有成立（原因還沒查）」——Mesa 檢查序列是 `shmget`→`shmat`→`xcb_shm_attach`（`x11_display.c:59-128`）。在模式二上述每步理論上都該成立，**所以失敗代表要麼現役 tracer 沒帶 `--sysvipc`／被 `PROOT_DONT_SHARE_LIBANDROID_SHMEM` 關掉、要麼 X3 attach 失敗（fork 與上游 HEAD 的差異）、要麼 libandroid-shmem 在 Android 16 上 `/dev/ashmem` 不可用**。我無法從倉庫判定。另外 `shm_use_libandroid` 模式下 `IPC_STAT` 對「未被 PRoot 映射的區段」只回 `shm_segsz`（`:713-725`），Mesa 沒用到。

**v2 對 H1 的修正**：撤回「PRoot client 無 SHM」。新命題：**「PRoot client↔X3 的 MIT-SHM 設計上通，但至少在 Mesa WSI 上實測失敗且未查原因；Chromium／Electron 的實際傳輸（ShmPutImage 或 PutImage）從未被量過」。** 這使 T1 變得更便宜也更重要（見 §3 末任務包）。

### (b) MIT-SHM 1.2 的 fd 傳遞（ShmAttachFd／ShmCreateSegment）能繞過 SysV 嗎？　結論：**伺服器端成立（原始碼＋雲端功能驗證）；用戶端沒有現成路徑**

- **伺服器端（lorie）**：`dix-config.h.in:101` 定義 `XTRANS_SEND_FDS`，xserver `Xext/shmint.h` 以 `#if XTRANS_SEND_FDS` 定義 `SHM_FD_PASSING`；`dix-config.h.in:69` 有 `HAVE_MEMFD_CREATE`（`shm_tmpfile()` 先用 memfd）。→ 上游 HEAD 的 lorie **編入 `ProcShmAttachFd`／`ProcShmCreateSegment`**（`Xext/shm.c:1147,1262`）【原始碼】。實驗 fork（`f592241`）未對照 → `null`。
- **雲端功能驗證**【雲端實測，不計時】：`exp/shmfd.c` 對 Xvfb：`MIT-SHM 1.2 shared_pixmaps=1`；`xcb_shm_create_segment` 成功、可 `mmap` server 給的 fd；`xcb_shm_attach_fd`（自己的 memfd）成功。證明協定本身可行；紅色對照＝對沒有該擴充的 server（`-extension MIT-SHM`）應失敗（本輪未再跑，標未做）。
- **用戶端**：Chromium 只有 SysV（`x11_shm_image_pool.cc:185-202` 為證；任何一步失敗就退回，**沒有 fd 路徑**）；Mesa WSI `x11_xcb_display_supports_xshm` 亦只用 `shmget`/`shmat`/`xcb_shm_attach(shmid)`【原始碼，Mesa main】。Xlib/XShm 的 `XShmAttach` 同為 SysV。**沒有任何一個我查到的 client 使用 `xcb_shm_attach_fd`**（Chromium 以外的 client 未全面查，標「未查證」）。
- **意義**：fd 路徑是**繞過 libandroid-shmem 與 Android seccomp 的乾淨路徑**，但需要 client 側 shim（攔截 `shmget/shmat/shmctl` 改 memfd，並把 xcb 的 `ShmAttach` 請求改寫成 `ShmAttachFd`＋`SCM_RIGHTS`）。**只有當 (a) 驗證失敗（SysV 路不通）才值得做**；若 (a) 通，fd 路徑不需要。分類：原創組合／未驗證假說；先前技術查證：**未查證**（未搜網；不宣稱首創）。

### (c) 修好 MIT-SHM 後，Electron 類 client 的 CPU 上限收益　【推導＋雲端單位成本】

模型：節省 ≈ B（PutImage 位元組/s）×(客戶端 1.1 ns/B＋server 0.17 ns/B)，單位成本來自第一輪實驗 A（ΔGPU 執行緒 0.33 核＋ΔXvfb 0.05 核 / 288 MB/s）。裝置絕對值 `null`；用「相對 x86」只作量級。

| 情境 | B（MB/s） | 上限節省（核） | 占 session 比 | 判讀 |
|---|---|---|---|---|
| 所有 PutImage（最壞：SHM 現在全失敗）上界，由 X3 scroll 0.028 核反推：若 X3 全部成本都是 PutImage 的 server 側，B ≤ 0.028/0.17ns ≈ 165 MB/s | ≤165 | ≤0.21 | ≤22%（scroll 0.96 核） | **僅為上界；實際一定遠小**，因為 X3 的 0.028 核還含 GL 上傳／cursor／事件 |
| Cursor type（20 字/s，damage 小） | <5（推導） | <0.007 | <0.5% | 無意義 |
| Cursor scroll（約 10 次整頁刷新/s、每頁 ~3 MB） | ~30（推導，未驗） | ~0.04 | ~4% | **接近 A/A 雜訊（5.1%），不可分辨** |
| 1080p30 視訊在 1000×560 視窗 | ~67 | ~0.09 | 相對視訊解碼成本 ≲10% | 小 |
| 全窗 60 fps（WebGL／動畫） | 288 | ~0.38 | 大 | 唯一大項，但屬少見負載 |

**結論**：(c) 對 Electron 文字類日常負載，**CPU 上限收益 ≲4%（≈0.04 核）、不可與 A/A 雜訊分辨**；只有全窗高幀率動畫才 ≥0.3 核。因此 **MIT-SHM 本身不是架構級提升**，除非 T2 量到日常 PutImage 流量 >100 MB/s。優先序：T1（SHM 是否真在用）→ T2（流量）→ 才談 shim。

### 其他 v2 變更
- **H2（儀器）**：升級為更緊的主張——在 `ELECTRON-BENCH-01` 數據中，type 階段 V2 幀率 57 vs V0 96 fps 而 CPU 持平，顯示「每幀成本不主導」；任何 CPU 差異判準（≤0.80）對這種負載本來就沒有靈敏度。建議把顯示 GPU 判準的**適用範圍**寫明：只適用「CPU 可被 GPU 取代的占比 ≥ X%」的負載。不重開閘門。
- **H4（frame clock 與面板對齊）**：維持【假說】，雲端兩次嘗試（fakescreenfps）無法重現，裝置只讀探針 T4 不變。
- **H5（EGL kopper）／H6（Choreographer 空轉）**：不變；H6 另補：每個 vsync 都 `QueueWorkProc`＋`eventfd` 喚醒 X server 屬上游行為，同核策略不涉及（X3 在 PRoot 外）。

---

## 4. 跨領域組合提案

### C-R04-1｜「分層 shard 綁核策略」＝ R03 H1/H2（同核）× R04 重載實驗 × 事實表 autoshard
- 做法：f8-offload／f8-git 這類 **CLI shard 預設綁單一 M 核（避開 lorie Activity 所在核）**；autoshard 的 **GUI shard（Electron、終端機）不綁**或只限制到 2 核集合；shard 以 `/proc/<pid>/stat` processor 欄＋utilization >70% 動態解綁（R03 H2）。
- 成本模型：CLI 側收益取 R03 的同核單價（3.7–5.1 µs vs 27–31 µs，雲端）；GUI 側以我雲端結果：載荷 <0.8 核綁 1 核無影響，載荷≈1 核 p99 可倍增。損益：`收益 = Σ(CLI stop 數 × Δ單價) − P(GUI 飽和) × 掉幀成本`。因為 GUI 不綁，第二項為 0。
- 可反駁：手機上 stop 單價差 <15%，或 CLI shard 綁核造成 `git grep` 等多執行緒退步（R03 已列）。
- 未驗：WALT 是否會把被綁核上的 tracee 與 tracer 反向拉走（pin 後無效化）；需手機 T 任務。

### C-R04-2｜「顯示傳輸 A/B 偵測器」＝ R01 的 PRoot 觀測 × R04 的 SHM 模型
- 做法：不改任何元件，一個唯讀探針同時記 (i) PRoot 是否帶 `--sysvipc`／`PROOT_DONT_SHARE_LIBANDROID_SHMEM`（讀 `/proc/<tracer>/cmdline`、environ），(ii) X3 request 直方圖中 PutImage vs ShmPutImage 位元組，(iii) Chromium 程序是否持有 SysV segment（`/proc/<pid>/maps` 的 `SYSV` 或 libandroid-shmem 的 ashmem 映射）。三者交叉可一次判定 (a)。
- 成本：零（唯讀）。這是 T1 的擴充。

### C-R04-3｜「VM 不載 GUI」規則＝ R06 H3 × R04 顯示稅
- 若 P1 通過，Tier-V 僅限 headless；GUI client 必須留在 PRoot／原生。成本模型：VM GUI 的 PutImage 稅 ≥0.38 核/60 fps 整窗（雲端相對值）＋ vsock 複製；Cursor 類 ≲0.04–0.1 核（推導）。

---

## 5. 本輪雲端實驗紀錄（`CLOUD-x86_64-VM`，原始檔 `exp/out/`）

- **實驗 F：綁核對 Chromium＋Xvfb 幀時間**。工具：`exp/run2.sh`（`PAGE=page3.html BUSY=<ms>`，頁面每個 rAF 先 busy-wait 再 `scrollBy`）。臂：`free`（不綁）、`pin1`（`taskset -c 2`）、`pin2`（`taskset -c 2,3`）。輕載 BUSY=8（`pin_*.json`，ex5.sh），重載 BUSY=13（`pinB_*.json`，ex6.sh）。每種 n=2（free 2、pin1 2、pin2 2；順序交錯 free,pin1,pin2,pin1,free,pin2），**皆持 `flock $F8X/lab/.bench.lock`**，每次 15 s 量測窗。結果見 §1.2 表。紅色對照：BUSY=13 的 pin1 即「應變差的案例」，確實出現 p99 33.3 與 fps 下降（但僅 1/2 次，**幅度小、樣本少，屬「趨勢」不是判決**）。限制：Xeon VM，沒有 PRoot、沒有 WALT；`taskset` 只回答容量；單頁負載 ≤1.06 核，未測 1.33 核。
- **實驗 G：MIT-SHM 1.2 fd 路徑功能驗證（不計時）**。`exp/shmfd.c`（xcb），Xvfb :98：`MIT-SHM 1.2`、`create_segment OK`、`mmap ok`、`attach_fd OK`。未持鎖（無計時）。
- **原始碼閱讀**：`$F8X/lab/termux-proot/src/extension/sysvipc/*`（唯讀）；termux-x11 上游 HEAD（`work/R04/tx11`）；xserver `Xext/shm.c`、`shmint.h`（`work/R04/xs/`）；Chromium `ui/base/x/x11_shm_image_pool.cc`（`work/R04/xs/pool.cc`）；Mesa `src/x11/x11_display.c`（`work/R04/mesa/`）。
- **錯誤留痕**：`ex5.sh` 的第一批（BUSY=8）載荷僅 0.6–0.78 核，未能飽和單核，因此另跑 BUSY=13（ex6）；兩批都保留。第一輪 `sed` 對 `/dev/null` 的無效編輯同前述（無影響）。

### 實機任務包（更新；本研究不執行）

**T1′（取代 T1，唯讀、最優先）：PRoot client 的 SysV shm 是否實際通往 X3**
- 目的：判定 §3(a)。
- 指令：(1) `cat /proc/<tracer pid>/cmdline | tr '\0' ' '` 與 `tr '\0' '\n' < /proc/<tracer>/environ | grep PROOT_`（是否 `--sysvipc`、是否 `PROOT_DONT_SHARE_LIBANDROID_SHMEM`）；(2) PRoot 內 C 小程式 `shmget/shmat/IPC_RMID`，用 fork 子程序隔離 SIGSYS，記 errno；(3) `:3` 上開 Chromium／Electron 空白頁＋整窗滾動 20 s，以 X3 request 直方圖記 MIT-SHM/3（ShmPutImage）、core 72（PutImage）次數與位元組；(4) 同步看 Mesa `vk-l-sw` 為何 `has_mit_shm=false`（`MESA_DEBUG`／`strace -f -e trace=shmget,shmat,shmctl` 在 PRoot 內被攔截的差異，記 errno）。
- 控制變因：同頁、同視窗、`libnopci.so`、`--disable-gpu`、固定面板模式。
- 預期：若通，MIT-SHM/3 多、PutImage 少；若不通，shmget errno 或 attach 錯誤。
- 失敗條件：兩者皆多／皆少且無法解釋（INVALID）。
- 回退：唯讀；殘留程序以確切 pid 結束；Stable `:1` 不碰。

**T2（不變）**：PutImage 流量；門檻預先凍結：預估節省 ≥0.1 核或 ≥15% 顯示路徑 CPU 才進原型。

**T3（擴充）**：input-to-photon 分解，對 PRoot 與（若 P1 過）VM 各量；並加「綁核前後 p95/p99 回歸」欄，回答 §1.2 搶核風險。

---

## 6. 保留的分歧

1. **與 Opus O1／R03 H1**：我同意同核對 CLI 有價值，**反對把它當全域配置**；GUI shard（Electron 1.0–1.33 核）不能單核。分歧點是「動態解綁的門檻（70%）是否足夠快」——我沒有數據，主張先只綁 CLI。
2. **與 R06 H3**：我認為 AVF 即使可行也不該承載桌面 GUI（PutImage 稅＋無共享 buffer）；R06 傾向相容性優先。我們對「GUI 在 VM」的看法不同。
3. **與我自己的第一輪**：我撤回「SysV 缺席」；但我**仍不接受**「SHM 在現役一定通」——Mesa 實測失敗未解，兩種可能都開著。
4. **與 ELECTRON-BENCH-01 的結論範圍**：我主張它只證明「對該負載、該儀器，GPU 合成無收益」，不證明「Electron GPU 無收益」。但我同意不重開閘門；沒有新使用情境不提案。
5. **顯示重開條件**：我第二輪仍沒有找到能達到「p95 frame time −10% 或顯示路徑 CPU −15%」的新證據；MIT-SHM（若有缺口）屬**傳輸修復**，不屬 Gate A／GL 閘門的重開，但若要動 X3 或 lorie 仍需另行授權。

## 7. 誠實界限
- 沒有任何手機數字；§3(a) 的「設計上通」來自原始碼，**不是**裝置觀察。
- lorie 是上游 HEAD，不是實驗 fork；`SHM_FD_PASSING` 與 libandroid-shmem 預設行為在 fork 上未對照。
- 綁核實驗只回答單核容量，不涉及 PRoot stop 成本；樣本 n=2，p99 差異只有一次出現。
- Chromium 在 PRoot 內的真實 SHM 行為（含 `IPC_RMID` 先於 attach 的互動）沒有任何直接證據。
- 先前技術查證：未搜網；所有「原創組合」皆標未查證。
