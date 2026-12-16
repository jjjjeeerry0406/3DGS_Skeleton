"""Leg-lift artifact analysis: which splats mix bones that move apart when a leg lifts."""
import struct, sys, numpy as np
def read_skin(p):
    b = open(p, "rb").read(); o = 4
    ver, n, nb = struct.unpack_from("<iii", b, o); o += 12
    names, parents, heads = [], [], []
    for _ in range(nb):
        L, = struct.unpack_from("<H", b, o); o += 2
        names.append(b[o:o+L].decode()); o += L
        p_, = struct.unpack_from("<i", b, o); o += 4; parents.append(p_)
        heads.append(struct.unpack_from("<fff", b, o)); o += 12
    world = np.frombuffer(b, "<f4", n*3, o).reshape(n, 3); o += n*12
    idx = np.frombuffer(b, np.uint8, n*4, o).reshape(n, 4); o += n*4
    wts = np.frombuffer(b, "<f4", n*4, o).reshape(n, 4)
    return [s.split(":")[-1] for s in names], np.array(parents), np.array(heads), world, idx, wts
def read_ply(p):
    f = open(p, "rb"); props = []; n = 0
    while True:
        l = f.readline().decode().strip()
        if l.startswith("element vertex"): n = int(l.split()[-1])
        elif l.startswith("property"): props.append(l.split()[-1])
        elif l == "end_header": break
    a = np.frombuffer(f.read(n*4*len(props)), "<f4").reshape(n, len(props))
    return {k: a[:, i] for i, k in enumerate(props)}
if __name__ == "__main__":
    D = sys.argv[1]
    names, par, heads, X, idx, w = read_skin(D + "/gs_skin.bin")
    ply = read_ply(D + "/gs_rest.ply")
    scale = np.exp(np.stack([ply["scale_%d" % i] for i in range(3)], 1)); smax = scale.max(1)
    N = len(X); B = len(names)
    print("splats", N, "bones", B, "heights", X[:, 2].min(), X[:, 2].max())
    def chain(b):
        c = set(); 
        while b >= 0: c.add(b); b = par[b]
        return c
    adj = lambda a, b: a == b or par[a] == b or par[b] == a
    leg = {n for n in names if "Leg" in n or "Foot" in n or "Toe" in n}
    side = lambda n: "L" if n.startswith("Left") else ("R" if n.startswith("Right") else "C")
    # 1) weight spread: significant (>0.05) bones per splat that are not adjacent to the dominant bone
    sig = w > 0.05
    bad_cross, bad_nonadj = [], []
    for i in range(N):
        bs = [int(idx[i, k]) for k in range(4) if sig[i, k]]
        if len(bs) < 2: continue
        d = bs[0]
        for b in bs[1:]:
            if not adj(d, b):
                bad_nonadj.append(i)
                if side(names[d]) != side(names[b]) and side(names[d]) != "C" and side(names[b]) != "C":
                    bad_cross.append(i)
                break
    bad_nonadj = np.array(bad_nonadj, int); bad_cross = np.array(sorted(set(bad_cross)), int)
    print(f"splats mixing non-adjacent bones (w>0.05): {len(bad_nonadj)} ({100*len(bad_nonadj)/N:.1f}%), across L/R: {len(bad_cross)}")
    from collections import Counter
    c = Counter()
    for i in bad_nonadj:
        bs = sorted({names[int(idx[i, k])] for k in range(4) if sig[i, k]})
        c[" + ".join(bs)] += 1
    for k, v in c.most_common(12): print(f"  {v:5d}  {k}")
    # 2) big splats around legs
    dom = idx[:, 0]
    for nm in ("Hips", "LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg"):
        m = dom == names.index(nm)
        print(f"{nm:11s} dominant {m.sum():5d}  max-scale p50 {np.median(smax[m])*100:.2f} cm  p99 {np.percentile(smax[m],99)*100:.2f} cm  >5cm {np.sum(smax[m]>0.05)}")
    np.save(D + "/../bad_nonadj.npy", bad_nonadj)
    