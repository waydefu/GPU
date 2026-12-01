import os,sys,collections,struct
from elftools.elf.elffile import ELFFile
roots=sys.argv[1:]
C=collections.Counter(); ex=collections.defaultdict(list)
COMPAT={'__xstat','__lxstat','__fxstat','__fxstatat','__xstat64','__lxstat64','__fxstat64','__fxstatat64'}
for r in roots:
  for dp,dn,fn in os.walk(r):
    for f in fn:
      p=os.path.join(dp,f)
      try:
        if os.path.islink(p) or not os.path.isfile(p): continue
        with open(p,'rb') as fh:
          if fh.read(4)!=b'\x7fELF': continue
          fh.seek(0); e=ELFFile(fh)
          if e['e_type'] not in ('ET_EXEC','ET_DYN'): continue
          isexe = e['e_type']=='ET_EXEC' or any(s['p_type']=='PT_INTERP' for s in e.iter_segments()) or (e['e_type']=='ET_DYN' and not f.endswith('.so') and '.so.' not in f and os.access(p,os.X_OK))
          interp=any(s['p_type']=='PT_INTERP' for s in e.iter_segments())
          dyn=any(s['p_type']=='PT_DYNAMIC' for s in e.iter_segments())
          kind='dynamic-exe' if interp else ('shared-lib' if dyn else 'static')
          if kind=='static':
            sec=e.get_section_by_name('.go.buildinfo') or e.get_section_by_name('.gopclntab')
            if sec is not None: kind='static-go'
          comp=False
          if dyn:
            ds=e.get_section_by_name('.dynsym')
            if ds is not None:
              for s in ds.iter_symbols():
                if s['st_shndx']=='SHN_UNDEF' and s.name in COMPAT: comp=True;break
          C[kind]+=1
          if comp: C[kind+'+compat-xstat']+=1; ex[kind].append(p)
      except Exception as ex_:
        C['err']+=1
for k,v in sorted(C.items()):print(k,v)
for k,v in ex.items():print('compat examples',k,v[:5])
