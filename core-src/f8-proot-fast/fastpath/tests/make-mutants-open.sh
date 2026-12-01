#!/bin/bash
# make-mutants-open.sh <libf8fp.c> <outdir> — red controls for the open/DIR/fstat slice; each must turn fpdiff-open red
set -e
S=$1; O=$2; mkdir -p "$O"
mk() { name=$1; shift; sed "$@" "$S" > "$O/$name.c"; cmp -s "$S" "$O/$name.c" && { echo "mutant $name: sed changed nothing" >&2; exit 1; }; gcc -O2 -shared -fPIC -o "$O/$name.so" "$O/$name.c" 2>/dev/null; }
mk mut-nolowfd -e 's/^\tif (f > p) {$/\tif (0) {/'                                                   # lowest-fd hole
mk mut-onebatch -e 's/^\t\tif (d->pos >= d->len) {$/\t\tif (d->pos >= d->len) { if (d->len) return NULL;/'   # big dir listing
mk mut-noseek -e '/^void seekdir/,/^}/{/^\td->pos = d->len = 0;$/d}'                             # telldir/seekdir
mk mut-nol2sfstat -e 's/ \&\& (p\[n\] = 0, !strstr(p, ".l2s"))/ \&\& (p[n] = 0, 1)/'            # hard link nlink
mk mut-nofstatwiden -e 's/^\t\t    \&\& !widened(st->st_dev, st->st_ino, s0)) {$/\t\t    \&\& (s0 = s0, 1)) {/'   # noperm mode
mk mut-nofstatuid -e '/^int fstat(int fd/,/^}/{/st->st_uid = fake_suid;/d;/st->st_gid = fake_sgid;/d}'   # fstat uid/gid
mk mut-nocloexecdir -e '/^DIR \*fdopendir/,/^}/{/F_SETFD, FD_CLOEXEC/d}'                         # fdopendir getfd
mk mut-nofollow -e '/^\tif (flags \& O_NOFOLLOW) { FP(SYS_close, p, 0, 0, 0, 0); return -1; }$/d' \
   -e 's/^\tf = (int)FP(SYS_openat, AT_FDCWD, link, flags | O_CLOEXEC, 0, 0);$/\tf = (int)FP(SYS_openat, AT_FDCWD, link, (flags | O_CLOEXEC) \& ~O_NOFOLLOW, 0, 0);/'   # F_GETFL
mk mut-noslashdir -e '/^\tif (dirslash) {$/,/^\t}$/d'                                     # "file/" must stay ENOTDIR
mk mut-noenoentparent -e 's/^\tif (n > 0 \&\& n < PMAX - 1 \&\& (size_t)n == strlen(h) \&\& memcmp(c, h, (size_t)n) == 0)$/\tif (1)/'   # toroot\/usr
mk mut-noenoentleaf -e 's/^\t\tr = FP(SYS_newfstatat, d, leaf + 1, \&st, AT_SYMLINK_NOFOLLOW, 0);$/\t\tr = -ENOENT; (void)st;/'   # tobind
mk mut-noglue -e 's/^\t\tif (strncmp(binds\[i\], ng, nl) == 0 \&\& binds\[i\]\[nl\] == .\/.) return -1;$/\t\t(void)i;/'   # g-glue
mk mut-glibc238 -e 's/FP_STR(__GLIBC__) "\." FP_STR(__GLIBC_MINOR__)/"2.38"/'   # glibc lock: must stay off (gate=12)
gone() { grep -qF "$2" "$O/$1.c" && { echo "mutant $1 still contains: $2" >&2; exit 1; } || true; }
has() { grep -qF "$2" "$O/$1.c" || { echo "mutant $1 lacks: $2" >&2; exit 1; }; }
gone mut-nolowfd 'if (f > p) {'; has mut-onebatch 'if (d->len) return NULL;'; has mut-nol2sfstat '(p[n] = 0, 1)'
gone mut-nofstatwiden '!widened(st->st_dev, st->st_ino, s0)) {'; gone mut-nocloexecdir 'F_SETFD, FD_CLOEXEC'
gone mut-nofollow 'if (flags & O_NOFOLLOW) { FP(SYS_close, p'; has mut-nofollow '(flags | O_CLOEXEC) & ~O_NOFOLLOW, 0, 0)'
[ "$(grep -c 'd->pos = d->len = 0;' "$O/mut-noseek.c")" = "$(( $(grep -c 'd->pos = d->len = 0;' "$S") - 1 ))" ] || { echo "mut-noseek wrong" >&2; exit 1; }
[ "$(grep -c 'st->st_uid = fake_suid;' "$O/mut-nofstatuid.c")" = "$(( $(grep -c 'st->st_uid = fake_suid;' "$S") - 1 ))" ] || { echo "mut-nofstatuid wrong" >&2; exit 1; }
gone mut-noslashdir 'if (dirslash) {'
has mut-noenoentparent '	if (1)'; has mut-noenoentleaf 'r = -ENOENT; (void)st;'; gone mut-noglue "binds[i][nl] == '/') return -1;"
has mut-glibc238 '"2.38")'
echo "mutants ok: $(ls "$O"/*.so | wc -l)"
