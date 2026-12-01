// tblock.so — test only: a dependency of tblockmain, so its constructor runs before libf8fp's. TBLOCK selects what it
// does to the trampoline page first: take (map the address, as Electron's allocator once did), rw / none (change
// the protection of the page proot-fp's loader mapped), setuid (an id change before fp_init: must keep it off).
#define _GNU_SOURCE
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
long tblock_result;
__attribute__((constructor)) static void take(void)
{
	const char *m = getenv("TBLOCK");
	void *a = (void *)0x28f8f00000UL;
	if (!m || !strcmp(m, "take")) {
		void *p = mmap(a, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
		tblock_result = p == MAP_FAILED ? -errno : 1;
	} else if (!strcmp(m, "rw")) tblock_result = mprotect(a, 4096, PROT_READ | PROT_WRITE) ? -errno : 2;
	else if (!strcmp(m, "none")) tblock_result = mprotect(a, 4096, PROT_NONE) ? -errno : 3;
	else if (!strcmp(m, "setuid")) tblock_result = setuid(getuid()) ? -errno : 4;
}
