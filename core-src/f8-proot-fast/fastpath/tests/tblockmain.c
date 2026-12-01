#include <stdio.h>
#include <sys/stat.h>
extern long tblock_result;
int main(void) { struct stat st; int r = stat("/usr/bin/git", &st); printf("blocker=%ld stat=%d\n", tblock_result, r); return 0; }
