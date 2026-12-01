#!/usr/bin/env python3
"""select_evidence.py <work_dir> <dest_dir> [--apply]

Pick the cloud-lab raw files worth publishing from each researcher's work dir:
text results, scripts and sources only; no binaries, no generated repos, no
large fixtures. Dry run by default (prints what it would copy and why it skips).
"""
import os
import re
import shutil
import sys

EXT = {".json", ".txt", ".csv", ".sh", ".py", ".c", ".h", ".rs", ".toml", ".out", ".log", ".md", ".tsv", ".diff"}
SKIP_DIRS = {"repo", "r", "src", "inst", "target", "proot-exitkill", "git255", "node_modules", ".git",
             "mesa", "tx11", "lab", "t3-link", "t3-rename", "rt", "h", "objects", "venv", ".venv"}
MAX_FILE = 900_000
MAX_PER_DIR = 40
SECRET = re.compile(r"(?i)(token|secret|passw|api[_-]?key|authorization|cookie|credential)[\w-]*\s*[=:]\s*\S{12,}")
ENVDUMP = re.compile(r"(?m)^(HOME|PATH|USER|SHELL)=")


def is_binary(path):
    with open(path, "rb") as f:
        head = f.read(4096)
    return head.startswith(b"\x7fELF") or b"\x00" in head


def main():
    work, dest = sys.argv[1], sys.argv[2]
    apply = "--apply" in sys.argv
    picked, skipped = [], []
    for root, dirs, files in os.walk(work):
        rel = os.path.relpath(root, work)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(("repo", "ct-", "t3-", "co-", "mig-")) and depth < 3]
        cand = [f for f in files if os.path.splitext(f)[1] in EXT]
        if len(cand) > MAX_PER_DIR:
            skipped.append((rel, f"{len(cand)} files (generated fixture?)"))
            continue
        for f in cand:
            p = os.path.join(root, f)
            if os.path.getsize(p) > MAX_FILE:
                skipped.append((os.path.join(rel, f), "too large"))
                continue
            if is_binary(p):
                skipped.append((os.path.join(rel, f), "binary"))
                continue
            text = open(p, errors="replace").read()
            if SECRET.search(text) or len(ENVDUMP.findall(text)) >= 3:
                skipped.append((os.path.join(rel, f), "possible secret/env dump: needs manual review"))
                continue
            picked.append(os.path.normpath(os.path.join(rel, f)))
    for r, why in skipped:
        print("SKIP", r, "-", why)
    total = sum(os.path.getsize(os.path.join(work, p)) for p in picked)
    print(f"PICK {len(picked)} files, {total} bytes")
    if apply:
        for p in picked:
            d = os.path.join(dest, p)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(os.path.join(work, p), d)


if __name__ == "__main__":
    main()
