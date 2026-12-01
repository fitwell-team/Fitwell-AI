"""Make two test files on your own PC: a floor plan (PNG) and a room scan (OBJ).

    .venv-room3d\\Scripts\\python.exe room3d\\make_samples.py

Writes room3d\\samples\\sample_plan.png (10 m wide, 3 rooms) and
room3d\\samples\\sample_scan.obj (5 x 4 m room with a sofa and a table).
"""
from pathlib import Path
import numpy as np
import cv2

out = Path(__file__).resolve().parent / "samples"
out.mkdir(exist_ok=True)

# ---- floor plan: 10 m x 7 m at 60 px per metre, walls 0.15 m ----
S = 60
W, H = 10 * S, 7 * S
pad = 40
img = np.full((H + 2 * pad, W + 2 * pad), 255, np.uint8)
t = 9  # wall thickness in px


def wall(x0, y0, x1, y1):
    cv2.rectangle(img, (pad + x0, pad + y0), (pad + x1, pad + y1), 0, -1)


def gap(x0, y0, x1, y1):
    cv2.rectangle(img, (pad + x0, pad + y0), (pad + x1, pad + y1), 255, -1)


# outside walls
wall(0, 0, W, t); wall(0, H - t, W, H); wall(0, 0, t, H); wall(W - t, 0, W, H)
# inside walls: living room on the left (6 m), bedroom top right, bathroom bottom right
xi = 6 * S
wall(xi, 0, xi + t, H)
yi = int(4.2 * S)
wall(xi, yi, W, yi + t)
# doors (inside walls, 0.9 m)
gap(xi, int(1.5 * S), xi + t, int(2.4 * S))        # living -> bedroom
gap(xi, int(5.2 * S), xi + t, int(6.1 * S))        # living -> bathroom
# windows (outside walls)
gap(int(1.5 * S), 0, int(3.3 * S), t)              # living, top
gap(0, int(3 * S), t, int(4.5 * S))                # living, left
gap(int(7.5 * S), 0, int(9 * S), t)                # bedroom, top
cv2.imwrite(str(out / "sample_plan.png"), img)

# ---- scan: 5 x 4 x 2.6 m room as an OBJ, with a sofa and a table ----
verts, faces = [], []


def box(x0, y0, z0, x1, y1, z1, inward=False):
    b = len(verts)
    for x in (x0, x1):
        for y in (y0, y1):
            for z in (z0, z1):
                verts.append((x, y, z))
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for q in quads:
        q = q[::-1] if inward else q
        faces.append((b + q[0], b + q[1], b + q[2]))
        faces.append((b + q[0], b + q[2], b + q[3]))


def plane_grid(corner, du, dv, nu, nv):
    # finely split surface so it looks like a real scan mesh
    b = len(verts)
    c, du, dv = map(np.array, (corner, du, dv))
    for j in range(nv + 1):
        for i in range(nu + 1):
            verts.append(tuple(c + du * i / nu + dv * j / nv))
    for j in range(nv):
        for i in range(nu):
            a = b + j * (nu + 1) + i
            faces.append((a, a + 1, a + nu + 2))
            faces.append((a, a + nu + 2, a + nu + 1))


Wd, D, Hh = 5.0, 4.0, 2.6
plane_grid((0, 0, 0), (0, 0, D), (Wd, 0, 0), 20, 25)            # floor
plane_grid((0, Hh, 0), (Wd, 0, 0), (0, 0, D), 25, 20)           # ceiling
plane_grid((0, 0, 0), (0, Hh, 0), (Wd, 0, 0), 13, 25)           # wall back
plane_grid((0, 0, D), (Wd, 0, 0), (0, Hh, 0), 25, 13)           # wall front
plane_grid((0, 0, 0), (0, 0, D), (0, Hh, 0), 20, 13)            # wall left
plane_grid((Wd, 0, 0), (0, Hh, 0), (0, 0, D), 13, 20)           # wall right
box(0.4, 0, 0.3, 2.6, 0.85, 1.2)                                # sofa
box(2.0, 0, 2.0, 3.2, 0.75, 2.8)                                # table

with open(out / "sample_scan.obj", "w") as f:
    f.write("# Fitwell sample scan\n")
    for v in verts:
        f.write("v %.4f %.4f %.4f\n" % v)
    for a, b, c in faces:
        f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))

print("Made:")
print("  " + str(out / "sample_plan.png"))
print("  " + str(out / "sample_scan.obj"))
