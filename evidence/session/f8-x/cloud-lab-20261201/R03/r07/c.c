#include <sys/stat.h>
int main(){struct stat st;for(int i=0;i<7;i++)stat("/etc/hostname",&st);return 0;}
