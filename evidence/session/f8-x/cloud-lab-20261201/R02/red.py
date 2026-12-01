import sys,os,importlib
d=sys.argv[1]; sys.path.insert(0,d)
try: import late_mod_a
except ImportError: pass
open(os.path.join(d,"late_mod_a.py"),"w").write("X=1\n")
try:
    import late_mod_a; print("late import OK")
except ImportError: print("late import FAILED (stale dir cache)")
sys.modules.pop("late_mod_a",None)
importlib.invalidate_caches()
try:
    import late_mod_a; print("after invalidate_caches OK")
except ImportError: print("after invalidate FAILED")
os.remove(os.path.join(d,"late_mod_a.py"))
