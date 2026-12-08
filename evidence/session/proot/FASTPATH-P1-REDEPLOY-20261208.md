# 快速通道 P1 修復部署（2026-12-08 12:43–12:56）— 完成

> 使用者 2026-12-08 授權「部署 P1 修復」（P2 的 S1–S3，Bash 預載不開）。P2 本身 NO-GO，見 [`FASTPATH-P2-20261208.md`](FASTPATH-P2-20261208.md)。順序依設計 §5，熱更：Claude Desktop／會話不重啟，只重啟 `f8d7` 一次。

## 換了什麼

| 檔案 | 舊 sha256 | 新 sha256 | 備份 |
|---|---|---|---|
| `~/build/proot-fast/outfp-p2-20261208-7c16b025/`（新） | — | `proot-fp` 7c16b025…、`libf8fp.so` 9e8e24e3…（同 P1）、loader 4de42dbd… | — |
| `/root/.local/bin/f8c6`（新；`f8c5` 保留） | — | 19966f9b… | — |
| `/root/.local/bin/f8-offload` | 037b9e5e… | 83c0404a… | `f8-offload.pre-p2-20261208` |
| `/root/.local/bin/git`（`f8-git`） | 10628139… | 92707ec6… | `git.pre-p2-20261208` |
| `~/build/f8d7/bin/f8d7` | acd21d1e… | ac6e307c… | `f8d7.pre-p2-20261208` |
| `/root/.config/f8fp/enabled` | → `outfp-20261201-9e8e24e3` | → `outfp-p2-20261208-7c16b025` | `enabled.pre-p2-20261208` |
| `/root/.config/f8fp/disabled` | 存在（12-02 18:50 起） | 刪除 | — |

`bash-enabled` **未建立**（Bash 預載關閉）。新 `f8d7` 與現役版的內嵌設定只差 fp 相關項與建置路徑（`strings` 比對）；允許清單含 `out8/bin/proot-fast8` 與新 `proot-fp`。所有檔案以「寫暫存檔再 `mv`」替換。

## 步驟與佐證

1. 先換 `f8c6`、`f8-offload`、`f8-git`（舊 daemon 仍在）：下一條指令的 tracer 父程序是 `f8d7` handler，`fallback.log` 無新增。
2. 換 `f8d7` binary，construction：TERM 主程序 pid 11947（pidfile 的 starttime 7254087 與 `/proc` 相符；cmdline `…/f8d7/bin/f8d7 …/f8d7.sock relay 32`）。在途指令的 handler 是獨立程序，未受影響。下一條指令觸發 `f8d7-start.sh`：12:44:17 起 pid 26570，`SigBlk=0000000080000000`，`/proc/26570/exe` sha256 = ac6e307c…；無 `unhealthy`；指令經 handler → 26570。
3. `enabled` 指向新目錄、刪 `disabled`。
4. 驗證：
   - Bash 工具內的 `git` 不走 P1（`f8-git` 只在父程序是 `/usr/lib/claude-desktop/*` 或 `/root/.config/Claude/claude-code/*` 時啟用，設計如此）。
   - 監看 `/proc` 10 分鐘（12:46–12:56）未見 app 發出的 `proot-fp`（這段期間 app 未跑或未被 0.2 s 掃描抓到；未判定）。
   - 以父程序 argv0 `/root/.config/Claude/claude-code/p1check` 模擬 app 呼叫：外部 diff 顯示 git 的 tracer 為新 `proot-fp`，git 程序 maps 有 `libf8fp.so`（4 筆），rc 0，未寫 `disabled`。
   - `F8FP_SAMPLE=1` 強制抽樣：`2026-12-08 12:56:19 status sample ok`。

## 回退

- 全關：`touch /root/.config/f8fp/disabled`（Termux 端：`…/proot-distro/containers/ubuntu/rootfs/root/.config/f8fp/disabled`）。
- 完全還原：把上表各檔的 `.pre-p2-20261208` `mv` 回原名，`enabled` 同；`f8d7` 換回後依 pidfile TERM 主程序，由下一條指令或 supervisor 重起。`f8c6` 可留（舊 `f8-offload` 不會呼叫它）。

## 待觀察

- 自動保護：`f8-git` 抽樣不一致或不在 `proot-fp` 下會自己寫 `disabled`；`/root/.config/f8fp/log` 記錄。下次接手先看這個檔與 `disabled` 是否出現。
