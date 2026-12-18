"""2026-12-17: subdivide LARGE splats that sit in a weight-blend zone (armpit, crotch, arm against torso).
A big splat with mixed weights is moved as one piece by the blended transform -> its centre lands in the gap between
the two body parts and it shows as a blob.  Split it in two along its long axis (truncated-Gaussian moments at the centre),
each half takes the inverse-distance kNN weights of the ORIGINAL splats around its new position; repeat R rounds.
Then rerun the all-joint test (joint_all.py), tearing metric (joint_fix.py) and rest PSNR vs the original."""
import json, os, sys
sys.argv = sys.argv[:1]
from joint_fix import *
from plyfile import PlyElement
L2S = float(os.environ.get("SUB_LEN", 0.04)); WMAX = float(os.environ.get("SUB_WMAX", 0.9)); ROUNDS = int(os.environ.get("SUB_ROUNDS", 2))
LAM = math.sqrt(2 / math.pi); VF = 1 - LAM ** 2          # one-sided truncation at the mean


def knn_weights(Xq, Xref, Dref, k=8):
    P = torch.tensor(Xref); out = np.zeros((len(Xq), Dref.shape[1]))
    for s in range(0, len(Xq), 4096):
        d = torch.cdist(torch.tensor(Xq[s:s + 4096]), P); v, j = d.topk(k, largest=False)
        w = 1 / (v.numpy() + 0.005); w /= w.sum(1, keepdims=True)
        out[s:s + 4096] = np.einsum("nk,nkb->nb", w, Dref[j.numpy()])
    return out


def top4(D):
    I = np.argsort(-D, 1)[:, :4]; W = np.take_along_axis(D, I, 1); W /= W.sum(1, keepdims=True); return I, W


def subdivide(m):
    nb = len(m["names"]); X, cov, op, v = m["X"].copy(), m["cov"].copy(), m["op"].copy(), m["v"].copy()
    D0 = np.zeros((len(X), nb)); np.add.at(D0, (np.repeat(np.arange(len(X)), 4), m["I"].ravel()), m["W"].ravel())
    D = D0.copy(); Xref = m["X"]; nsplit = []
    for _ in range(ROUNDS):
        ev, evec = np.linalg.eigh(cov); L = 2 * np.sqrt(np.maximum(ev[:, 2], 0))
        sel = np.where((L > L2S) & (D.max(1) < WMAX) & (op > 0.02))[0]; nsplit.append(len(sel))
        if not len(sel): break
        n = evec[sel, :, 2]; s = np.sqrt(ev[sel, 2]); Sn = np.einsum("nij,nj->ni", cov[sel], n)
        outer = np.einsum("ni,nj->nij", Sn, Sn) / (s ** 2)[:, None, None]
        cv = cov[sel] + outer * (VF - 1); o = np.clip(op[sel] * 0.5 / math.sqrt(VF), 1e-4, 0.995)
        mA = X[sel] + Sn / s[:, None] * LAM; mB = X[sel] - Sn / s[:, None] * LAM
        dA = knn_weights(mA, Xref, D0); dB = knn_weights(mB, Xref, D0)
        X[sel], cov[sel], op[sel], D[sel] = mA, cv, o, dA
        X = np.r_[X, mB]; cov = np.r_[cov, cv]; op = np.r_[op, o]; D = np.r_[D, dB]; v = np.r_[v, v[sel]]
    I, W = top4(D); v = v.copy(); v["opacity"] = np.log(op / (1 - op)).astype(np.float32)
    out = dict(m); out.update(X=X, cov=cov, op=op, v=v, I=I, W=W); return out, nsplit


def evaluate(mm, segs, label):
    nm, par = mm["names"], mm["par"]; I, W = mm["I"], mm["W"]
    G0 = np.tile(np.eye(4), (len(nm), 1, 1)); rest = prot(segs, G0, mm["X"], mm["cov"]) > 0.02
    pairs = neighbour_pairs(mm["X"], mm["op"] > 0.3); d0 = np.linalg.norm(mm["X"][pairs[:, 0]] - mm["X"][pairs[:, 1]], axis=1)
    res = {}
    for b, tag, G, sub in tests(mm):
        grp = list(sub) + [par[b]]; w = sum(np.where(I == g, W, 0).sum(1) for g in grp)
        sel = (mm["op"] > 0.3) & (w >= 0.5) & (np.linalg.norm(mm["X"] - mm["heads"][b], axis=1) < 0.25)
        near = np.linalg.norm(mm["X"][pairs[:, 0]] - mm["heads"][b], axis=1) < 0.25
        Xp, covp = deform(mm, G, "lbs"); fl = sel & (prot(segs, G, Xp, covp) > 0.02) & ~rest
        tear = near & (np.linalg.norm(Xp[pairs[:, 0]] - Xp[pairs[:, 1]], axis=1) - d0 > 0.03)
        r = res.setdefault(nm[b], dict(new=0, tear=0)); r["new"] += int(fl.sum()); r["tear"] += int(tear.sum())
    t = (sum(r["new"] for r in res.values()), sum(r["tear"] for r in res.values()))
    print(label, "total new/tear", t, {CN[k]: (r["new"], r["tear"]) for k, r in res.items() if r["new"] or r["tear"] > 50}, flush=True)
    return res, t


if __name__ == "__main__":
    m = load(SRC["clamp"]); segs = segments(m)
    ms, ns = subdivide(m); print("split per round", ns, "splats", len(m["X"]), "->", len(ms["X"]))
    write_posed(ms, ms["X"], ms["cov"], f"{OUT}/rest_sub.ply"); write_posed(m, m["X"], m["cov"], f"{OUT}/rest_orig_clamp.ply")
    rb, tb = evaluate(m, segs, "base"); rs, ts = evaluate(ms, segs, "sub")
    # rest PSNR sub vs original, 8 views
    up, lat, fwd = frame(m); nm = m["names"]; c = m["heads"][nm.index("Spine1")]; ps = []
    for i in range(8):
        a = 2 * math.pi * i / 8; ax = math.cos(a) * fwd + math.sin(a) * lat
        A = np.asarray(render(f"{OUT}/rest_orig_clamp.ply", c + 2.6 * ax, c, up, size=800, f=900)).astype(float)
        B = np.asarray(render(f"{OUT}/rest_sub.ply", c + 2.6 * ax, c, up, size=800, f=900)).astype(float)
        ps.append(round(10 * math.log10(255 ** 2 / max(((A - B) ** 2).mean(), 1e-9)), 1))
    print("rest PSNR sub vs orig", ps, "mean", round(float(np.mean(ps)), 2))
    json.dump(dict(params=dict(len=L2S, wmax=WMAX, rounds=ROUNDS), nsplit=ns, n=[len(m["X"]), len(ms["X"])],
                   base=dict(res=rb, tot=tb), sub=dict(res=rs, tot=ts), rest_psnr=ps),
              open(f"{OUT}/joint_sub_{int(L2S*100)}cm_{ROUNDS}r.json", "w"), ensure_ascii=False, indent=1)
