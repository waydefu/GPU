"""Validate published evidence, screen added and active text, and check docs and workflows without logging matched values."""

import gzip
import ipaddress
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ACTIVE = (
    "HANDOFF.md", "AGENTS.md", "WORKTREE-MAP.md", "README.md", "TEST-MATRIX.md", "ADB-CONNECT.md",
    ".claude", ".github", "core-src", "skills", "docs/governance-checks.md",
    "scripts", "patches/run_tiny_pixmap.py",
)

# Prior captures remain immutable everywhere. Closed tracks also reject new files.
CLOSED = (
    "docs/archive/handoffs/", "evidence/baseline/", "evidence/control/", "evidence/nonlegacy/",
    "evidence/session/gate-a-a1/", "evidence/session/gl/", "evidence/session/p2-",
    "evidence/session/s3/", "evidence/session/tiny-pixmap", "evidence/session/xfce-v6/",
    "docs/r8-", "docs/r9-",
)
# Trees whose published files never change; new files are refused only under CLOSED.
FROZEN_ROOTS = ("evidence/", "docs/archive/handoffs/", "docs/r8-*", "docs/r9-*")
# Synthetic private addresses that a tool under test must handle. Only the endpoint check is skipped.
LAN_FIXTURES = ("core-src/claude-hooks/f8-redline.cases.tsv",)
# Live tool sources that read ~/.gemini config files (never session data). Only the local-path check is skipped.
GEMINI_CONFIG_TOOLS = ("core-src/f8-tools/usr-local-bin/f8-update", "core-src/f8-tools/local-bin/f8-rules")
# Records that are never rewritten, and trees that stay on the phone: their links are not checked.
UNCHECKED_DOCS = ("evidence/", "docs/archive/")
LOCAL_ONLY = ("src/", "docs/archive/handoffs/")
MAX_ADDED_BYTES = 5 * 1024 * 1024
# Detected by content, so renaming a file does not hide it.
UNREADABLE_MAGIC = (b"PK\x03\x04", b"\xfd7zXZ\x00", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"BZh", b"\x7fELF")
GZIP_MAGIC, ZSTD_MAGIC = b"\x1f\x8b", b"\x28\xb5\x2f\xfd"
LFS_POINTER = b"version https://git-lfs.github.com/spec/"
BLOCKED_NAME = re.compile(
    r"(?:^|/)(?:raw-logcat[^/]*|(?:collect-input\.txt|x3\.maps)(?:\.zst|\.gz)?|\.env(?:\.[^/]*)?"
    r"|adbkey(?:\.pub)?|hosts\.yml|id_(?:rsa|ecdsa|ed25519)(?:\.pub)?"
    r"|[^/]*\.(?:pem|key|p12|pfx|jks|keystore|apk|aab|zip|7z|rar|tar|tgz|xz|bz2|tar\.(?:gz|zst)))$",
    re.IGNORECASE,
)
SHA = re.compile(r"[a-f0-9]{40}")
LOCAL_PATH = re.compile(r"/root/\.gemini/")
CREDENTIAL = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{22,}"
    r"|AIza[0-9A-Za-z_-]{35}|ya29\.[0-9A-Za-z._-]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|glpat-[A-Za-z0-9_-]{20,}|xox[baprs]-[0-9A-Za-z-]{20,}|hf_[A-Za-z0-9]{30,}"
    r"|(?:sk|rk)_live_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{32,}|npm_[A-Za-z0-9]{30,})\b"
    r"|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|(?i:(?:refresh|access|id)_token|client_secret)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9/+=_.-]{24,}"
    r"|(?i:aws_secret_access_key|authorization\s*:\s*bearer)\s*[:=]?\s*['\"]?[A-Za-z0-9/+=_.-]{24,}"
)
ENDPOINT = re.compile(
    r"(?<![\w.])(?P<v4>(?:[0-9]{1,3}\.){3}[0-9]{1,3}):(?P<p4>[0-9]{1,5})(?!\w|\.[0-9])"
    r"|\[(?P<v6>[A-Fa-f0-9:.]+)(?:%[\w.-]+)?\]:(?P<p6>[0-9]{1,5})(?![\w.])"
)
LAN = tuple(ipaddress.ip_network(net) for net in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
    "100.64.0.0/10", "fc00::/7", "fe80::/10",
))
LINK = re.compile(r"\]\(\s*<?([^()<>\s]+)>?(?:\s+\"[^\"]*\")?\s*\)")
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([^'\"\s#]+)", re.MULTILINE)


def git(*args):
    return subprocess.check_output(["git", *args])


def nul_list(data):
    return [item for item in os.fsdecode(data).split("\0") if item]


def name_status(base, head, *paths):
    fields = nul_list(git("diff", "--name-status", "-z", "--no-renames", base, head, "--", *paths))
    if len(fields) % 2:
        raise ValueError("incomplete diff")
    return list(zip(fields[::2], fields[1::2]))


def check_range(base, head, event, pr_head="", base_ref=""):
    """The commit to compare `head` against. For a pull request that is the first parent of GitHub's merge commit: the
    base branch as GitHub merged it. The event's base SHA (`base`) can lag behind it when the base branch moved shortly
    before the event, so it only has to be an ancestor of that parent; the second parent has to be the event's head,
    and the first has to be on the base branch as fetched (`base_ref`): a merge GitHub made before the pull request
    was moved to another base is refused, not compared from the old one."""
    if not SHA.fullmatch(base) or not SHA.fullmatch(head) or git("rev-parse", "HEAD").decode().strip() != head:
        raise ValueError("missing or mismatched comparison SHA")
    if event not in ("pull_request", "push"):
        raise ValueError("missing or unsupported governance event")
    if event == "pull_request":
        if not SHA.fullmatch(pr_head):
            raise ValueError("missing pull request head SHA")
        parents = git("rev-list", "--parents", "-n", "1", head).decode().split()[1:]
        if len(parents) != 2 or parents[1] != pr_head:
            raise ValueError("checkout is not the merge of the pull request head")
        tip = f"refs/remotes/origin/{base_ref}"
        if not base_ref or subprocess.run(["git", "merge-base", "--is-ancestor", base, parents[0]]).returncode \
                or subprocess.run(["git", "merge-base", "--is-ancestor", parents[0], tip]).returncode:
            raise ValueError("checkout does not match the pull request base")
        base = parents[0]
    subprocess.run(["git", "merge-base", "--is-ancestor", base, head], check=True)
    return base


def guard_frozen(base, head):
    return [
        (status, path) for status, path in name_status(base, head, *FROZEN_ROOTS)
        if status != "A" or path.startswith(CLOSED)
    ]


def unpack(blob):
    """Undo gzip and zstd layers; refuse anything nested too deeply to trust."""
    for _ in range(4):
        if blob.startswith(GZIP_MAGIC):
            blob = gzip.decompress(blob)
        elif blob.startswith(ZSTD_MAGIC):
            blob = subprocess.run(["zstd", "-dcq"], input=blob, capture_output=True, check=True).stdout
        else:
            return blob
    raise ValueError("compressed content nested too deeply")


def added_text(base, head, status, path, blob):
    """Return the text this range introduces: all of a new or compressed file, otherwise only its added lines."""
    if blob.startswith((GZIP_MAGIC, ZSTD_MAGIC)):
        blob = unpack(blob)
    elif status != "A":
        patch = git("diff", "-U0", "--text", "--no-renames", "--no-ext-diff", "--no-textconv",
                    base, head, "--", f":(literal){path}")
        hunks = patch.split(b"\n@@", 1)
        lines = hunks[1].split(b"\n") if len(hunks) == 2 else []
        blob = b"\n".join(line[1:] for line in lines if line.startswith(b"+"))
    return blob.decode("utf-8", errors="replace")


def guard_added(base, head):
    """Screen everything the range adds, in every directory, not only the active files."""
    problems = []
    for status, path in name_status(base, head):
        if status == "D":
            continue
        if content_flags(path):
            problems.append(("<redacted path>", "sensitive path name"))
            continue
        if status == "A" and BLOCKED_NAME.search(path):
            problems.append((path, "file type that is never published"))
            continue
        blob = git("cat-file", "blob", f"{head}:{path}")
        if len(blob) > MAX_ADDED_BYTES:
            problems.append((path, f"larger than {MAX_ADDED_BYTES} bytes"))
            continue
        if blob.startswith(LFS_POINTER):
            problems.append((path, "Git LFS pointer, whose content cannot be screened"))
            continue
        if blob.startswith(UNREADABLE_MAGIC):
            problems.append((path, "binary or archive that cannot be screened"))
            continue
        flags = content_flags(added_text(base, head, status, path, blob), path)
        if flags:
            problems.append((path, ", ".join(flags)))
    return problems


def lan_endpoint(text):
    for match in ENDPOINT.finditer(text):
        try:
            address = ipaddress.ip_address(match["v4"] or match["v6"])
        except ValueError:
            continue
        if 0 < int(match["p4"] or match["p6"]) <= 65535:
            address = getattr(address, "ipv4_mapped", None) or address
            if any(address in network for network in LAN):
                return True
    return False


def content_flags(text, path=""):
    return [
        kind for kind, violation in (
            ("local session path", path not in GEMINI_CONFIG_TOOLS and LOCAL_PATH.search(text)),
            ("credential pattern", CREDENTIAL.search(text)),
            ("private LAN endpoint", path not in LAN_FIXTURES and lan_endpoint(text)),
        ) if violation
    ]


def broken_links(tracked):
    known = set(tracked) | {"."}
    for name in tracked:
        parent = posixpath.dirname(name)
        while parent and parent not in known:
            known.add(parent)
            parent = posixpath.dirname(parent)
    broken = []
    for name in tracked:
        if not name.endswith(".md") or name.startswith(UNCHECKED_DOCS) or not Path(name).is_file():
            continue
        fenced = False
        for number, line in enumerate(Path(name).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
            if fenced:
                continue
            for target in LINK.findall(line):
                if re.match(r"[A-Za-z][\w+.-]*:|#|//", target):
                    continue
                relative = unquote(re.split(r"[#?]", target)[0])
                start = "" if relative.startswith("/") else posixpath.dirname(name)
                path = posixpath.normpath(posixpath.join(start, relative.lstrip("/")))
                if path not in known and not f"{path}/".startswith(LOCAL_ONLY):
                    broken.append((name, number, target))
    return broken


def unpinned_actions(text):
    return [
        action for action in USES.findall(text)
        if not action.startswith("./") and not re.fullmatch(r"[^@]+@[a-f0-9]{40}", action)
    ]


def scan_active():
    files = nul_list(git("ls-files", "-z", "--", *ACTIVE))
    if not all(Path(path).exists() for path in ACTIVE) or not files:
        raise ValueError("active scan inputs missing")
    blocked = False
    for name in files:
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"active scan input is not a regular file: {name!r}")
        if content_flags(name):
            print("Blocked active file with sensitive path name", file=sys.stderr)
            blocked = True
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        flags = content_flags(text, name)
        if name.startswith(".github/workflows/") and unpinned_actions(text):
            flags.append("action not pinned to a full commit SHA")
        if flags:
            print(f"Blocked {name!r}: {', '.join(flags)}", file=sys.stderr)
            blocked = True
    for name, number, target in broken_links(nul_list(git("ls-files", "-z"))):
        print(f"Broken link {name}:{number} -> {target!r}", file=sys.stderr)
        blocked = True
    return int(blocked)


def check_syntax():
    """Parse every tracked Python and shell source outside the immutable evidence tree."""
    counts = {"python": 0, "shell": 0}
    failed = False
    for name in nul_list(git("ls-files", "-z", "--", ".", ":(exclude)evidence")):
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as handle:
            first = handle.readline(200)
        interpreter = first if first.startswith(b"#!") else b""
        if name.endswith(".py") or b"python" in interpreter:
            counts["python"] += 1
            try:
                compile(path.read_bytes(), name, "exec")
            except (SyntaxError, ValueError) as error:
                print(f"Python syntax error in {name!r}: {error}", file=sys.stderr)
                failed = True
        elif name.endswith(".sh") or re.search(rb"[/ ](?:ba)?sh(?:\s|$)", interpreter):
            counts["shell"] += 1
            if subprocess.run(["bash", "-n", "--", name], check=False).returncode:
                failed = True
    print(f"Parsed {counts['python']} Python and {counts['shell']} shell sources")
    if not all(counts.values()):
        raise ValueError("syntax check found no sources to parse")
    return int(failed)


def main():
    command = sys.argv[1:]
    try:
        if command == ["scan"]:
            return scan_active()
        if command == ["syntax"]:
            return check_syntax()
        if command == ["freeze"]:
            head = os.environ["GITHUB_SHA"]
            base = check_range(os.environ["COMPARE_BASE"], head, os.environ["GITHUB_EVENT_NAME"],
                               os.environ.get("PR_HEAD", ""), os.environ.get("GITHUB_BASE_REF", ""))
            frozen = guard_frozen(base, head)
            for status, path in frozen:
                print(f"Frozen evidence change: {status} {path!r}", file=sys.stderr)
            added = guard_added(base, head)
            for path, reason in added:
                print(f"Blocked change {path!r}: {reason}", file=sys.stderr)
            return int(bool(frozen or added))
        raise ValueError("expected scan, syntax or freeze")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Governance check failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
