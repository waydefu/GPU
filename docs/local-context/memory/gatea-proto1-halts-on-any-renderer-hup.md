---
name: gatea-proto1-halts-on-any-renderer-hup
description: "With TERMUX_X11_GATEA_PROTO=1 (MODE=G) the X server _exit(127)s on ANY renderer disconnect — swipe from Recents, force-stop, LMK — even with zero Gate A traffic."
metadata:
  node_type: memory
  type: project
  originSessionId: 4b83df4f-85b1-4fd2-9ba3-e54bb6f3bde2
  modified: 2026-09-24T06:09:08.957Z
---

Under `TERMUX_X11_GATEA_PROTO=1`, `handleLorieEventsProto` (cmdentrypoint.cpp:1309-1320) treats a renderer socket HUP as `gateAFatalFromInput(6,"x-hup")` → `lorieGateAFatalHalt` → logcat `GATEA_FATAL_HALT what=x-hup reason=6` + `_exit(127)` (nothing on stderr). `lorieGateAActive()` is true as soon as the renderer connects (every connection binds a generation), so an idle X dies too. Proven 2026-09-24 (dry-run 02: user swiped com.waydefu.x11gpu → X3 halted 21 ms later; summary nextSequence=0, c0..c20=0). PROTO unset uses the legacy handler, which just closes the connection and survives — except `gateAXFatal` in the Present-copy / GPU-composite waits is not PROTO-gated (HUP or surface loss mid-wait still halts).

**Why:** P1 rule "an active generation cannot survive HUP"; R7-10's expected `x-hup/6` is the in-flight case, but the rule also fires when idle.

**How to apply:** When X3 "dies after the app was swiped/backgrounded", check logcat for `GATEA_FATAL_HALT` before blaming EXA/GPU code. For daily use or long benches, don't run PROTO=1. Idle-HUP survival is a proposed, unauthorized Gate A policy change (RCA-X3-EXA-DEVPRIVATE-SWIPE.md Fix-1). Related: [[exa-devprivate-warning-nonfatal]], [[de-reset-kills-gatea]].
