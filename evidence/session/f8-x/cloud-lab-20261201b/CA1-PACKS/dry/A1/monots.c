// 印出 CLOCK_MONOTONIC 與 CLOCK_REALTIME（奈秒）；runner 用來偵測 cell 期間的牆鐘跳動（EPOCHREALTIME 的有效性檢查）
#include <stdio.h>
#include <time.h>
int main(void){ struct timespec m,r; clock_gettime(CLOCK_MONOTONIC,&m); clock_gettime(CLOCK_REALTIME,&r);
  printf("%lld %lld\n",(long long)m.tv_sec*1000000000LL+m.tv_nsec,(long long)r.tv_sec*1000000000LL+r.tv_nsec); return 0; }
