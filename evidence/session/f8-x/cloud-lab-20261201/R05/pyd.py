import socket, os, json, threading, sys, time
s = socket.socket(socket.AF_UNIX); p = sys.argv[1]
try: os.unlink(p)
except FileNotFoundError: pass
s.bind(p); s.listen(8)
def rss(): return [l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1]
print("RSS_idle_kB", rss(), flush=True)
time.sleep(30)
