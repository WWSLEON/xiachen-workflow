import sys;from common import *
import difflib
src=sys.argv[1]
for c in sys.argv[2:]:
    s=difflib.SequenceMatcher(None,norm(c),norm(src)).ratio()
    b=best(c)
    print(f"{c} | vsSrc {s:.2f} | max {b[0]:.2f} {b[1]} | oov {oov(c)} | rhyme {rhyme_ok(c)} {fin(endch(c))} | toks {jieba.lcut(c)}")
