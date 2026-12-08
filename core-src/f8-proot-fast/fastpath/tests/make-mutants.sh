#!/bin/bash
# make-mutants.sh <libf8fp.c> <outdir> — red controls: each removes one guard; the named test must then go red
set -e
S=$1; O=$2; mkdir -p "$O"
mk() { name=$1; shift; sed "$@" "$S" > "$O/$name.c"; cmp -s "$S" "$O/$name.c" && { echo "mutant $name: sed changed nothing" >&2; exit 1; }; gcc -O2 -shared -fPIC -o "$O/$name.so" "$O/$name.c"; }
mk mut-nouid -e '/st->st_uid = fake_suid;/d' -e '/stx->stx_uid = fake_suid;/d'                           # fpdiff
mk mut-dots -e 's/if ((dot || dotdot) \&\& (named || path\[0\] == .\/.)) return -1;/(void)named;/'      # fpdiff dot paths
mk mut-nogen -e 's/static int bindings_changed(void) { return !bind_gen || __atomic_load_n(bind_gen, __ATOMIC_ACQUIRE) != 0; }/static int bindings_changed(void) { return 0; }/'   # othermount*
mk mut-nomapguard -e 's/if ((fl \& MAP_FIXED) \&\& hits_tramp((unsigned long)a, len)) off();/(void)0;/'  # mapfixed
mk mut-notrunc -e 's/if (n <= 0 || n >= (long)sizeof(c) - 1) return -1;   \/\/ maybe truncated: it would name an ancestor/if (n <= 0) return -1;/'   # dirfdlong
mk mut-noguards -e 's/static int bindings_changed(void) { return !bind_gen || __atomic_load_n(bind_gen, __ATOMIC_ACQUIRE) != 0; }/static int bindings_changed(void) { return 0; }/' \
   -e 's/^int chroot(const char \*p) { NEXT(chroot); off(); /int chroot(const char *p) { NEXT(chroot); /' \
   -e 's/{ NEXT(mount); off(); /{ NEXT(mount); /' -e 's/^\telse off();$/\telse (void)0;/'   # chroot, syschroot, mount
mk mut-nochmod -e 's/	if (__atomic_load_n(\&bind_gen\[1\], __ATOMIC_ACQUIRE) != 0) return 1;/	(void)0;/' \
   -e '/if (__atomic_load_n(\&bind_gen\[3 + 2 \* i\], __ATOMIC_ACQUIRE) == dev/s/.*/		(void)i;/' \
   -e 's/	return chmod_seq() != s0;/	(void)s0; return 0;/'   # m2
mk mut-nokeepfd -e 's/	if (!gen_fd_ours || lo > 900 || hi < 900) return raw6(SYS_close_range, lo, hi, flags, 0, 0, 0);/	return raw6(SYS_close_range, lo, hi, flags, 0, 0, 0);/' \
   -e 's/if (fd == 900 \&\& gen_fd_ours) return 0; //'   # keepfd
mk mut-nol2s -e '/if (strstr(t, ".l2s")) return 1;/d'   # fpstress writer, g-wrdiff (lstat of a link2symlink hard link)
# a sed that matched only part of what it should remove would leave a guard in and the red control blind
gone() { grep -qF "$2" "$O/$1.c" && { echo "mutant $1 still contains: $2" >&2; exit 1; } || true; }
gone mut-nochmod 'bind_gen[3 + 2 * i]'; gone mut-nochmod 'return chmod_seq() != s0;'; gone mut-nogen '__atomic_load_n(bind_gen, __ATOMIC_ACQUIRE) != 0'
gone mut-nomapguard 'if ((fl & MAP_FIXED) && hits_tramp'; gone mut-nol2s 'if (strstr(t, ".l2s")) return 1;'; gone mut-nokeepfd 'if (!gen_fd_ours || lo > 900'; gone mut-nokeepfd 'if (fd == 900 && gen_fd_ours)'
echo "mutants ok: $(ls "$O"/*.so | wc -l)"
