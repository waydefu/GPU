# 紅色對照 ASan／UBSan 日誌摘錄（原檔過大未收錄）

原檔只在研究會話暫存區；下列雜湊是原檔全文的 sha256，供日後若取得原檔時比對。

## asan.log

```
bytes: 1803022
sha256: e0100607f6c2582d81423c89fdd538f765efb1922735fc9f251188f66ea00836
ASan reports (^==pid==ERROR): 504
UBSan runtime errors: 395
ASan SUMMARY lines by kind:
    395 SUMMARY: AddressSanitizer: heap-buffer-overflow f8d-fuzz.c:37 in handle
    109 SUMMARY: AddressSanitizer: stack-buffer-overflow f8d-fuzz.c:19 in split0
```

第一份 ASan 報告（原樣，路徑前綴保留）：

```
==2392==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x5160000002d8 at pc 0x55fe64042f91 bp 0x7ffffb233b40 sp 0x7ffffb233b30
WRITE of size 8 at 0x5160000002d8 thread T0
    #0 0x55fe64042f90 in handle /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:37
    #1 0x55fe6404402f in main /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:59
    #2 0x7f002bc2a1c9 in __libc_start_call_main ../sysdeps/nptl/libc_start_call_main.h:58
    #3 0x7f002bc2a28a in __libc_start_main_impl ../csu/libc-start.c:360
    #4 0x55fe640416c4 in _start (/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-asan+0x66c4) (BuildId: 0219d57ec77c2a005c2007877134797c6869562e)

0x5160000002d8 is located 0 bytes after 600-byte region [0x516000000080,0x5160000002d8)
allocated by thread T0 here:
    #0 0x7f002c8fd340 in calloc ../../../../src/libsanitizer/asan/asan_malloc_linux.cpp:77
    #1 0x55fe64042c3e in handle /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:36
    #2 0x55fe6404402f in main /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:59
    #3 0x7f002bc2a1c9 in __libc_start_call_main ../sysdeps/nptl/libc_start_call_main.h:58
    #4 0x7f002bc2a28a in __libc_start_main_impl ../csu/libc-start.c:360
    #5 0x55fe640416c4 in _start (/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-asan+0x66c4) (BuildId: 0219d57ec77c2a005c2007877134797c6869562e)

SUMMARY: AddressSanitizer: heap-buffer-overflow /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:37 in handle
```

## asan-o2.log

```
bytes: 2121652
sha256: 3d062ddcfccb76faa51faa51431b4c72f86bc6f300fb1a080f2a9f1a89d21b68
ASan reports (^==pid==ERROR): 592
UBSan runtime errors: 482
ASan SUMMARY lines by kind:
    482 SUMMARY: AddressSanitizer: heap-buffer-overflow f8d-fuzz.c:37 in handle
    110 SUMMARY: AddressSanitizer: stack-buffer-overflow f8d-fuzz.c:19 in split0
```

第一份 ASan 報告（原樣，路徑前綴保留）：

```
==11594==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x5160000002d8 at pc 0x55edfb238f91 bp 0x7ffd66bc67a0 sp 0x7ffd66bc6790
WRITE of size 8 at 0x5160000002d8 thread T0
    #0 0x55edfb238f90 in handle /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:37
    #1 0x55edfb23a02f in main /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:59
    #2 0x7fa488a2a1c9 in __libc_start_call_main ../sysdeps/nptl/libc_start_call_main.h:58
    #3 0x7fa488a2a28a in __libc_start_main_impl ../csu/libc-start.c:360
    #4 0x55edfb2376c4 in _start (/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-asan+0x66c4) (BuildId: 0219d57ec77c2a005c2007877134797c6869562e)

0x5160000002d8 is located 0 bytes after 600-byte region [0x516000000080,0x5160000002d8)
allocated by thread T0 here:
    #0 0x7fa4896fd340 in calloc ../../../../src/libsanitizer/asan/asan_malloc_linux.cpp:77
    #1 0x55edfb238c3e in handle /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:36
    #2 0x55edfb23a02f in main /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:59
    #3 0x7fa488a2a1c9 in __libc_start_call_main ../sysdeps/nptl/libc_start_call_main.h:58
    #4 0x7fa488a2a28a in __libc_start_main_impl ../csu/libc-start.c:360
    #5 0x55edfb2376c4 in _start (/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-asan+0x66c4) (BuildId: 0219d57ec77c2a005c2007877134797c6869562e)

SUMMARY: AddressSanitizer: heap-buffer-overflow /tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R01/ca1/r07/f8d-fuzz.c:37 in handle
```

