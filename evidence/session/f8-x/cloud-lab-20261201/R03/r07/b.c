#include <fcntl.h>
#include <unistd.h>
int main(){char buf[65536];int fd=open("/proc/self/maps",O_RDONLY);if(fd>=0){while(read(fd,buf,sizeof buf)>0);close(fd);}return 0;}
