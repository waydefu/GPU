# ART JIT Crash Triage on Android (Termux:X11 0x4800xxxx / dalvik-jit class)

Cross-project global memory for all agents (Sol High, Luna Max, Codex, Cursor).

## 1. Crash Signature

When an Android `app_process64` process (e.g., Termux:X11 experimental server `:3`) crashes on startup with:
- **PC**: `0x4800xxxx` (e.g. `0x4800226c`, `0x4800229c`, `0x48000478`).
- **Memory Map Check**: `/proc/$PID/maps` binds `0x48000000-0x4a000000` to `[anon_shmem:dalvik-jit-code-cache]` (r-xs).
- **Signal**: `signo=11` (SIGSEGV), `si_code=1` (SEGV_MAPERR), `si_addr=0x0` (NULL dereference).
- **Registers (ARM64)**: `x0=0x61`, `x1=0x0680f338` (Dalvik heap object space), `x8=0x3`.
- **Uraw / Memory**: Contains ART runtime stub strings, notably `undleMonitorStub` (ARM64 qwords `0x6e6f4d656c646e75` + `0x62757453726f7469`).
- **Backtrace**: In native libraries (like `libXlorie.so`), the only visible frame is the signal handler itself (`p2a3CrashHandler` at `InitOutput.c:425`). The fault did not originate in native C/C++ code.

## 2. Root Cause Classification

- **Mechanism**: Termux:X11 launches via `/system/bin/app_process64`. During early initialization, `CmdEntryPoint.java` creates a synthetic context via `sun.misc.Unsafe.allocateInstance(ActivityThread.class)`. On Android 16 / HyperOS 3 (observed before the F8 moved to Android 17 / HyperOS 4 on 2026-12-14; not re-checked on Android 17), the ART runtime's JIT compiler or monitor/locking stub occasionally experiences a low-probability race condition accessing an uninitialized field during startup.
- **Classification**: `OBSERVED / VM-JIT-CLASS / ROOT CAUSE NOT PROVEN`.
- **Falsification**: It is **NOT** a defect in native DDX, EGL, renderer, or socket pump C/C++ code. In particular, it reproduces under `PROTO=0` where Gate A socket logic is completely inert.

## 3. High & Low Tier Agent Collaboration Protocol

### Low-Tier Agents (Luna Max Scout / Worker)
- **Role**: Fact and evidence gathering only.
- **Actions**:
  1. Capture exact PC, LR, SP, FP, and registers `x0..x8`.
  2. Read `/proc/$PID/maps` to confirm whether the PC falls inside `dalvik-jit-code-cache` vs native `.so`.
  3. Check `Uraw` for ART stub strings (`undleMonitorStub`).
  4. Verify whether native backtrace frames are only signal handlers.
  5. Return concise minimum evidence packet: maps hit, register state, logcat snippet.
- **Strict Prohibition**: Never declare native code as the root cause; never propose or write C/C++ patches for JIT-cache crashes.

### High-Tier Agents (Sol High / Lead Architect)
- **Role**: Triage, authorization, and gate control.
- **Actions**:
  1. Enforce **Fail-Closed**: Do not automatically proceed to subsequent test gates (such as R3/R4) after a crash.
  2. Request explicit user authorization for **exactly one bounded rerun** (historical non-repro pattern).
  3. If rerun passes: Classify as `NON-REPRODUCED / ROOT CAUSE NOT PROVEN` (same status as historical PID 21977 and 21639).
  4. Prohibit speculative C/C++ source code modifications.
