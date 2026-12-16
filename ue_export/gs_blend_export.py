"""
Export a Make-It-Animatable (MIA) 3DGS rig (.blend) into files Unreal can import.

Run by the GaussianSplatting editor plugin when a .blend is imported:
  blender.exe -b <file.blend> --factory-startup --python gs_blend_export.py -- --out <dir> [--rest-ply p] [--source-ply p]
                [--keep-actions 1]

Outputs in <dir>:
  gs_rest.ply   3DGS splats in the rest (bind) pose. Axes are chosen so the plugin's PLY
                importer places the splats where Unreal's FBX importer places the skeleton.
  rig.fbx       Armature (+ a small skinned bone proxy mesh) with the rest-pose action only
                (every action in the file with --keep-actions 1). Animations are added later
                with gs_anim_import.py.
  rig_capture.blend  The armature alone, rest = captured pose; gs_anim_import.py adds actions to it.
  rest_mia.json Bone matrices of MIA's T-pose rest (world), the retarget reference.
  gs_skin.bin   Per-splat bone indices/weights, splat rest positions and joint positions
                in Blender world space (used by Unreal to align splats with the skeleton).
  manifest.json Summary (counts, actions, fit errors) read by the importer.

The splats come from MIA's rest_lbs.ply (same order as the .blend's point mesh, already
un-posed to the bind pose); higher-order SH is copied from the original 3DGS PLY when a
file with the same splat order is found next to the .blend.
"""
import bpy, bmesh, sys, os, json, struct, glob, math
import time
import numpy as np
from mathutils import Matrix, Vector


def log(*a):
    print("[gs_blend_export]", *a, flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"out": None, "rest_ply": None, "source_ply": None, "pose_ply": None, "joints_glb": None, "keep_actions": "0",
           "joint_clamp": "2.0", "joint_clamp_margin": "0.02",
           "skirt_smooth": "1", "skirt_keep": "0.02", "skirt_radius": "0.06"}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip("-").replace("-", "_")
        if k in out and i + 1 < len(argv):
            out[k] = argv[i + 1]; i += 2
        else:
            i += 1
    if not out["out"]:
        raise SystemExit("missing --out")
    return out


# ---------------------------------------------------------------- PLY I/O
_PLY_TYPES = {"float": "f4", "float32": "f4", "double": "f8", "uchar": "u1", "uint8": "u1",
              "char": "i1", "int8": "i1", "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
              "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4"}


def read_ply(path):
    with open(path, "rb") as f:
        header = []
        while True:
            line = f.readline().decode("ascii", "replace").strip()
            header.append(line)
            if line == "end_header":
                break
        fmt = next(l for l in header if l.startswith("format")).split()[1]
        if fmt != "binary_little_endian":
            raise RuntimeError(f"{path}: only binary_little_endian PLY is supported ({fmt})")
        count, props, in_vertex = 0, [], False
        for l in header:
            p = l.split()
            if p[:1] == ["element"]:
                in_vertex = p[1] == "vertex"
                if in_vertex:
                    count = int(p[2])
            elif p[:1] == ["property"] and in_vertex:
                if p[1] == "list":
                    raise RuntimeError(f"{path}: list properties are not supported")
                props.append((p[2], "<" + _PLY_TYPES[p[1]]))
        data = np.frombuffer(f.read(np.dtype(props).itemsize * count), dtype=np.dtype(props), count=count)
    return data


