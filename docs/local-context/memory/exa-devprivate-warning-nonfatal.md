---
name: exa-devprivate-warning-nonfatal
description: "\"EXA bug: pPixmap->devPrivate.ptr ... should have been NULL\" is a non-fatal ErrorF in our xserver build; caused by lorie's own direct loriePrepareAccess/lorieFinishAccess calls."
metadata:
  node_type: memory
  type: project
  originSessionId: 4b83df4f-85b1-4fd2-9ba3-e54bb6f3bde2
  modified: 2026-09-24T06:19:29.527Z
---

`EXA_FatalErrorDebug` is `ErrorF` unless DEBUG is defined, and `patches/dix-config.h.in:151` has `#undef DEBUG` → the "EXA bug ... should have been NULL" line never kills X. It appears because lorie calls `loriePrepareAccess`/`lorieFinishAccess` directly (X-byte repair after a sync GPU solid into a depth-24 pixmap, CPU fallback helpers, async xfix) outside EXA's access slots, and `lorieFinishAccess` never resets `devPrivate.ptr` (EXA's own `exaFinishAccess` does). Self-heals on the next `exaPrepareAccess`. Found 2026-09-24; proposed fix (save/restore ptr) not implemented.

**Why:** The 2026-09-24 incident wrongly blamed this line for X3's death; it was written 106 s before the swipe (x3-launcher.log is copied with `cp -a`, so its mtime = last stderr write).

**How to apply:** Before tying a launcher-log line to a crash, compare the file's mtime with the logcat time of the death. Related: [[gatea-proto1-halts-on-any-renderer-hup]].

Follow-up RCA (same day, `evidence/session/gl/RCA-EXA-DEVPRIVATE-WARNING.md`): no pixel or leak effect (EXA overwrites the ptr before use; G vs GA same seed = different counts, identical xdigest); dangling-after-unlock is latent only. Counts are deterministic per seed across builds (oracle-g-s11 = 534 on 0245ff3…f592241; R1 oracle 2714 since 88e3f17) → usable as an exact oracle. Besides the direct calls (W1), Gate A itself writes the ptr (W2 `gateADirectTryPrepare` 3383/3389, W3 `gateAPairRelockCpu` 3788/3796): the save/restore fix (Fix-2) silences non-Gate-A runs only; Gate A oracle G0 keeps ≥645 hits on BGRA src buffers until those 4 writes are removed (Fix-3, needs Sol-level authorization).
