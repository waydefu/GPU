# usage: cnt.sh <indexfile> [extra git -c]
N=/tmp/r01-n1; r(){ setpriv --reuid=1000 --regid=1000 --clear-groups env HOME=$N/h GIT_OPTIONAL_LOCKS=0 "$@"; }
cp $1 $N/repo/.git/index; shift
r strace -f -c -e trace=openat -o $N/st.txt git "$@" -C $N/repo status --short >/dev/null 2>&1
awk '/openat/{print $4}' $N/st.txt
