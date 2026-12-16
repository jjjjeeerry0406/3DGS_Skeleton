import numpy as np
def read_ply(p):
    f = open(p, "rb"); hdr = []; props = []; n = 0
    while True:
        l = f.readline(); hdr.append(l); s = l.decode().strip()
        if s.startswith("element vertex"): n = int(s.split()[-1])
        elif s.startswith("property"): props.append(s.split()[-1])
        elif s == "end_header": break
    A = np.frombuffer(f.read(n * 4 * len(props)), "<f4").reshape(n, len(props)).copy()
    return props, A
def write_ply(p, props, A):
    h = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(A) + "".join("property float %s\n" % k for k in props) + "end_header\n"
    open(p, "wb").write(h.encode() + A.astype("<f4").tobytes())