def write_ply(path, cols):
    names = list(cols.keys())
    n = len(cols[names[0]])
    arr = np.empty(n, dtype=[(k, "<f4") for k in names])
    for k in names:
        arr[k] = cols[k]
    with open(path, "wb") as f:
        f.write(("ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % n).encode())
        for k in names:
            f.write(("property float %s\n" % k).encode())
        f.write(b"end_header\n")
        f.write(arr.tobytes())


# ---------------------------------------------------------------- math helpers
def quat_from_matrix(m):
    """Unit quaternion (w, x, y, z) of a proper rotation matrix (column-vector convention)."""
    q = Matrix([list(r) for r in m]).to_quaternion()
    return np.array([q.w, q.x, q.y, q.z])


def quat_mul(a, b):
    """Hamilton product a*b for (w,x,y,z) arrays; b may be (N,4)."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    return np.stack([aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw], 1)


def quat_mul_n(a, b):
    """Row-wise Hamilton product of (N,4) (w,x,y,z) arrays."""
    aw, ax, ay, az = a.T
    bw, bx, by, bz = b.T
    return np.stack([aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw], 1)


def fit_affine(src, dst):
    X = np.hstack([src, np.ones((len(src), 1))])
    A, _, _, _ = np.linalg.lstsq(X, dst, rcond=None)
    err = np.linalg.norm(X @ A - dst, axis=1)
    return A[:3].T, A[3], err


# Blender world (right-handed, Z up) -> PLY frame the plugin reads as
# UE = (ply.z, ply.x, -ply.y) * 100  ==  (x, -y, z) * 100, which is where Unreal's FBX
# importer puts Blender's armature. Proper rotation (det +1).
BLENDER_TO_PLY = np.array([[0.0, -1.0, 0.0],
                           [0.0, 0.0, -1.0],
                           [1.0, 0.0, 0.0]])


# ---------------------------------------------------------------- scene lookup
def find_rig():
    arm = None
    pts = None
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.vertex_groups:
            continue
        mods = [m for m in o.modifiers if m.type == "ARMATURE" and m.object]
        if not mods:
            continue
        # MIA: 'mesh' is the face-less point cloud (one vertex per splat); 'gs' is the KIRI quad mesh
        if len(o.data.polygons) == 0 and (pts is None or len(o.data.vertices) > len(pts.data.vertices)):
            pts, arm = o, mods[0].object
    if pts is None:
        raise SystemExit("no face-less point mesh with an Armature modifier found (not a MIA 3DGS rig?)")
    return arm, pts


def find_rest_ply(blend_dir, n):
    for c in [os.path.join(blend_dir, "rest_lbs.ply")] + glob.glob(os.path.join(blend_dir, "*.ply")):
        if os.path.isfile(c):
            try:
                d = read_ply(c)
            except Exception:
                continue
            if len(d) == n and "rot_0" in d.dtype.names:
                return c, d
    return None, None


def find_source_ply(blend_dir, rest):
    dirs = [blend_dir, os.path.dirname(blend_dir), os.path.dirname(os.path.dirname(blend_dir))]
    # results_<id>/rig_3dgs/x.blend with the trained splats in results_<id>/3dgs/
    dirs.insert(1, os.path.join(os.path.dirname(blend_dir), "3dgs"))
    stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
    cands = []
    for d in dirs:
        cands += [os.path.join(d, stem + ".ply")] + sorted(glob.glob(os.path.join(d, "*.ply")))
    seen = set()
    for c in cands:
        if c in seen or not os.path.isfile(c):
            continue
        seen.add(c)
        try:
            d = read_ply(c)
        except Exception:
            continue
        if len(d) != len(rest) or "f_rest_0" not in d.dtype.names:
            continue
        # MIA round-trips opacity through a sigmoid in float32 (very opaque splats come back as large
        # values or inf): compare in sigmoid space
        sig = lambda o: 1.0 / (1.0 + np.exp(-np.clip(np.asarray(o, np.float64), -60, 60)))  # noqa: E731
        if all(np.allclose(d["f_dc_%d" % k], rest["f_dc_%d" % k], atol=1e-4) for k in range(3)) and \
                np.allclose(sig(d["opacity"]), sig(rest["opacity"]), atol=1e-3):
            return c, d
    return None, None


# ---------------------------------------------------------------- export steps
def align_rest(pts, rest):
    """Bind-pose splat positions in Blender world and the affine MIA-normalized -> world."""
    n = len(pts.data.vertices)
    co = np.empty(n * 3, np.float32)
    pts.data.vertices.foreach_get("co", co)
    mw = np.array(pts.matrix_world)
    world = co.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    src = np.stack([rest["x"], rest["y"], rest["z"]], 1).astype(np.float64)
    A, t, err = fit_affine(src, world)
    extent = float(np.linalg.norm(world.max(0) - world.min(0)))
    s = abs(np.linalg.det(A)) ** (1.0 / 3.0)
    U, _, Vt = np.linalg.svd(A / s)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        raise SystemExit("rest_lbs.ply -> Blender world contains a reflection; unsupported")
    log(f"rest_lbs -> world fit: max {err.max():.2e} m, mean {err.mean():.2e} m, scale {s:.4f}, extent {extent:.3f} m")
    if err.max() > 1e-2 * extent:
        raise SystemExit("rest_lbs.ply does not match the .blend point mesh (different order or pose)")
    return {"world": world, "A": A, "t": t, "s": s, "R": R, "err": float(err.max())}


def ply_quats(d):
    q = np.stack([d["rot_0"], d["rot_1"], d["rot_2"], d["rot_3"]], 1).astype(np.float64)
    return q / np.linalg.norm(q, axis=1, keepdims=True)


PBR_FIELDS = ("albedo_r", "albedo_g", "albedo_b", "roughness", "metallic", "nx", "ny", "nz")


# ---------------------------------------------------------------- joint clamp
# A long splat lying along the thigh that reaches past the knee is invisible standing up, but once the
# knee bends the part past the joint follows the thigh and sticks out of the leg as a spike (no weight
# blend can bend a single Gaussian). Splats on limb bones are shortened along the bone axis so their
# k-sigma extent stays within [head - margin, child head + margin]; centre, colour, opacity unchanged.
LIMB = ("UpLeg", "Leg", "Foot", "Arm", "ForeArm")


def jc_quat_to_mat(q):            # (n,4) w,x,y,z -> (n,3,3)
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q.T
    return np.stack([np.stack([1 - 2*(y*y + z*z), 2*(x*y - w*z), 2*(x*z + w*y)], -1),
                     np.stack([2*(x*y + w*z), 1 - 2*(x*x + z*z), 2*(y*z - w*x)], -1),
                     np.stack([2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)], -1)], 1)


def jc_mat_to_quat(m):            # (n,3,3) -> (n,4) w,x,y,z
    n = len(m); q = np.zeros((n, 4))
    t = m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]
    c0 = t > 0
    s = np.sqrt(np.maximum(t[c0] + 1, 1e-12)) * 2
    q[c0] = np.stack([0.25 * s, (m[c0, 2, 1] - m[c0, 1, 2]) / s, (m[c0, 0, 2] - m[c0, 2, 0]) / s, (m[c0, 1, 0] - m[c0, 0, 1]) / s], 1)
    for i, (a, b, c) in enumerate(((0, 1, 2), (1, 2, 0), (2, 0, 1))):
        sel = ~c0 & (np.argmax(np.stack([m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]], 1), 1) == i)
        if not sel.any():
            continue
        mm = m[sel]
        s = np.sqrt(np.maximum(1 + mm[:, a, a] - mm[:, b, b] - mm[:, c, c], 1e-12)) * 2
        v = np.zeros((sel.sum(), 4))
        v[:, 0] = (mm[:, c, b] - mm[:, b, c]) / s
        v[:, 1 + a] = 0.25 * s
        v[:, 1 + b] = (mm[:, b, a] + mm[:, a, b]) / s
        v[:, 1 + c] = (mm[:, c, a] + mm[:, a, c]) / s
        q[sel] = v
    return q


def clamp_joint_splats(pos, log_scale, quat, bone_idx, bone_names, parents, heads, k=2.5, margin=0.01, min_ratio=0.05):
    """pos/heads in the same space (m). log_scale (n,3), quat (n,4 w,x,y,z) are modified copies returned.
    bone_idx: dominant bone per splat. Returns (log_scale, quat, n_changed, per-bone counts)."""
    names = [b.split(":")[-1] for b in bone_names]
    child = {}
    for c, p in enumerate(parents):
        if p >= 0:
            child.setdefault(p, []).append(c)
    R = jc_quat_to_mat(quat.astype(np.float64))
    S = np.exp(log_scale.astype(np.float64))
    cov = R @ (S[:, :, None] ** 2 * np.transpose(R, (0, 2, 1)))         # R diag(s^2) R^T
    changed = np.zeros(len(pos), bool); counts = {}
    for b, nm in enumerate(names):
        if not nm.endswith(LIMB) or len(child.get(b, [])) != 1:
            continue
        h0, h1 = np.asarray(heads[b], float), np.asarray(heads[child[b][0]], float)
        L = np.linalg.norm(h1 - h0); d = (h1 - h0) / L
        sel = np.where(bone_idx == b)[0]
        if len(sel) == 0:
            continue
        t = (pos[sel] - h0) @ d
        var = np.einsum("i,nij,j->n", d, cov[sel], d)
        e = k * np.sqrt(var)
        allowed = np.minimum(np.maximum(t, 0) + margin, np.maximum(L - t, 0) + margin)
        allowed = np.maximum(allowed, min_ratio * e)
        f = np.minimum(1.0, allowed / np.maximum(e, 1e-9))
        m = f < 0.999
        if not m.any():
            continue
        ii = sel[m]; ff = f[m]
        P = np.eye(3)[None] + (ff - 1)[:, None, None] * np.outer(d, d)[None]   # scale along d by f
        cov[ii] = P @ cov[ii] @ P
        changed[ii] = True; counts[nm] = int(m.sum())
    idx = np.where(changed)[0]
    if len(idx):
        ev, evec = np.linalg.eigh(cov[idx])
        evec = np.where(np.linalg.det(evec)[:, None, None] < 0, evec * np.array([1, 1, -1]), evec)
        log_scale = log_scale.copy(); quat = quat.copy()
        log_scale[idx] = 0.5 * np.log(np.maximum(ev, 1e-20))
        quat[idx] = jc_mat_to_quat(evec)
    return log_scale, quat, int(changed.sum()), counts


# ---------------------------------------------------------------- skirt / hem anti-tearing weights
# A long skirt or kimono hem takes its weights from the nearest leg bone, so the cloth between the legs is
# split hard into left / right (and thigh / hips) and tears open when the legs move apart. The splats that
# tear in a few test leg poses (and their neighbours, R) get new weights from a screened Laplace solve on
# the k-nearest-neighbour graph: they blend smoothly between the surrounding anchors (waist, legs, feet);
# `keep` pulls a little toward the original weights so the cloth still follows the legs. Splats that do not
# tear (trousers, bare legs) keep their weights.

SKIRT_TEST_POSES = {"stride": {"LeftUpLeg": ("x", -45), "RightUpLeg": ("x", 35), "LeftLeg": ("x", 25)},
              "kick": {"LeftUpLeg": ("x", -95), "LeftLeg": ("x", 40)},
              "split": {"LeftUpLeg": ("y", 35), "RightUpLeg": ("y", -35)}}
SKIRT_LEG_BONES = ("LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase")

def skirt_rot(axis, deg):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]

def skirt_lbs(X, idx, w, names, parents, heads, pose):
    G = []
    for b in range(len(names)):
        T = np.eye(4)
        if names[b] in pose:
            R = skirt_rot(*pose[names[b]]); T[:3, :3] = R; T[:3, 3] = heads[b] - R @ heads[b]
        G.append(T if parents[b] < 0 else G[parents[b]] @ T)
    G = np.array(G); Ph = np.c_[X, np.ones(len(X))]; P = np.zeros_like(X)
    for k in range(idx.shape[1]):
        P += w[:, k:k + 1] * np.einsum("nij,nj->ni", G[idx[:, k]][:, :3, :], Ph)
    return P

def skirt_knn(X, k=8, cell=None, chunk=None):
    """Exact-ish kNN with a uniform grid (search 3x3x3 cells; cell >= typical k-th neighbour distance)."""
    n = len(X)
    if cell is None:
        ext = np.ptp(X, 0); cell = max(float(np.cbrt(np.prod(np.maximum(ext, 1e-3)) / n * (k + 1) * 2)), 1e-3)
    ci = np.floor((X - X.min(0)) / cell).astype(np.int64); dims = ci.max(0) + 3; ci += 1
    key = (ci[:, 0] * dims[1] + ci[:, 1]) * dims[2] + ci[:, 2]
    order = np.argsort(key, kind="stable"); ks = key[order]
    ukey, start, cnt = np.unique(ks, return_index=True, return_counts=True)
    M = int(cnt.max())
    if chunk is None:
        chunk = max(64, int(1.5e7 // (27 * M)))     # bound the candidate matrix (~0.4 GB)
    offs = np.array([(a * dims[1] + b) * dims[2] + c for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)])
    nb = np.zeros((n, k), np.int64); nd = np.zeros((n, k))
    ar = np.arange(M)
    for s in range(0, n, chunk):
        q = np.arange(s, min(n, s + chunk))
        cand_keys = key[q][:, None] + offs[None, :]                     # (c,27)
        pos = np.searchsorted(ukey, cand_keys); pos = np.clip(pos, 0, len(ukey) - 1)
        hit = ukey[pos] == cand_keys
        st = np.where(hit, start[pos], 0); ct = np.where(hit, cnt[pos], 0)
        sl = st[:, :, None] + ar[None, None, :]                          # (c,27,M)
        valid = ar[None, None, :] < ct[:, :, None]
        cand = order[np.where(valid, sl, 0)].reshape(len(q), -1); valid = valid.reshape(len(q), -1)
        d2 = ((X[cand] - X[q][:, None, :]) ** 2).sum(-1)
        d2[~valid] = np.inf; d2[cand == q[:, None]] = np.inf
        kk = min(k, d2.shape[1] - 1)
        part = np.argpartition(d2, kk, 1)[:, :k]
        pd = np.take_along_axis(d2, part, 1); o = np.argsort(pd, 1)
        nb[q] = np.take_along_axis(cand, np.take_along_axis(part, o, 1), 1); nd[q] = np.sqrt(np.take_along_axis(pd, o, 1))
    nd[~np.isfinite(nd)] = cell * 2
    return nb, nd

def skirt_dilate(X, seed, R):
    """Mask of points within ~R of any seed point (grid: cell=R/2, Chebyshev 2 cells, then exact check)."""
    if not seed.any(): return seed.copy()
    cell = R / 2.0; lo = X.min(0)
    ci = np.floor((X - lo) / cell).astype(np.int64)
    dims = ci.max(0) + 5; ci += 2
    key = lambda c: (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
    occ = np.unique(key(ci[seed]))
    out = np.zeros(len(X), bool)
    for a in range(-2, 3):
        for b in range(-2, 3):
            for c in range(-2, 3):
                out |= np.isin(key(ci + np.array([a, b, c])), occ)
    return out

def skirt_cg(matvec, b, diag, iters=400, tol=1e-6):
    x = np.zeros_like(b); r = b - matvec(x); z = r / diag[:, None]; p = z.copy()
    rz = (r * z).sum(0); b2 = np.maximum((b * b).sum(0), 1e-20)
    for _ in range(iters):
        Ap = matvec(p); a = rz / np.maximum((p * Ap).sum(0), 1e-30)
        x += a * p; r -= a * Ap
        if np.all((r * r).sum(0) / b2 < tol * tol): break
        z = r / diag[:, None]; rz2 = (r * z).sum(0); p = z + (rz2 / np.maximum(rz, 1e-30)) * p; rz = rz2
    return x

def skirt_harmonic_weights(X, idx, w, names, parents, heads, R=0.06, thr=1.4, rounds=3, keep=0.02, k=8,
                           min_move=0.01, log=print):
    """X (n,3) rest positions (metres), idx/w (n,K) top-K skin weights, heads (B,3). Returns idx, w, info."""
    n, B = len(X), len(names); K = idx.shape[1]; bi = {nm: i for i, nm in enumerate(names)}
    if not all(b in bi for b in ("LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg")):
        return idx, w, {"free": 0}
    pose_ok = {p: {b: v for b, v in d.items() if b in bi} for p, d in SKIRT_TEST_POSES.items()}
    legids = [bi[b] for b in SKIRT_LEG_BONES if b in bi]
    W0 = np.zeros((n, B)); np.add.at(W0, (np.repeat(np.arange(n), K), idx.ravel().astype(np.int64)), w.ravel())
    legw = W0[:, legids].sum(1)
    # work only in the region around leg-driven splats
    reg = skirt_dilate(X, legw > 0.02, 2 * R); ridx = np.where(reg)[0]; Xr = X[ridx]; m = len(ridx)
    nb, nd = skirt_knn(Xr, k)
    i0 = np.repeat(np.arange(m), k); i1 = nb.ravel(); ew = 1 / np.maximum(nd.ravel(), 0.005)
    # symmetric graph Laplacian via edge lists (both directions)
    e0 = np.r_[i0, i1]; e1 = np.r_[i1, i0]; ee = np.r_[ew, ew]
    deg = np.bincount(e0, ee, m)
    d0 = np.maximum(nd.ravel(), 1e-4)
    Wr0 = W0[ridx]; W = Wr0.copy(); lw = legw[ridx]
    free = np.zeros(m, bool); torn_first = 0
    for rnd in range(rounds):
        cidx = np.argsort(-W, 1)[:, :K]; cw = np.take_along_axis(W, cidx, 1); cw /= np.maximum(cw.sum(1, keepdims=True), 1e-12)
        tear = np.zeros(m, bool)
        for p in pose_ok.values():
            P = skirt_lbs(Xr, cidx, cw, names, parents, heads, p)
            d1 = np.linalg.norm(P[i0] - P[i1], axis=1); t = (d1 > thr * d0) & (d1 - d0 > min_move)
            tear[i0[t]] = True; tear[i1[t]] = True
        if rnd == 0: torn_first = int(tear.sum())
        free |= skirt_dilate(Xr, tear, R) & (lw > 0.02)
        F = np.where(free)[0]
        if len(F) == 0: break
        W = Wr0.copy()
        pos = -np.ones(m, np.int64); pos[F] = np.arange(len(F))
        isF = free[e0] & free[e1]; fK = free[e0] & ~free[e1]
        lk = keep * deg[F]
        cols = np.where(np.abs(Wr0).sum(0) > 0)[0]
        # rhs = -L_FK W_K + keep*D*W0_F ; L_FK = -A_FK  ->  +A_FK W_K
        rhs = np.zeros((len(F), len(cols)))
        np.add.at(rhs, pos[e0[fK]], ee[fK, None] * Wr0[e1[fK]][:, cols])
        rhs += lk[:, None] * Wr0[F][:, cols]
        a0, a1, aw = pos[e0[isF]], pos[e1[isF]], ee[isF]
        diag = deg[F] + lk
        def mv(V):
            out = diag[:, None] * V
            np.subtract.at(out, a0, aw[:, None] * V[a1]); return out
        sol = skirt_cg(mv, rhs, diag)
        W[F] = 0; W[np.ix_(F, cols)] = np.clip(sol, 0, None)
    order = np.argsort(-W, 1)[:, :K]; nw = np.take_along_axis(W, order, 1); nw /= np.maximum(nw.sum(1, keepdims=True), 1e-12)
    idx2 = idx.copy(); w2 = w.copy()
    idx2[ridx] = order.astype(idx.dtype); w2[ridx] = nw.astype(w.dtype)
    info = {"skirt_region": int(m), "skirt_free": int(free.sum()), "skirt_torn_before": torn_first}
    log(f"skirt weights: {info}")
    return idx2, w2, info


def write_splats(out_dir, al, colors, world, quat_world, log_scale, source):
    """gs_rest.ply: positions/quaternions (w,x,y,z) in Blender world, log scales in MIA units."""
    n = len(world)
    pos = world @ BLENDER_TO_PLY.T
    q = quat_mul(quat_from_matrix(BLENDER_TO_PLY), quat_world)
    cols = {"x": pos[:, 0], "y": pos[:, 1], "z": pos[:, 2],
            "nx": np.zeros(n), "ny": np.zeros(n), "nz": np.zeros(n),
            "f_dc_0": colors["f_dc_0"], "f_dc_1": colors["f_dc_1"], "f_dc_2": colors["f_dc_2"]}
    sh_rest = 0
    if source is not None:
        k = 0
        while "f_rest_%d" % k in source.dtype.names:
            cols["f_rest_%d" % k] = source["f_rest_%d" % k]
            k += 1
        sh_rest = k
    pbr = source is not None and all(k in source.dtype.names for k in PBR_FIELDS)
    if pbr:
        # PBR materials (MatSpray hybrid .ply): copied as they are; normals rotated with the splats
        for k in PBR_FIELDS:
            cols[k] = source[k]
        src = np.stack([source["x"], source["y"], source["z"]], 1).astype(np.float64)
        A, t, err = fit_affine(src, world)
        U, _, Vt = np.linalg.svd(A)
        R = U @ Vt
        nrm = np.stack([source["nx"], source["ny"], source["nz"]], 1).astype(np.float64) @ R.T @ BLENDER_TO_PLY.T
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
        cols["nx"], cols["ny"], cols["nz"] = nrm[:, 0], nrm[:, 1], nrm[:, 2]
        log(f"PBR source: albedo/roughness/metallic + normals (source -> world fit max {err.max():.2e} m)")
    op = np.asarray(source["opacity"] if source is not None else colors["opacity"], np.float64)
    cols["opacity"] = np.where(np.isfinite(op), op, np.sign(op) * 20.0)   # no inf from MIA's logit
    for i in range(3):
        cols["scale_%d" % i] = log_scale[:, i] + math.log(al["s"])
    for i in range(4):
        cols["rot_%d" % i] = q[:, i]
    path = os.path.join(out_dir, "gs_rest.ply")
    write_ply(path, cols)
    sh_degree = {0: 0, 9: 1, 24: 2, 45: 3}.get(sh_rest, 0)
    log(f"wrote {path}: {n} splats, SH degree {sh_degree}{', PBR (hybrid)' if pbr else ''}")
    return sh_degree


def compute_weights(arm, pts):
    bones = list(arm.data.bones)
    bone_index = {b.name: i for i, b in enumerate(bones)}
    group_to_bone = {g.index: bone_index.get(g.name, -1) for g in pts.vertex_groups}
    n = len(pts.data.vertices)
    idx = np.zeros((n, 4), np.uint8)
    wts = np.zeros((n, 4), np.float32)
    unweighted = 0
    for v in pts.data.vertices:
        pairs = [(g.weight, group_to_bone[g.group]) for g in v.groups if g.weight > 0 and group_to_bone.get(g.group, -1) >= 0]
        if not pairs:
            unweighted += 1
            idx[v.index] = 0
            wts[v.index] = (1, 0, 0, 0)
            continue
        pairs.sort(reverse=True)
        pairs = pairs[:4]
        total = sum(w for w, _ in pairs)
        for k, (w, b) in enumerate(pairs):
            idx[v.index, k] = b
            wts[v.index, k] = w / total
    return bones, idx, wts, unweighted


def write_skin(out_dir, arm, bones, world, idx, wts):
    bone_index = {b.name: i for i, b in enumerate(bones)}
    n = len(world)
    amw = arm.matrix_world
    heads = [amw @ b.head_local for b in bones]
    path = os.path.join(out_dir, "gs_skin.bin")
    with open(path, "wb") as f:
        f.write(b"GSSK")
        f.write(struct.pack("<iii", 1, n, len(bones)))
        for b, h in zip(bones, heads):
            name = b.name.encode("utf-8")
            f.write(struct.pack("<H", len(name)))
            f.write(name)
            f.write(struct.pack("<i", bone_index[b.parent.name] if b.parent else -1))
            f.write(struct.pack("<fff", h.x, h.y, h.z))
        f.write(world.astype("<f4").tobytes())
        f.write(idx.tobytes())
        f.write(wts.astype("<f4").tobytes())
    log(f"wrote {path}: {len(bones)} bones")


def make_bone_proxy(arm):
    """Small octahedron per bone, rigidly skinned to it. Unreal needs a skinned mesh to build
    a Skeleton/SkeletalMesh; it doubles as a bone display."""
    me = bpy.data.meshes.new("GS_BoneProxy")
    ob = bpy.data.objects.new("GS_BoneProxy", me)
    bpy.context.scene.collection.objects.link(ob)
    bm = bmesh.new()
    amw = arm.matrix_world
    groups = []
    for b in arm.data.bones:
        h, t = amw @ b.head_local, amw @ b.tail_local
        axis = t - h
        length = max(axis.length, 1e-4)
        d = axis.normalized()
        side = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
        up = d.cross(side).normalized()
        r = 0.08 * length
        mid = h + d * (0.2 * length)
        vs = [bm.verts.new(h), bm.verts.new(t)] + [bm.verts.new(mid + r * (math.cos(a) * side + math.sin(a) * up))
                                                     for a in (0, math.pi / 2, math.pi, 1.5 * math.pi)]
        ring = vs[2:]
        for i in range(4):
            bm.faces.new((vs[0], ring[(i + 1) % 4], ring[i]))
            bm.faces.new((vs[1], ring[i], ring[(i + 1) % 4]))
        groups.append(len(vs))
    bm.to_mesh(me)
    bm.free()
    start = 0
    for b, count in zip(arm.data.bones, groups):
        g = ob.vertex_groups.new(name=b.name)
        g.add(list(range(start, start + count)), 1.0, "REPLACE")
        start += count
    ob.parent = arm
    ob.matrix_parent_inverse = amw.inverted()
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    return ob


CAPTURE_ACTION = "capture_pose"


def find_pose_ply(blend_dir, rest):
    """MIA's normed.ply: the input splats (captured pose) in the same normalized space and order as rest_lbs.ply."""
    for c in [os.path.join(blend_dir, "normed.ply")] + sorted(glob.glob(os.path.join(blend_dir, "*.ply"))):
        if not os.path.isfile(c) or os.path.basename(c) == "rest_lbs.ply":
            continue
        try:
            d = read_ply(c)
        except Exception:
            continue
        if len(d) == len(rest) and "f_dc_0" in d.dtype.names and np.allclose(d["f_dc_0"], rest["f_dc_0"], atol=1e-4):
            return c, d
    return None, None


def weighted_rigid(P, Q, w):
    """R, t minimizing sum w |R p + t - q|^2."""
    w = w / w.sum()
    pc = (w[:, None] * P).sum(0); qc = (w[:, None] * Q).sum(0)
    H = ((P - pc) * w[:, None]).T @ (Q - qc)
    U, _, Vt = np.linalg.svd(H)
    D = np.diag([1.0, 1.0, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, qc - R @ pc


def solve_lbs_pose(P, Q, W):
    """Per-bone rigid transforms (R_j, t_j) with q_i ~= sum_j W_ij (R_j p_i + t_j).
    1) joint linear least squares for affine bone transforms, 2) project to rotations,
    3) re-solve translations with rotations fixed."""
    n, nb = W.shape
    used = W.sum(0) > 1e-6
    Ph = np.hstack([P, np.ones((n, 1))])                      # n x 4
    X = (W[:, :, None] * Ph[:, None, :]).reshape(n, nb * 4)    # n x (nb*4)
    X = X[:, np.repeat(used, 4)]
    reg = 1e-6 * np.eye(X.shape[1])
    G = np.linalg.solve(X.T @ X + reg, X.T @ Q)                # (used*4) x 3
    T = {}
    k = 0
    for j in range(nb):
        if not used[j]:
            T[j] = (np.eye(3), np.zeros(3)); continue
        M = G[k * 4:(k + 1) * 4]                               # rows: x, y, z, 1 -> affine^T
        A = M[:3].T
        U, _, Vt = np.linalg.svd(A)
        R = U @ np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))]) @ Vt
        T[j] = (R, M[3]); k += 1
    # translations with rotations fixed: q_i - sum_j W_ij R_j p_i = sum_j W_ij t_j
    Rp = np.zeros_like(Q)
    for j in range(nb):
        Rp += W[:, j:j + 1] * (P @ T[j][0].T)
    Wu = W[:, used]
    tt = np.linalg.solve(np.kron(Wu.T @ Wu, np.eye(1)) + 1e-9 * np.eye(Wu.shape[1]), Wu.T @ (Q - Rp))
    k = 0
    for j in range(nb):
        if used[j]:
            T[j] = (T[j][0], tt[k]); k += 1
    return T


