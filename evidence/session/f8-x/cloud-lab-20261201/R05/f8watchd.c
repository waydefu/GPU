// R05 prototype: native inotify change-log daemon + fsmonitor hook client (single binary).
// daemon: f8watchd serve <root> <sock>      client(hook v2): f8watchd hook <sock> 2 <token>
#define _GNU_SOURCE
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <dirent.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <poll.h>
#include <errno.h>
#define MAXW 65536
static int ifd; static char *wpath[MAXW]; static int wd_of[MAXW]; static int nw;
static char *root; static size_t rootlen;
static char *log_; static size_t loglen, logcap; static unsigned long epoch;
static void logadd(const char*p){ size_t n=strlen(p)+1; if(loglen+n>logcap){logcap=(logcap+n)*2; log_=realloc(log_,logcap);} memcpy(log_+loglen,p,n); loglen+=n; }
static void addwatch(const char*path){
  int wd=inotify_add_watch(ifd,path,IN_MODIFY|IN_ATTRIB|IN_CREATE|IN_DELETE|IN_MOVED_FROM|IN_MOVED_TO|IN_CLOSE_WRITE|IN_DELETE_SELF|IN_MOVE_SELF);
  if(wd<0) return; for(int i=0;i<nw;i++) if(wd_of[i]==wd){free(wpath[i]);wpath[i]=strdup(path);return;}
  if(nw<MAXW){wd_of[nw]=wd;wpath[nw]=strdup(path);nw++;}
}
static void walk(const char*dir){
  addwatch(dir); DIR*d=opendir(dir); if(!d) return; struct dirent*e;
  while((e=readdir(d))){ if(e->d_name[0]=='.'&&(!e->d_name[1]||(e->d_name[1]=='.'&&!e->d_name[2])))continue;
    if(!strcmp(e->d_name,".git")&&strlen(dir)==rootlen)continue;
    char p[4096]; snprintf(p,sizeof p,"%s/%s",dir,e->d_name);
    if(e->d_type==DT_DIR) walk(p); }
  closedir(d);
}
static void drain(void){
  char buf[65536] __attribute__((aligned(8)));
  for(;;){ ssize_t n=read(ifd,buf,sizeof buf); if(n<=0)break;
    for(char*p=buf;p<buf+n;){ struct inotify_event*ev=(void*)p; p+=sizeof*ev+ev->len;
      if(ev->mask&IN_Q_OVERFLOW){ epoch++; loglen=0; logadd("/"); continue; }
      const char*dir=NULL; for(int i=0;i<nw;i++) if(wd_of[i]==ev->wd){dir=wpath[i];break;}
      if(!dir)continue; char full[4096];
      if(ev->len) snprintf(full,sizeof full,"%s/%s",dir,ev->name); else snprintf(full,sizeof full,"%s",dir);
      const char*rel=full+rootlen; if(*rel=='/')rel++; if(!*rel)rel="."; 
      logadd(rel);
      if((ev->mask&IN_ISDIR)&&(ev->mask&(IN_CREATE|IN_MOVED_TO))) walk(full);
    } } }
int main(int c,char**v){
  if(c>=4&&!strcmp(v[1],"hook")){ // hook <sock> 2 <token>
    int s=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,v[2],sizeof a.sun_path-1);
    char req[256]; snprintf(req,sizeof req,"%s\n",c>4?v[4]:"");
    if(connect(s,(void*)&a,sizeof a)<0){ fwrite("f8x-none\0/\0",1,11,stdout); return 0; } // daemon down => everything dirty
    write(s,req,strlen(req)); char b[65536]; ssize_t n; while((n=read(s,b,sizeof b))>0) fwrite(b,1,n,stdout); return 0; }
  if(c<4||strcmp(v[1],"serve")) return 2;
  root=v[2]; rootlen=strlen(root); ifd=inotify_init1(IN_NONBLOCK); walk(root);
  fprintf(stderr,"watches=%d\n",nw);
  int ls=socket(AF_UNIX,SOCK_STREAM,0); struct sockaddr_un a={.sun_family=AF_UNIX}; strncpy(a.sun_path,v[3],sizeof a.sun_path-1); unlink(v[3]);
  bind(ls,(void*)&a,sizeof a); listen(ls,16); epoch=getpid();
  struct pollfd pf[2]={{ls,POLLIN},{ifd,POLLIN}};
  for(;;){ poll(pf,2,-1); if(pf[1].revents)drain();
    if(pf[0].revents){ int s=accept(ls,0,0); drain(); char req[256]={0}; ssize_t n=read(s,req,255); if(n>0)req[n-1]=0; // token "epoch:off"
      unsigned long e=0,o=0; int ok=(sscanf(req,"%lu:%lu",&e,&o)==2&&e==epoch&&o<=loglen);
      char hdr[64]; int hl=snprintf(hdr,sizeof hdr,"%lu:%zu",epoch,loglen); write(s,hdr,hl+1);
      if(!ok) write(s,"/\0",2); else if(loglen>o) write(s,log_+o,loglen-o);
      close(s); } }
}
