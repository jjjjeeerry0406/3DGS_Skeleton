import csv, os
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
O = os.path.expanduser("~/fbody_3dgs/report")
d = np.load(f"{O}/cams.npz", allow_pickle=True)
rows = list(csv.DictReader(open(f"{O}/camera_tilt.csv")))
roll = {r["name"]: float(r["roll_deg"]) for r in rows}
n, p0, tgt = d["n"], d["p0"], d["target"]
x = np.cross([0, 0, 1.0], n); x /= np.linalg.norm(x); z = np.cross(x, n)
def proj(P): Q = (P - p0); return np.stack([Q @ x, Q @ n, Q @ z], -1)
C = proj(d["C"]); T = proj(tgt[None])[0]; pts = proj(d["pts"])
# scale to metres: subject top ~ 1.38 m -> use height of points near target column
col = pts[(np.linalg.norm(pts[:, [0, 2]] - T[[0, 2]], axis=1) < 0.25 * np.median(np.linalg.norm(C[:, [0, 2]] - T[[0, 2]], axis=1))) & (pts[:, 1] > 0.02 * C[:, 1].max())]
s = 1.38 / np.percentile(col[:, 1], 99) if len(col) > 50 else 1.0
C, T, pts = C * s, T * s, pts * s
names = d["names"]; r = np.array([roll[str(k)] for k in names])
plt.rcParams.update({"font.size": 11})
fig, ax = plt.subplots(1, 2, figsize=(13, 5.6))
sc = ax[0].scatter(C[:, 0], C[:, 2], c=np.abs(r), cmap="YlOrRd", vmin=0, vmax=20, s=60, edgecolor="k")
ax[0].scatter(T[0], T[2], marker="*", s=300, c="tab:green", label="Subject")
for (cx, _, cz), nm in zip(C, names): ax[0].annotate(str(nm)[:-4], (cx, cz), fontsize=7, xytext=(3, 3), textcoords="offset points")
ax[0].set_aspect("equal"); ax[0].set_title("Top view (m), color = |roll| °"); ax[0].legend(loc="lower right")
fig.colorbar(sc, ax=ax[0], fraction=0.04)
ax[1].scatter(np.linalg.norm(C[:, [0, 2]] - T[[0, 2]], axis=1), C[:, 1], c=np.abs(r), cmap="YlOrRd", vmin=0, vmax=20, s=60, edgecolor="k")
ax[1].axhline(1.38, ls="--", c="tab:green"); ax[1].text(0.02, 0.6, "subject height 1.38 m", color="tab:green", transform=ax[1].get_yaxis_transform())
ax[1].set_xlim(0, 1.6); ax[1].set_xlabel("horizontal distance to subject (m)"); ax[1].set_ylabel("camera height (m)"); ax[1].set_title("Side view")
plt.tight_layout(); plt.savefig(f"{O}/img/camera_layout.png", dpi=130)
fig, ax = plt.subplots(figsize=(7, 3.6))
ax.hist(r, bins=np.arange(-24, 25, 2), color="#c0504d", edgecolor="white")
for v in (-5, 5): ax.axvline(v, ls="--", c="gray")
ax.set_xlabel("camera roll (deg)"); ax.set_ylabel("# cameras"); ax.set_title(f"Roll of 70 cameras: {np.sum(np.abs(r)>5)} over ±5°, {np.sum(np.abs(r)>10)} over ±10°")
plt.tight_layout(); plt.savefig(f"{O}/img/roll_hist.png", dpi=130)
print("scale m/unit", s, "cam heights m", C[:, 1].min().round(2), C[:, 1].max().round(2), "dist", np.linalg.norm(C[:, [0, 2]] - T[[0, 2]], axis=1).min().round(2), np.linalg.norm(C[:, [0, 2]] - T[[0, 2]], axis=1).max().round(2))
# angular coverage around the subject
ang = np.degrees(np.arctan2(C[:, 2] - T[2], C[:, 0] - T[0])) % 360
a = np.sort(ang); gaps = np.diff(np.r_[a, a[0] + 360])
print("largest azimuth gaps (deg):", np.sort(gaps)[-5:].round(1), "at", a[np.argsort(gaps)[-3:]].round(0))
tiers = np.digitize(C[:, 1], [0.4, 1.2, 1.6, 2.0])
for t in range(5): print("tier", t, "n", (tiers == t).sum(), "mean |roll|", np.abs(r[tiers == t]).mean().round(1), "height", C[tiers == t, 1].mean().round(2))
