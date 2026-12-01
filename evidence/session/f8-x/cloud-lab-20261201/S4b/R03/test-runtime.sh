#!/bin/bash
# Offline test of dp01-freq.s4b.sh + guard integration with a fake sysfs (no device). Red case: unreadable idle/freq => null.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d /tmp/claude-0/s4b-rt.XXXX); export J=$T
for c in 0 1 2 3 4 5; do mkdir -p $T/sys/cpu$c/cpufreq $T/sys/cpu$c/cpuidle/state0 $T/sys/cpu$c/cpuidle/state1
  echo $((1200000+c*100000)) > $T/sys/cpu$c/cpufreq/scaling_cur_freq; echo "0-5" > $T/sys/cpu$c/cpufreq/related_cpus; echo walt > $T/sys/cpu$c/cpufreq/scaling_governor
  echo 2745600 > $T/sys/cpu$c/cpufreq/scaling_max_freq; echo 3628800 > $T/sys/cpu$c/cpufreq/cpuinfo_max_freq
  echo WFI > $T/sys/cpu$c/cpuidle/state0/name; echo 10 > $T/sys/cpu$c/cpuidle/state0/usage; echo 5 > $T/sys/cpu$c/cpuidle/state0/time
  echo C1 > $T/sys/cpu$c/cpuidle/state1/name; echo 20 > $T/sys/cpu$c/cpuidle/state1/usage; echo 9 > $T/sys/cpu$c/cpuidle/state1/time; done
rm $T/sys/cpu5/cpufreq/scaling_cur_freq; rm -r $T/sys/cpu5/cpuidle           # RED: unreadable -> must be null (not 0)
echo "MemAvailable: 4000000 kB" > $T/meminfo; mkdir -p $T/th/thermal_zone0; echo cpu-0 > $T/th/thermal_zone0/type; echo 40000 > $T/th/thermal_zone0/temp; echo 300 > $T/bat
cp $HERE/f8x-guard.orig.sh $T/f8x-guard.sh; echo "echo hi" > $T/helper.sh
h=$(sha256sum $T/helper.sh | cut -d' ' -f1)
printf 'INPUT_SHA256=%s  helper.sh\nROUNDS=4\nHOUSEKEEPING_CPU=1\n' "$h" > $T/FREEZE.md; fz=$(sha256sum $T/FREEZE.md | cut -d' ' -f1)
fail=0; ck() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
(
  export F8X_FREEZE_SHA256=$fz F8X_MEMINFO=$T/meminfo F8X_THERMAL_ROOT=$T/th F8X_BATTERY_TEMP=$T/bat F8X_SYSFS_CPU=$T/sys F8X_PACK=rt
  . $T/f8x-guard.sh; guard_init helper.sh
  F8X_HOUSEKEEPING_CPU=$(freeze_num HOUSEKEEPING_CPU); FREQ_INTERVAL_S=0.05
  . $HERE/dp01-freq.s4b.sh
  freq_start c1 2 3 5; sleep 1.0; freq_stop
  python3 -c 'import time; time.sleep(30)' & bp=$!; own $bp TERM "fake burner"
  freq_start c2 2; sleep 0.3                       # leave sampler + burner running, exit -> EXIT trap must signal them
  echo "$bp" > $T/bp; echo "$FREQ_PID" > $T/sp
) ; sleep 0.5
ck "rows for cpu2 in 1 s sampling (>=10 and <=30 at 50 ms)" '[ $(awk -F"\t" "\$2==\"c1\"&&\$3==\"run\"&&\$4==2" $T/freq.tsv | wc -l) -ge 10 ] && [ $(awk -F"\t" "\$2==\"c1\"&&\$3==\"run\"&&\$4==2" $T/freq.tsv | wc -l) -le 30 ]'
ck "unreadable cpu5 freq recorded as null (not 0)" 'grep -qP "\tc1\trun\t5\tnull$" $T/freq.tsv && ! grep -qP "\tc1\trun\t5\t0$" $T/freq.tsv'
ck "unreadable cpuidle recorded as null" 'grep -qP "\tc1\tpre\t5\tnull\tnull\tnull\tnull$" $T/idle.tsv'
ck "idle usage/time recorded for readable cpu" 'grep -qP "\tc1\tpre\t2\t1\tC1\t20\t9$" $T/idle.tsv'
ck "topology: related_cpus/governor recorded" 'grep -qP "^c1\t2\t0-5\twalt\t2745600\t3628800$" $T/topo.tsv'
ck "EXIT trap killed burner (registered pid)" '! kill -0 $(cat $T/bp) 2>/dev/null'
ck "EXIT trap killed sampler (registered pid)" '! kill -0 $(cat $T/sp) 2>/dev/null'
ck "guard rejects a tampered helper (hash pin)" '(echo tampered >> $T/helper.sh; export F8X_FREEZE_SHA256=$fz F8X_MEMINFO=$T/meminfo F8X_THERMAL_ROOT=$T/th F8X_BATTERY_TEMP=$T/bat F8X_PACK=rt; . $T/f8x-guard.sh; guard_init helper.sh) >/dev/null 2>&1; [ $? -eq 4 ]'
ck "no command substitution (fork) in freq_snap/idle_snap/_rd/_now_us" '! sed -n "/^_rd()/,/^# topo_snap/p" $HERE/dp01-freq.s4b.sh | grep -q "\$("'
rm -rf $T; exit $fail