def weight_matrix(idx, wts, nb):
    W = np.zeros((len(idx), nb))
    for k in range(4):
        np.add.at(W, (np.arange(len(idx)), idx[:, k]), wts[:, k])
    return W


def capture_rest(T, tgt, quat_tgt, idx, wts):
    """Bind-pose splats that the capture pose maps EXACTLY onto the captured splats, using the
    same skinning as Unreal (linear blend of positions, sign-aligned nlerp of rotations)."""
    nb = len(T)
    W = weight_matrix(idx, wts, nb)
    Rs = np.stack([T[j][0] for j in range(nb)])                # nb x 3 x 3
    ts = np.stack([T[j][1] for j in range(nb)])
    Bl = np.einsum("nj,jab->nab", W, Rs)
    Bt = W @ ts
    det = np.linalg.det(Bl)
    ok = det > 0.2
    pos = np.linalg.solve(Bl[ok], (tgt[ok] - Bt[ok])[:, :, None])[:, :, 0]
    qb = np.stack([quat_from_matrix(Rs[j]) for j in range(nb)])  # nb x 4 (w,x,y,z)
    q0 = qb[idx[:, 0]]
    Q = np.zeros((len(idx), 4))
    for k in range(4):
        qk = qb[idx[:, k]]
        sign = np.where((qk * q0).sum(1) < 0, -1.0, 1.0)
        Q += qk * (wts[:, k] * sign)[:, None]
    Q /= np.linalg.norm(Q, axis=1, keepdims=True)
    Qc = Q * np.array([1.0, -1.0, -1.0, -1.0])
    qr = quat_mul_n(Qc, quat_tgt)
    return pos, qr, ok


