#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <jansson.h>
#include <sys/socket.h>
#include <sys/un.h>
static void*h(void*p){ int c=(int)(long)p; size_t cap=1<<16,len=0; char*b=malloc(cap);
  for(;;){ char*nl; while(!(nl=memchr(b,'\n',len))){ if(len==cap){cap*=2;b=realloc(b,cap);} ssize_t r=read(c,b+len,cap-len); if(r<=0){close(c);free(b);return 0;} len+=r; }
    json_error_t e; json_t*m=json_loadb(b,nl-b,0,&e); if(!m){close(c);return 0;}
    json_t*id=json_object_get(m,"id"); const char*me=json_string_value(json_object_get(m,"method"));
    if(!me||strcmp(me,"tools/call")){close(c);return 0;}
    json_t*a=json_object_get(json_object_get(m,"params"),"arguments");
    json_t*r=json_pack("{s:s,s:O,s:{s:b,s:i}}","jsonrpc","2.0","id",id,"result","ok",1,"n",(json_int_t)json_object_size(a));
    char*o=json_dumps(r,JSON_COMPACT); size_t ol=strlen(o); o=realloc(o,ol+2); o[ol]='\n'; write(c,o,ol+1); free(o); json_decref(r); json_decref(m);
    size_t rem=len-(nl-b)-1; memmove(b,nl+1,rem); len=rem; } }
int main(int c,char**v){ unlink(v[1]); int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strcpy(a.sun_path,v[1]); bind(s,(void*)&a,sizeof a); listen(s,64);
  for(;;){ int k=accept(s,0,0); pthread_t t; pthread_create(&t,0,h,(void*)(long)k); pthread_detach(t);} }
