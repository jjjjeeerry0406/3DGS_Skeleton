import sys, numpy as np
sys.argv = sys.argv[:1]
import joint_split as JS
from joint_sim import *
from joint_split_views import flags
m = JS.ms; G, segs, legb = pose(m); Xp, covp = deform(m, G, "lbs"); fl = flags(m, Xp, covp, G, segs, legb)
fo = flags(JS.m0, *deform(JS.m0, G, "lbs"), G, segs, legb)
nm = m["names"]; src = m["src"]
from collections import Counter
print("flagged split:", int(fl.sum()), "orig:", int(fo.sum()))
print("by source joint:", {(nm[k] if k >= 0 else "unsplit"): v for k, v in Counter(src[fl]).most_common()})