def key_capture_action(arm, T):
    bones = list(arm.data.bones)
    depth = lambda b: 0 if b.parent is None else 1 + depth(b.parent)
    order = sorted(range(len(bones)), key=lambda j: depth(bones[j]))
    if arm.animation_data is None:
        arm.animation_data_create()
    act = bpy.data.actions.new(CAPTURE_ACTION)
    arm.animation_data.action = act
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    amw = arm.matrix_world
    amw_inv = amw.inverted()
    for j in order:
        R, tt = T[j]
        M = Matrix.Identity(4)
        for r in range(3):
            for c in range(3):
                M[r][c] = R[r, c]
            M[r][3] = tt[r]
        pb = arm.pose.bones[bones[j].name]
        pb.matrix = amw_inv @ M @ amw @ bones[j].matrix_local
        pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
    for f in (1, 2):
        for pb in arm.pose.bones:
            pb.keyframe_insert("location", frame=f, group=pb.name)
            pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
            pb.keyframe_insert("scale", frame=f, group=pb.name)
    # bone matrices actually keyed (world), to check against the solve
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    worst = 0.0
    for j, b in enumerate(bones):
        Mw = amw @ arm.pose.bones[b.name].matrix @ (amw @ b.matrix_local).inverted()
        Rm = np.array([[Mw[r][c] for c in range(3)] for r in range(3)])
        worst = max(worst, float(np.abs(Rm - T[j][0]).max()), float(np.abs(np.array(Mw.translation) - T[j][1]).max()))
    log(f"capture pose action keyed, max bone matrix deviation {worst:.2e}")
    return worst


