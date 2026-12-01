#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <signal.h>
int main(int c,char**v){ const char*m=c>1?v[1]:"ok"; write(1,"out\n",4); write(2,"err\n",4);
 if(!strcmp(m,"ok")){ write(3,"7\n",2); return 7; }
 if(!strcmp(m,"nolf")){ write(3,"5",1); return 0; }
 if(!strcmp(m,"long")){ char b[200]; memset(b,'A',200); write(3,b,200); return 0; }
 if(!strcmp(m,"none")) return 3;
 if(!strcmp(m,"sig")) raise(SIGKILL);
 if(!strcmp(m,"garbage")){ write(3,"abc\n",4); return 0; }
 if(!strcmp(m,"big")){ char b[65536]; memset(b,'x',sizeof b); for(int i=0;i<48;i++) write(1,b,sizeof b); write(3,"0\n",2); return 0; }
 if(!strcmp(m,"neg")){ write(3,"-5\n",3); return 0; }
 if(!strcmp(m,"huge")){ write(3,"99999999999999999999\n",21); return 0; }
 if(!strcmp(m,"nul")){ write(3,"7\0\n",3); return 0; }
 if(!strcmp(m,"lines")){ write(3,"1\n2\n",4); return 0; }
 if(!strcmp(m,"fdclose")){ close(3); return 4; }
 if(!strcmp(m,"split")){ write(3,"1",1); usleep(200000); write(3,"3\n",2); return 0; }
 return 99; }
