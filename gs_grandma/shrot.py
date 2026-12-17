import numpy as np
def sh_basis_rest(d):
    """3DGS real SH basis for bands 1-3 (same constants/order as gaussian-splatting eval_sh), d: (n,3) unit."""
    x, y, z = d[:, 0], d[:, 1], d[:, 2]
    C1 = 0.4886025119029199
    C2 = [1.0925484305920792, -1.0925484305920792, 0.31539156525252005, -1.0925484305920792, 0.5462742152960396]
    C3 = [-0.5900435899266435, 2.890611442640554, -0.4570457994644658, 0.3731763325901154,
          -0.4570457994644658, 1.445305721320277, -0.5900435899266435]
    xx, yy, zz = x * x, y * y, z * z
    return np.stack([-C1 * y, C1 * z, -C1 * x,
                     C2[0] * x * y, C2[1] * y * z, C2[2] * (2 * zz - xx - yy), C2[3] * x * z, C2[4] * (xx - yy),
                     C3[0] * y * (3 * xx - yy), C3[1] * x * y * z, C3[2] * y * (4 * zz - xx - yy),
                     C3[3] * z * (2 * zz - 3 * xx - 3 * yy), C3[4] * x * (4 * zz - xx - yy),
                     C3[5] * z * (xx - yy), C3[6] * x * (xx - 3 * yy)], 1)
def sh_rotation_matrix(M, ncoef=15):
    """D (ncoef x ncoef) with c_new = D @ c_old so that f_new(M d) = f_old(d) for orthogonal M (block-diagonal per band)."""
    rng = np.random.default_rng(0); d = rng.normal(size=(512, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    Yn = sh_basis_rest(d @ M.T)[:, :ncoef]; Yo = sh_basis_rest(d)[:, :ncoef]   # Yn @ c_new = Yo @ c_old
    D = np.linalg.lstsq(Yn, Yo, rcond=None)[0]
    for a, b in ((0, 3), (3, 8), (8, 15)):          # keep bands separate (exact up to rounding)
        if b <= ncoef:
            D[a:b, :a] = 0; D[a:b, b:] = 0
    return D
def rotate_f_rest(F, M):
    """F: (n, 3*k) f_rest columns in 3DGS order (channel-major: k coefs for R, then G, then B)."""
    k = F.shape[1] // 3; D = sh_rotation_matrix(M, k)
    return np.concatenate([F[:, c * k:(c + 1) * k] @ D.T for c in range(3)], 1)
if __name__ == "__main__":
    from scipy.spatial.transform import Rotation
    for M in [Rotation.random(random_state=1).as_matrix(), np.array([[0., -1, 0], [0, 0, -1], [1, 0, 0]]), np.diag([1., 1, -1])]:
        rng = np.random.default_rng(2); c = rng.normal(size=(5, 45)); d = rng.normal(size=(100, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
        c2 = rotate_f_rest(c, M)
        for ch in range(3):
            fo = sh_basis_rest(d) @ c[:, ch * 15:(ch + 1) * 15].T; fn = sh_basis_rest(d @ M.T) @ c2[:, ch * 15:(ch + 1) * 15].T
            assert np.abs(fo - fn).max() < 1e-9, np.abs(fo - fn).max()
        print("ok det %.0f" % np.linalg.det(M))
