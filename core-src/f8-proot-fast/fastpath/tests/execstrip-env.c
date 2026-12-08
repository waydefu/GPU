/* execstrip-env.c — built with gcc -static by g-execstrip.sh: a program without PT_INTERP that prints its environment. */
#include <stdio.h>
extern char **environ;
int main(void)
{
	for (char **e = environ; *e != NULL; e++)
		puts(*e);
	return 0;
}
