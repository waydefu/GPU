import resource,subprocess,sys,time
t=time.time(); subprocess.run(sys.argv[2:],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); 
print(sys.argv[1],"wall=%.1fs"%(time.time()-t),"maxRSS_children=%d MB"%(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024))
