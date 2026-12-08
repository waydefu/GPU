/* execstrip-env.c — built with gcc -static by g-execstrip.sh: a program without PT_INTERP that prints its environment.
 * "exec-null <prog> [args]": execve(prog, args, NULL).  "exec-big <prog> [args]": execve with this environment plus
 * one 128 KiB variable (the largest single string the kernel takes: 131072 bytes with its NUL), placed first, and
 * EXECSTRIP_LD_PRELOAD passed on as LD_PRELOAD (this program's own LD_PRELOAD went through the strip already: static). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
extern char **environ;
int main(int argc, char **argv)
{
	if (argc > 2 && strcmp(argv[1], "exec-null") == 0) {
		execve(argv[2], argv + 2, NULL);
		perror("execve");
		return 127;
	}
	if (argc > 2 && strcmp(argv[1], "exec-big") == 0) {
		size_t n = 0, len = 131072 - 1;
		while (environ[n] != NULL) n++;
		char **env = calloc(n + 2, sizeof *env), *big = malloc(len + 1);
		memcpy(big, "BIG=", 4); memset(big + 4, 'x', len - 4); big[len] = '\0';
		size_t k = 0;
		env[k++] = big;
		for (size_t i = 0; i < n; i++) {
			if (strncmp(environ[i], "LD_PRELOAD=", 11) == 0) continue;
			env[k++] = strncmp(environ[i], "EXECSTRIP_LD_PRELOAD=", 21) == 0 ? environ[i] + 10 : environ[i];
		}
		execve(argv[2], argv + 2, env);
		perror("execve");
		return 127;
	}
	for (char **e = environ; *e != NULL; e++)
		puts(*e);
	return 0;
}
