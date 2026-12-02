# heartbeat.py <file> : every 1 s append epoch, max CPU-zone temp (excl. cpu-hw-trip), battery zone, MemAvailable; fsync each line.
import os, sys, time, glob
fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
zones = []
for z in glob.glob("/sys/class/thermal/thermal_zone*"):
    try: t = open(z + "/type").read().strip()
    except OSError: continue
    if t.startswith("cpu-hw-trip"): continue
    if t.startswith("cpu") or t == "battery": zones.append((t, z + "/temp"))
def rd(p):
    try: return int(open(p).read())
    except (OSError, ValueError): return None
while True:
    c = [v for t, p in zones if t != "battery" for v in [rd(p)] if v is not None]
    b = [rd(p) for t, p in zones if t == "battery"]
    m = next((l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemAvailable")), "?")
    os.write(fd, b"%.3f cpu_max=%s bat=%s memKB=%s\n" % (time.time(), str(max(c)/1000 if c else None).encode(), str(b[0]/1000 if b and b[0] is not None else None).encode(), m.encode()))
    os.fsync(fd); time.sleep(1)
