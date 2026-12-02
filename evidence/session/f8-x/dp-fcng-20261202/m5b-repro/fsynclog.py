# fsynclog.py <file> : copy stdin to <file> line by line, each line prefixed with epoch time and fsync'd (survives a sudden reboot).
import os, sys, time
fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
for line in sys.stdin.buffer:
    os.write(fd, b"%.3f " % time.time() + line); os.fsync(fd)
