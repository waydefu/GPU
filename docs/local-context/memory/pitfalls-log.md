---
name: pitfalls-log
description: 踩坑總表在 /root/projects/GPU加速/docs/PITFALLS-LOG.md（12-01 起），新坑寫最上面、舊坑以 mem: 索引分類
metadata:
  type: reference
---

使用者 12-01 要求「整理踩坑日誌」：總表是 `/root/projects/GPU加速/docs/PITFALLS-LOG.md`。每條寫「症狀 → 真正原因 → 修法 → 下次怎麼避免」，新的寫最上面；舊坑只放一行和 `mem:<name>` 指標，不複製全文。

**How to apply:** 踩到新坑、修好之後，除了寫或更新對應的記憶檔，也在總表最上面補一段。相關 [[redline-hook]]。

12-01 起同步到 `waydefu/GPU` 的 `docs/PITFALLS-LOG.md`（正本仍在手機，PR #73）；機器本身的限制另有 `docs/F8-MACHINE-LIMITS.md`（每項附 repo 出處）。新增一筆坑後要同步 repo 那份；新的機器限制寫進總表，公開 repo 不放 IP／金鑰指紋。
