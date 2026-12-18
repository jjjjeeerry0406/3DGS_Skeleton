"""2026-12-17: per-splat visibility at rest: total blending weight (pixels) over 96 views on a sphere (gradient of the
rendered red channel w.r.t. each splat's DC colour = its blending weight summed over pixels).  Splats with ~0 contribution are interior / hidden."""
import sys
sys.argv = sys.argv[:1]
from joint_sim import *
m = load(SRC["clamp"]); ply = f"{OUT}/tmp_rest_plain.ply"; write_posed(m, m["X"], m["cov"], ply)
g = GaussianModel(3); g.load_ply(ply); g.active_sh_degree = 3
with torch.no_grad(): g._features_dc.zero_(); g._features_rest.zero_()   # colour 0.5 everywhere, no clamp
g._features_dc.requires_grad_(True)
nm = m["names"]; H = m["heads"]; c = (H[nm.index("Head")] + H[nm.index("LeftFoot")] + H[nm.index("RightFoot")]) / 3
up = H[nm.index("Head")] - H[nm.index("Hips")]; up /= np.linalg.norm(up)
n = len(m["X"]); vis = torch.zeros(n, device="cuda"); size, f = 900, 750
N = 96; k = np.arange(N) + 0.5; phi = np.arccos(1 - 2 * k / N); th = np.pi * (1 + 5 ** 0.5) * k
a = np.cross(up, [1, 0, 0]); a /= np.linalg.norm(a); bv = np.cross(up, a)
for i in range(N):
    dvec = np.cos(phi[i]) * up + np.sin(phi[i]) * (np.cos(th[i]) * a + np.sin(th[i]) * bv)
    eye = c + 2.4 * dvec; fwd = c - eye; fwd /= np.linalg.norm(fwd)
    upv = up if abs(fwd @ up) < 0.95 else a
    right = np.cross(fwd, upv); right /= np.linalg.norm(right); down = np.cross(fwd, right)
    R = np.stack([right, down, fwd]); t = -R @ eye; fov = focal2fov(f, size)
    wv = torch.tensor(getWorld2View2(R.T, t)).transpose(0, 1).cuda()
    pr = getProjectionMatrix(znear=0.01, zfar=100, fovX=fov, fovY=fov).transpose(0, 1).cuda()
    cam = MiniCam(size, size, fov, fov, 0.01, 100, wv, wv.unsqueeze(0).bmm(pr.unsqueeze(0)).squeeze(0))
    g._features_dc.grad = None
    img = render_fastgs(cam, g, pipe, torch.zeros(3, device="cuda"), 0.7)["render"]
    img[0].sum().backward(); vis += g._features_dc.grad[:, 0, 0] / 0.28209479
vis = vis.cpu().numpy(); np.save(f"{OUT}/rest_visibility.npy", vis)
ok = m["op"] > 0.3
for th_ in (0.5, 2, 10):
    print(f"contribution < {th_} px: {(vis < th_).sum()} splats ({(vis < th_).mean()*100:.1f}%), opaque {(ok & (vis < th_)).sum()}")
