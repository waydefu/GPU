t=open('harness.tmpl.c').read()
for name,src in [('red','src/red_f8d-original.c'),('fixed','src/fixed_f8d-parserfix.c'),('gate','src/gate_f8d-fixed.c')]:
    s=open(src).read()
    s=s.replace('#ifdef FUZZ\n  _exit(0);\n#endif','fz_reached_end(); _exit(0);')
    assert 'fz_reached_end' in s, name
    s=s.replace('static char *slurp(const char *p, size_t *n){','static char *slurp_unused_orig(const char *p, size_t *n){',1)
    open(f'gen_{name}_src.c','w').write(s)
    open(f'h_{name}.c','w').write(t.replace('"SRC"',f'"gen_{name}_src.c"'))
