#include <xcb/xcb.h>
#include <xcb/shm.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
int main(){int sc;xcb_connection_t*c=xcb_connect(NULL,&sc);if(xcb_connection_has_error(c))return 2;
 xcb_shm_query_version_reply_t*v=xcb_shm_query_version_reply(c,xcb_shm_query_version(c),NULL);
 printf("MIT-SHM %d.%d shared_pixmaps=%d\n",v->major_version,v->minor_version,v->shared_pixmaps);
 xcb_shm_seg_t seg=xcb_generate_id(c);
 xcb_shm_create_segment_reply_t*r=xcb_shm_create_segment_reply(c,xcb_shm_create_segment(c,seg,1<<20,0),NULL);
 if(!r){puts("create_segment FAILED");return 1;}
 int*fds=xcb_shm_create_segment_reply_fds(c,r);void*p=mmap(0,1<<20,PROT_READ|PROT_WRITE,MAP_SHARED,fds[0],0);
 printf("create_segment OK fd=%d map=%s nfd=%d\n",fds[0],p==MAP_FAILED?"FAIL":"ok",r->nfd);
 /* attach_fd path with own memfd */
 int mf=memfd_create("t",0);ftruncate(mf,1<<20);xcb_shm_seg_t s2=xcb_generate_id(c);
 xcb_void_cookie_t ck=xcb_shm_attach_fd_checked(c,s2,mf,0);xcb_generic_error_t*e=xcb_request_check(c,ck);
 printf("attach_fd %s\n",e?"ERROR":"OK");return 0;}
