#!/bin/sh
# fsmonitor hook v2 UPPER-BOUND stub: claims "nothing changed since token".
# NOT a real watcher. Used only to bound the best case; a real watcher must
# report changes (see t2 red control).
printf 'f8x-tok\0'