def read_glb_joints(path):
    """MIA joints.glb: point cloud 'mesh' (splats, captured pose) + one sphere per joint, all in
    MIA's normalized space without node transforms. Returns (points (N,3), {joint name: center})."""
    b = open(path, "rb").read()
    jlen = struct.unpack_from("<I", b, 12)[0]
    J = json.loads(b[20:20 + jlen])
    bin_off = 20 + jlen + 8
    pts, centers = None, {}
    for node in J["nodes"]:
        if "mesh" not in node:
            continue
        acc = J["accessors"][J["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        name = node.get("name", "")
        if name == "mesh":
            bv = J["bufferViews"][acc["bufferView"]]
            off = bin_off + bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            pts = np.frombuffer(b, np.float32, acc["count"] * 3, off).reshape(-1, 3).astype(np.float64)
        elif ":" in name or name.startswith("mixamo"):
            centers[name] = (np.array(acc["min"]) + np.array(acc["max"])) / 2
    return pts, centers


def rot_between(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    v = np.cross(a, b); c = float(np.dot(a, b))
    if c < -0.999999:
        axis = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
        axis /= np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def snap_to_joints(T, bones, rest_heads, rest_tails, joints):
    """Put every joint of the capture pose on MIA's predicted joint (world) and aim each bone at
    its child joint, keeping the twist of the splat fit. Leaf toes follow their foot."""
    idx = {b.name: j for j, b in enumerate(bones)}
    T = dict(T)
    depth = lambda b: 0 if b.parent is None else 1 + depth(b.parent)
    report = {}
    for b in sorted(bones, key=depth):
        j = idx[b.name]
        if b.name not in joints:
            continue
        R = T[j][0]
        kids = [c for c in b.children if c.name in joints]
        if kids:
            c = min(kids, key=lambda c: np.linalg.norm(rest_heads[idx[c.name]] - rest_tails[j]))
            d_rest = rest_heads[idx[c.name]] - rest_heads[j]
            d_cap = joints[c.name] - joints[b.name]
            if np.linalg.norm(d_rest) > 1e-6 and np.linalg.norm(d_cap) > 1e-6:
                R = rot_between(R @ d_rest, d_cap) @ R
        elif "toe" in b.name.lower() and b.parent is not None:
            R = T[idx[b.parent.name]][0]
        old_head = T[j][0] @ rest_heads[j] + T[j][1]
        report[b.name] = float(np.linalg.norm(old_head - joints[b.name]))
        T[j] = (R, joints[b.name] - R @ rest_heads[j])
    worst = sorted(report.items(), key=lambda kv: -kv[1])[:4]
    log("joints snapped to MIA prediction; largest corrections: " + ", ".join(f"{n.split(':')[-1]} {d*100:.1f} cm" for n, d in worst))
    return T



def set_action(arm, act):
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def iter_fcurves(act):
    """F-curves of an action (legacy list or Blender 4.4+ layered channelbags)."""
    if hasattr(act, "layers") and len(act.layers):
        for layer in act.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    yield from bag.fcurves
    elif hasattr(act, "fcurves"):
        yield from act.fcurves


def bake_actions(arm):
    """World matrices of every bone at every integer frame of every action (old rest)."""
    scene = bpy.context.scene
    baked = []
    for act in list(bpy.data.actions):
        f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
        set_action(arm, act)
        frames = []
        for f in range(f0, f1 + 1):
            scene.frame_set(f)
            frames.append({pb.name: arm.matrix_world @ pb.matrix for pb in arm.pose.bones})
        baked.append((act.name, f0, frames))
    set_action(arm, None)
    return baked


def apply_pose_as_rest(arm, T):
    """Pose the armature with the capture transforms T (world, per bone) and make it the rest pose."""
    bones = list(arm.data.bones)
    depth = lambda b: 0 if b.parent is None else 1 + depth(b.parent)
    order = sorted(range(len(bones)), key=lambda j: depth(bones[j]))
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    amw = arm.matrix_world
    amw_inv = amw.inverted()
    for j in order:
        R, tt = T[j]
        M = Matrix.Identity(4)
        for r in range(3):
            for c in range(3):
                M[r][c] = R[r, c]
            M[r][3] = tt[r]
        pb = arm.pose.bones[bones[j].name]
        pb.matrix = amw_inv @ M @ amw @ bones[j].matrix_local
        pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.hide_set(False); arm.hide_viewport = False
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    worst = 0.0
    for j, b in enumerate(bones):
        Mw = amw @ b.matrix_local
        # new rest must equal T_j * old rest; compare via head position
        old_head = np.array(T[j][1]) * 0  # placeholder for symmetry
    return worst


def rekey_actions(arm, baked):
    """Re-create every action relative to the new rest pose (same world bone motion)."""
    scene = bpy.context.scene
    amw_inv = arm.matrix_world.inverted()
    bones = list(arm.data.bones)
    depth = lambda b: 0 if b.parent is None else 1 + depth(b.parent)
    order = [b.name for b in sorted(bones, key=depth)]
    for name, f0, frames in baked:
        old = bpy.data.actions.get(name)
        if old:
            bpy.data.actions.remove(old)
        act = bpy.data.actions.new(name)
        set_action(arm, act)
        rest = {b.name: b.matrix_local for b in bones}
        parent = {b.name: (b.parent.name if b.parent else None) for b in bones}
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
        curves = {}
        for k, mats in enumerate(frames):
            f = f0 + k
            pose = {bn: amw_inv @ mats[bn] for bn in order}
            for bn in order:
                pn = parent[bn]
                if pn is None:
                    basis = rest[bn].inverted() @ pose[bn]
                else:
                    basis = (rest[pn].inverted() @ rest[bn]).inverted() @ pose[pn].inverted() @ pose[bn]
                loc, rot, sca = basis.decompose()
                vals = {"location": loc, "rotation_quaternion": rot, "scale": sca}
                for path, v in vals.items():
                    for i in range(len(v)):
                        curves.setdefault((bn, path, i), []).append((f, v[i]))
        # write keys through keyframe_insert once per channel, then overwrite values in bulk
        for pb in arm.pose.bones:
            for path in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(path, frame=f0, group=pb.name)
        fcs = {}
        for fc in iter_fcurves(act):
            bn = fc.data_path.split('"')[1] if '"' in fc.data_path else None
            path = fc.data_path.rsplit(".", 1)[-1]
            fcs[(bn, path, fc.array_index)] = fc
        for key, pts_ in curves.items():
            fc = fcs.get(key)
            if fc is None:
                continue
            kp = fc.keyframe_points
            kp.clear()
            kp.add(len(pts_))
            flat = [c for pt in pts_ for c in pt]
            kp.foreach_set("co", flat)
            for kf in kp:
                kf.interpolation = "LINEAR"
            fc.update()
    set_action(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()



REST_ACTION = "0_rest_pose"


def add_rest_action(arm):
    if arm.animation_data is None:
        arm.animation_data_create()
    act = bpy.data.actions.new(REST_ACTION)
    set_action(arm, act)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    for f in (1, 2):
        for pb in arm.pose.bones:
            for path in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(path, frame=f, group=pb.name)
    set_action(arm, None)
    first = sorted(a.name for a in bpy.data.actions)[0]
    log(f"rest action '{REST_ACTION}' added; first FBX animation stack: '{[a.name for a in bpy.data.actions][0]}' (sorted first: '{first}')")


def export_fbx(out_dir, arm):
    actions = []
    for a in bpy.data.actions:
        fr = a.frame_range
        actions.append({"name": a.name, "start": int(fr[0]), "end": int(fr[1])})
    proxy = make_bone_proxy(arm)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in (arm, proxy):
        o.hide_set(False)
        o.hide_viewport = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    path = os.path.join(out_dir, "rig.fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=False, armature_nodetype="NULL", apply_unit_scale=True,
                             bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0)
    log(f"wrote {path}: actions {[a['name'] for a in actions]}")
    return actions


def save_mia_rest(out_dir, arm):
    """MIA's T-pose rest (before the captured pose becomes the rest): retarget reference."""
    data = {"armature_world": [list(r) for r in arm.matrix_world],
            "bones": {b.name: {"parent": b.parent.name if b.parent else None,
                               "matrix": [list(r) for r in (arm.matrix_world @ b.matrix_local)]}
                      for b in arm.data.bones}}
    with open(os.path.join(out_dir, "rest_mia.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)


def save_rig_blend(out_dir, arm):
    """Keep only the armature (rest = captured pose) for gs_anim_import.py."""
    for o in list(bpy.data.objects):
        if o is not arm:
            bpy.data.objects.remove(o, do_unlink=True)
    rest = bpy.data.actions.get(REST_ACTION)
    if rest is not None:
        bpy.data.actions.remove(rest)
    for a in bpy.data.actions:
        a.use_fake_user = True
    if arm.animation_data:
        set_action(arm, None)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.node_groups, bpy.data.images, bpy.data.cameras):
        for d in list(block):
            if d.users == 0:
                block.remove(d)
    path = os.path.join(out_dir, "rig_capture.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, compress=True)
    log(f"wrote {path}: armature only, {len(bpy.data.actions)} action(s)")


def main():
    args = parse_args()
    out_dir = args["out"]
    os.makedirs(out_dir, exist_ok=True)
    blend_dir = os.path.dirname(bpy.data.filepath)
    arm, pts = find_rig()
    n = len(pts.data.vertices)
    log(f"armature '{arm.name}' ({len(arm.data.bones)} bones), point mesh '{pts.name}' ({n} splats)")

    # Bind pose for every read below
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()

    if args["rest_ply"]:
        rest_path, rest = args["rest_ply"], read_ply(args["rest_ply"])
    else:
        rest_path, rest = find_rest_ply(blend_dir, n)
    if rest is None:
        raise SystemExit(f"rest_lbs.ply with {n} splats not found next to the .blend")
    if args["source_ply"]:
        src_path, source = args["source_ply"], read_ply(args["source_ply"])
    else:
        src_path, source = find_source_ply(blend_dir, rest)
    log(f"rest splats: {rest_path}; SH source: {src_path or '(none, SH degree 0)'}")

    al = align_rest(pts, rest)
    world_mesh = al["world"]
    bones, sk_idx, sk_wts, unweighted = compute_weights(arm, pts)
    bone_names = [b.name for b in bones]
    log(f"weights: {unweighted} unweighted splats")
    R_align = quat_from_matrix(al["R"])

    pose_path, pose = (args["pose_ply"], read_ply(args["pose_ply"])) if args["pose_ply"] else find_pose_ply(blend_dir, rest)
    save_mia_rest(out_dir, arm)
    keep_actions = args["keep_actions"] not in ("0", "", "false", "False")
    if not keep_actions:
        dropped = [a.name for a in bpy.data.actions]
        if arm.animation_data:
            set_action(arm, None)
        for a in list(bpy.data.actions):
            bpy.data.actions.remove(a)
        log(f"rig only: {len(dropped)} action(s) in the .blend not imported {dropped} (add animations later)")
    arm.data.pose_position = "POSE"
    active_before = arm.animation_data.action.name if arm.animation_data and arm.animation_data.action else ""
    capture = None
    if pose is not None:
        # captured (image-modeling) splats in Blender world; they become the bind pose as they are
        tgt = np.stack([pose["x"], pose["y"], pose["z"]], 1).astype(np.float64) @ al["A"].T + al["t"]
        quat_tgt = quat_mul(R_align, ply_quats(pose))
        W = weight_matrix(sk_idx, sk_wts, len(bones))
        T = solve_lbs_pose(world_mesh, tgt, W)
        jpath = args["joints_glb"] or os.path.join(blend_dir, "joints.glb")
        if os.path.isfile(jpath):
            gpts, gj = read_glb_joints(jpath)
            if gpts is not None and len(gpts) == len(tgt):
                Xg = np.hstack([gpts, np.ones((len(gpts), 1))])
                Ag, _, _, _ = np.linalg.lstsq(Xg, tgt, rcond=None)
                gerr = np.linalg.norm(Xg @ Ag - tgt, axis=1).max()
                joints_w = {k: np.append(v, 1.0) @ Ag for k, v in gj.items()}
                rest_heads = np.array([np.array(arm.matrix_world @ b.head_local) for b in bones])
                rest_tails = np.array([np.array(arm.matrix_world @ b.tail_local) for b in bones])
                log(f"MIA joints: {jpath} ({len(gj)} joints, point fit max {gerr*100:.2f} cm)")
                T = snap_to_joints(T, bones, rest_heads, rest_tails, joints_w)
            else:
                log("joints.glb point cloud does not match the splats; joints not snapped")
        else:
            log("joints.glb not found next to the .blend; joints from the splat fit")
        for o in bpy.data.objects:                      # speed: no mesh deformation while baking
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.show_viewport = False
        old_heads = {b.name: np.array(arm.matrix_world @ b.head_local) for b in bones}
        baked = bake_actions(arm)
        apply_pose_as_rest(arm, T)
        rekey_actions(arm, baked)
        bones = list(arm.data.bones)
        dev = max(float(np.linalg.norm(np.array(arm.matrix_world @ b.head_local) - (T[j][0] @ old_heads[b.name] + T[j][1])))
                  for j, b in enumerate(bones))
        world, quat_world = tgt, quat_tgt
        log_scale = np.stack([pose["scale_%d" % i] for i in range(3)], 1).astype(np.float64)
        colors = pose
        log(f"rest pose = captured pose: max joint deviation {dev*100:.4f} cm; {len(baked)} action(s) re-keyed to the new rest")
        capture = {"rest_is_capture_pose": True, "ply": pose_path, "joint_deviation_m": dev,
                   "lbs_fit_mean_error_m": None}
    else:
        log("capture pose: normed.ply (splats in the captured pose) not found; bind pose = MIA rest")
        world = world_mesh
        quat_world = quat_mul(R_align, ply_quats(rest))
        log_scale = np.stack([rest["scale_%d" % i] for i in range(3)], 1).astype(np.float64)
        colors = rest
    fit_err = al["err"]
    clamp_k = float(args["joint_clamp"] or 0)
    clamp_m = float(args["joint_clamp_margin"] or 0.02)
    clamp_info = {"k_sigma": clamp_k, "margin_m": clamp_m, "splats": 0}
    if clamp_k > 0:
        heads_w = np.array([np.array(arm.matrix_world @ b.head_local) for b in bones])
        parents = [bone_names.index(b.parent.name) if b.parent else -1 for b in bones]
        ls_w, quat_world, n_cl, per_bone = clamp_joint_splats(world, log_scale + math.log(al["s"]), quat_world, sk_idx[:, 0],
                                                              bone_names, parents, heads_w, k=clamp_k, margin=clamp_m)
        log_scale = ls_w - math.log(al["s"])
        clamp_info.update({"splats": n_cl, "per_bone": per_bone})
        log(f"joint clamp ({clamp_k} sigma, margin {clamp_m*100:.0f} cm): shortened {n_cl} splats reaching across limb joints {per_bone}")
    skirt_info = {"enabled": False}
    if args["skirt_smooth"] not in ("0", "", "false", "False"):
        heads_w = np.array([np.array(arm.matrix_world @ b.head_local) for b in bones])
        parents = [bone_names.index(b.parent.name) if b.parent else -1 for b in bones]
        short = [b.split(":")[-1] for b in bone_names]
        t0 = time.time()
        sk_idx, sk_wts, sinfo = skirt_harmonic_weights(world, sk_idx, sk_wts, short, parents, heads_w,
                                                       R=float(args["skirt_radius"]), keep=float(args["skirt_keep"]), log=log)
        skirt_info = {"enabled": True, "keep": float(args["skirt_keep"]), "radius_m": float(args["skirt_radius"]),
                      "seconds": round(time.time() - t0, 1), **sinfo}
    sh_degree = write_splats(out_dir, al, colors, world, quat_world, log_scale, source)
    write_skin(out_dir, arm, bones, world, sk_idx, sk_wts)
    # Unreal's FBX import checks the bind pose against the pose at FBX time 0, which is the first
    # frame of the first animation stack (stacks follow bpy.data.actions name order). A rest-pose
    # action sorted first keeps time 0 == bind pose; otherwise Unreal rebinds to that frame's pose.
    add_rest_action(arm)
    # export with no action and an identity pose so every node transform in the FBX is the rest pose
    if arm.animation_data:
        set_action(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()
    actions = export_fbx(out_dir, arm)

    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    active = active_before
    manifest = {"version": 2, "rig_blend": "rig_capture.blend", "mia_rest": "rest_mia.json", "blend": bpy.data.filepath, "splats": n, "bones": bone_names,
                "unweighted_splats": unweighted, "rest_ply": rest_path, "sh_source_ply": src_path,
                "sh_degree": sh_degree, "rest_fit_max_error_m": fit_err, "fps": fps, "actions": actions, "active_action": active,
                "capture_pose": capture, "joint_clamp": clamp_info, "skirt_weights": skirt_info,
                "files": {"ply": "gs_rest.ply", "fbx": "rig.fbx", "skin": "gs_skin.bin"}}
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    save_rig_blend(out_dir, arm)
    log("DONE")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            print("[gs_blend_export] ERROR:", e.code, flush=True)
            sys.stdout.flush()
            os._exit(2)
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(3)
