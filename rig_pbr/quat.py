"""Small numpy helpers shared by the rig_pbr scripts (quaternions are w, x, y, z like 3DGS rot_0..3)."""
import numpy as np


def qmul(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw], -1)


def qnorm(q):
    return q / np.linalg.norm(q, axis=-1, keepdims=True).clip(1e-12)


def mat2quat(R):
    """Rotation matrices (..., 3, 3) -> unit quaternions (..., 4), w >= 0."""
    R = np.asarray(R, dtype=np.float64)
    m00, m11, m22 = R[..., 0, 0], R[..., 1, 1], R[..., 2, 2]
    q = np.stack([1 + m00 + m11 + m22, 1 + m00 - m11 - m22, 1 - m00 + m11 - m22, 1 - m00 - m11 + m22], -1)
    i = q.argmax(-1)
    s = np.sqrt(np.take_along_axis(q, i[..., None], -1)[..., 0].clip(1e-12)) * 2
    w = np.where(i == 0, s / 4, np.where(i == 1, (R[..., 2, 1] - R[..., 1, 2]) / s,
                 np.where(i == 2, (R[..., 0, 2] - R[..., 2, 0]) / s, (R[..., 1, 0] - R[..., 0, 1]) / s)))
    x = np.where(i == 0, (R[..., 2, 1] - R[..., 1, 2]) / s, np.where(i == 1, s / 4,
                 np.where(i == 2, (R[..., 0, 1] + R[..., 1, 0]) / s, (R[..., 0, 2] + R[..., 2, 0]) / s)))
    y = np.where(i == 0, (R[..., 0, 2] - R[..., 2, 0]) / s, np.where(i == 1, (R[..., 0, 1] + R[..., 1, 0]) / s,
                 np.where(i == 2, s / 4, (R[..., 1, 2] + R[..., 2, 1]) / s)))
    z = np.where(i == 0, (R[..., 1, 0] - R[..., 0, 1]) / s, np.where(i == 1, (R[..., 0, 2] + R[..., 2, 0]) / s,
                 np.where(i == 2, (R[..., 1, 2] + R[..., 2, 1]) / s, s / 4)))
    q = np.stack([w, x, y, z], -1)
    return q * np.where(q[..., :1] < 0, -1, 1)


def quat2mat(q):
    w, x, y, z = np.moveaxis(qnorm(q), -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], -2)


def polar_rot(A):
    """Closest rotation to each 3x3 matrix (polar decomposition via SVD)."""
    U, _, Vt = np.linalg.svd(A)
    D = np.ones(A.shape[:-1])
    D[..., -1] = np.sign(np.linalg.det(U @ Vt))
    return U @ (D[..., None] * Vt)


def fit_similarity(src, dst):
    """Least-squares s, R, t with dst ~= s R src + t (Umeyama). Returns 4x4 and RMS residual."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    U, S, Vt = np.linalg.svd(b.T @ a / len(src))
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    s = (S * np.diag(D)).sum() / (a ** 2).sum(1).mean()
    M = np.eye(4)
    M[:3, :3] = s * R
    M[:3, 3] = md - s * R @ ms
    res = np.sqrt((((src @ M[:3, :3].T + M[:3, 3]) - dst) ** 2).sum(1).mean())
    return M, res
