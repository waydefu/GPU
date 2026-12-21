#!/bin/bash
W=/data/data/com.termux/files/home/f8-ptrace-gpu; R=$W/run-01; cd $W
therm() { for z in /sys/class/thermal/thermal_zone*/; do t=$(cat $z/type); case $t in *trip*) continue;; esac; cat $z/temp; done 2>/dev/null | sort -n | tail -1; }
for r in 1 2 3 4 5; do
  for c in A B C; do
    L=$c$r; echo "$L start $(date +%T) therm_before=$(therm)" >> $R/chain.log
    case $c in
      A) printf '#!/data/data/com.termux/files/usr/bin/bash\nexport LABEL=%s\nexec %s/native-one.sh\n' $L $W > $W/native-$L.sh; chmod +x $W/native-$L.sh
         termux-bg-run --rc-file $R/$L.rc --timeout 120 $W/native-$L.sh > $R/$L.bgrun 2>&1 ;;
      B) DISPLAY= ./vk_tax_bionic $L 3000 > $R/$L.out 2>&1; echo $? > $R/$L.rc ;;
      C) DISPLAY= /usr/local/bin/f8-gpu ./vk_tax_glibc $L 3000 > $R/$L.out 2>&1; echo $? > $R/$L.rc ;;
    esac
    echo "$L end $(date +%T) rc=$(cat $R/$L.rc 2>/dev/null) therm_after=$(therm)" >> $R/chain.log
  done
done
echo ALLDONE >> $R/chain.log
