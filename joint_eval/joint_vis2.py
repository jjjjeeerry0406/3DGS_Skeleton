"""2026-12-17: visibility of the still-protruding splats, and variant 'drop hidden': remove splats whose rest visibility
is below T px (opacity -> 0), re-run the all-joint test, plus rest-pose PSNR vs original over 8 views."""
import sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
vis = np.load(f"{OUT}/rest_visibility.npy")
m = load(SRC["clamp"]); nm, par = m["names"], m["par"]; segs = segments(m); I, W0 = m["I"], m["W"]
G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, m["X"], m["cov"]) > 0.02
FL = np.zeros(len(I), bool); tot = {}
for T in (0, 2, 10, 30):
    keep = vis >= T if T else np.ones(len(I), bool); s = 0
    for b, tag, G, sub in tests(m):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W0, 0).sum(1) for g in grp)
        sel = (m["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(m["X"] - m["heads"][b], axis=1) < 0.25)
        Xp, covp = deform(m, G, "lbs"); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        if T == 0: FL |= fl
        s += int((fl & keep).sum())
    tot[T] = (s, int((~keep).sum()))
print("protruding (sum over all tests) / removed splats:", tot)
print("visibility of protruding splats: median %.1f px (body %.1f); <2px %d, <10px %d, <30px %d of %d" % (
    np.median(vis[FL]), np.median(vis), (vis[FL] < 2).sum(), (vis[FL] < 10).sum(), (vis[FL] < 30).sum(), FL.sum()))
