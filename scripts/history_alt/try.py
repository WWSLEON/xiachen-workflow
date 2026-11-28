import sys;sys.path.insert(0,'/workspace/leon/_task_work/alt');import lib
# stdin: orig|candidate
for ln in sys.stdin:
    ln=ln.strip()
    if not ln: continue
    o,c=ln.split('|')
    ms,d=lib.maxsim(c)
    print(f"{c} | so={lib.sim(c,o):.2f} max={ms:.2f}({d['text'] if d else ''}) tail={lib.tail(c)} oov={lib.oov(c)} toks={'/'.join(lib.toks(c))}")
