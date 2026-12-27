"""Makes the UNISON robot: meshes for the looks, simple shapes and masses for the physics.

Run:  .venv/bin/python tools/build_robot.py
Writes unison_robot.xml, assets/robot/*.obj, assets/glb/unison_robot.glb, assets/manifest.json
Frame: x forward, y left, z up, metres, origin on the floor between the drive wheels.
"""
import json
from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

ROOT = Path(__file__).resolve().parent.parent
R_WHEEL, TRACK = 0.0325, 0.2604
UPPER, FOREARM = 0.062, 0.084          # shoulder-elbow, elbow-hook slot
SHOULDER = (0.020, 0.125, 0.165)       # y is mirrored for the right arm
REST_FOREARM_DEG = 95                  # forearm angle from straight down when the elbow reads 0
TOTAL_MASS = 3.30                      # 3.21 in the first design + wheel covers 0.07 + new sensors 0.02
MAST = (-0.080, 0, 0.323)              # foot of the mast, where it bends

# name: (colour, metallic, roughness, glow)
MATERIALS = {
    "white":  ("#F7F5EE", 0.0, 0.35, 0), "yellow": ("#F6A821", 0.0, 0.38, 0),
    "teal":   ("#1F7A7A", 0.0, 0.42, 0), "navy":   ("#0E3B43", 0.0, 0.50, 0),
    "black":  ("#16181A", 0.0, 0.45, 0), "tyre":   ("#1B1C1E", 0.0, 0.90, 0),
    "glass":  ("#070B10", 0.0, 0.06, 0), "metal":  ("#B9BEC2", 1.0, 0.30, 0),
    "red":    ("#C8232C", 0.0, 0.35, 0), "amber":  ("#F6A821", 0.0, 0.30, 1),
    "light":  ("#34D3A6", 0.0, 0.30, 1), "eyes":   ("#7FF5E0", 0.0, 0.30, 1),
}


# ---------- shape helpers ----------
def loft(rings, seg=72):
    """Closed skin through rounded-rectangle rings (z, cx, half_x, half_y, n). n=2 ellipse, n=5 boxy."""
    t = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    v = []
    for z, cx, hx, hy, n in rings:
        c, s = np.cos(t), np.sin(t)
        r = (np.abs(c) ** n + np.abs(s) ** n) ** (-1 / n)
        v.append(np.c_[cx + hx * r * c, hy * r * s, np.full(seg, z)])
    k = len(rings)
    v = np.vstack(v + [[[rings[0][1], 0, rings[0][0]], [rings[-1][1], 0, rings[-1][0]]]])
    f = []
    for i in range(k - 1):
        for j in range(seg):
            a, b = i * seg + j, i * seg + (j + 1) % seg
            f += [[a, b, b + seg], [a, b + seg, a + seg]]
    for j in range(seg):
        f += [[k * seg, (j + 1) % seg, j],
              [k * seg + 1, (k - 1) * seg + j, (k - 1) * seg + (j + 1) % seg]]
    return trimesh.Trimesh(v, f, process=False)


def rounded(z0, z1, bottom, top, r, n=5, seg=72, steps=6):
    """Loft from bottom to top, each (cx, hx, hy), with rounded upper and lower edges of radius r."""
    a = np.linspace(0, np.pi / 2, steps)
    zs = np.r_[z0 + r * (1 - np.cos(a)), z1 - r * (1 - np.cos(a[::-1]))]
    inset = np.r_[r * (1 - np.sin(a)), r * (1 - np.sin(a[::-1]))]
    rings = []
    for z, i in zip(zs, inset):
        k = (z - z0) / (z1 - z0)
        cx, hx, hy = (np.array(bottom) * (1 - k) + np.array(top) * k)
        rings.append((z, cx, hx - i, hy - i, n))
    return loft(rings, seg)


def slab(hx, hy, h, r, n=5, seg=72):
    """Rounded block centred on the origin, height h along z."""
    return rounded(-h / 2, h / 2, (0, hx, hy), (0, hx, hy), r, n, seg)


def disc(radius, h, r=0.0015, seg=64):
    return slab(radius, radius, h, r, 2, seg)


def place(m, pos=(0, 0, 0), axis=None, pitch=0.0):
    """Turn the mesh's z axis to face 'x' or 'y', tilt it about y (degrees), then move it."""
    if axis == "x":
        m.apply_transform(np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]]))
    if axis == "y":
        m.apply_transform(np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]]))
    if pitch:
        m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(pitch), [0, 1, 0]))
    m.apply_translation(pos)
    return m


def box(x0, x1, y0, y1, z0, z1, r=0.001):
    m = slab((x1 - x0) / 2, (y1 - y0) / 2, z1 - z0, r, 12, 48)
    return place(m, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))


def bumper():
    """Rounded bar bent round the front of the base."""
    t = np.linspace(-np.pi / 2, np.pi / 2, 181)
    n, cx, hx, hy = 4, -0.008, 0.098, 0.116
    r = (np.abs(np.cos(t)) ** n + np.abs(np.sin(t)) ** n) ** (-1 / n)
    p = np.c_[cx + hx * r * np.cos(t), hy * r * np.sin(t)]
    p = p[p[:, 0] > 0.046]
    d = np.gradient(p, axis=0)
    out = np.c_[d[:, 1], -d[:, 0]] / np.linalg.norm(d, axis=1)[:, None]
    a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    e = 2 / 4
    ox = 0.006 * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** e
    oz = 0.015 * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** e
    v = np.vstack([np.c_[q + o * ox[:, None], 0.046 + oz] for q, o in zip(p, out)] +
                  [[[*p[0], 0.046], [*p[-1], 0.046]]])
    f, k, s = [], len(p), len(a)
    for i in range(k - 1):
        for j in range(s):
            q, w = i * s + j, i * s + (j + 1) % s
            f += [[q, w, w + s], [q, w + s, q + s]]
    for j in range(s):
        f += [[k * s, (j + 1) % s, j], [k * s + 1, (k - 1) * s + j, (k - 1) * s + (j + 1) % s]]
    m = trimesh.Trimesh(v, f, process=False)
    m.fix_normals()
    return m


def sector(r0, r1, y0, y1, a0, a1, seg=40):
    """Part of a ring round the y axis, between two angles (degrees, 90 = up)."""
    a = np.radians(np.linspace(a0, a1, seg))
    v = np.array([[r * np.cos(q), y, r * np.sin(q)] for q in a for r, y in ((r0, y0), (r1, y0), (r1, y1), (r0, y1))])
    f = []
    for i in range(seg - 1):
        for j in range(4):
            q, w = 4 * i + j, 4 * i + (j + 1) % 4
            f += [[q, w, w + 4], [q, w + 4, q + 4]]
    e = 4 * (seg - 1)
    f += [[0, 2, 1], [0, 3, 2], [e, e + 1, e + 2], [e, e + 2, e + 3]]
    m = trimesh.Trimesh(v, f, process=False)
    m.fix_normals()
    return m


# ---------- the parts: (body, part, material, mesh in the body's own frame) ----------
def parts():
    P = []
    add = lambda body, name, mat, mesh: P.append((body, name, mat, mesh))

    # base and bumper
    add("base", "chassis", "teal", rounded(0.018, 0.074, (-0.008, 0.086, 0.108), (-0.008, 0.090, 0.112), 0.010))
    add("base", "bumper", "navy", bumper())
    add("base", "caster_ball", "metal", place(trimesh.creation.icosphere(3, 0.014), (-0.080, 0, 0.014)))
    add("base", "caster_cup", "navy", place(disc(0.018, 0.010), (-0.080, 0, 0.019)))
    for x, y in ((0.076, 0.070), (0.076, -0.070), (-0.092, 0)):
        add("base", f"cliff_{x}_{y}", "black", box(x - 0.007, x + 0.007, y - 0.007, y + 0.007, 0.013, 0.022))
    for y in (0.03, -0.03):            # charging contacts at the back
        add("base", f"contact_{y}", "metal", box(-0.101, -0.096, y - 0.009, y + 0.009, 0.040, 0.054))

    # body: tilt of the chest is about 11 degrees
    add("base", "body", "yellow", rounded(0.071, 0.194, (-0.012, 0.085, 0.105), (-0.014, 0.062, 0.088), 0.016, 4))
    tilt = -11
    add("base", "ring_seat", "navy", place(disc(0.031, 0.008), (0.0580, 0, 0.150), "x", tilt))
    ring = trimesh.creation.torus(0.0245, 0.0036, major_sections=64, minor_sections=16)
    add("base", "light_ring", "light", place(ring, (0.0625, 0, 0.1508), "x", tilt))
    add("base", "speaker", "black", place(disc(0.018, 0.004), (0.0608, 0, 0.1505), "x", tilt))
    add("base", "module_bay", "navy", place(slab(0.040, 0.013, 0.008, 0.002), (0.0665, 0, 0.100), "x", tilt))
    for y in (0.025, -0.025):
        add("base", f"module_pin_{y}", "metal", place(disc(0.0035, 0.006, 0.0008), (0.0725, y, 0.101), "x", tilt))
    add("base", "range_sensor", "black", box(0.092, 0.0975, -0.022, 0.022, 0.040, 0.052))
    for y in (0.038, -0.038):          # looks down at the floor ahead, to see stairs early
        add("base", f"floor_sensor_{y}", "metal", place(disc(0.0050, 0.003, 0.0006), (0.0358, y, 0.300), "x"))
        add("base", f"floor_lens_{y}", "red", place(disc(0.0034, 0.004, 0.0012), (0.0362, y, 0.300), "x"))
    add("base", "estop_collar", "navy", place(disc(0.016, 0.006), (-0.0860, 0, 0.150), "x", 10))
    add("base", "estop", "red", place(disc(0.012, 0.012, 0.003), (-0.0930, 0, 0.151), "x", 10))
    add("base", "neck", "navy", place(slab(0.050, 0.062, 0.016, 0.003), (-0.022, 0, 0.198)))

    # head
    add("base", "head", "white", rounded(0.200, 0.324, (-0.032, 0.066, 0.088), (-0.032, 0.064, 0.086), 0.024, 4.5, 96, 9))
    add("base", "bezel", "glass", place(slab(0.066, 0.049, 0.012, 0.003, 7), (0.0298, 0, 0.2585), "x"))
    screen = trimesh.Trimesh([[0.0370, 0.054, 0.2185], [0.0370, -0.054, 0.2185], [0.0370, -0.054, 0.2835], [0.0370, 0.054, 0.2835]],
                             [[0, 2, 1], [0, 3, 2]], process=False)
    screen.visual = trimesh.visual.TextureVisuals(uv=[[1, 0], [0, 0], [0, 1], [1, 1]])
    add("base", "screen", "glass", screen)      # the browser draws the live face here
    for y in (0.021, -0.021):
        add("base", f"eye_{y}", "eyes", place(slab(0.0075, 0.0125, 0.0008, 0.0003, 2.6), (0.0376, y, 0.254), "x"))
    add("base", "camera_rim", "metal", place(disc(0.0062, 0.003, 0.0006), (0.0358, 0, 0.300), "x"))
    add("base", "camera_lens", "glass", place(disc(0.0046, 0.004, 0.0015), (0.0362, 0, 0.300), "x"))
    for y in (0.018, -0.018):
        add("base", f"mic_{y}", "black", place(disc(0.0014, 0.001, 0.0002, 24), (0.0362, y, 0.300), "x"))
    for s in (1, -1):
        add("base", f"ear_{s}", "teal", place(disc(0.026, 0.014, 0.004), (-0.030, s * 0.091, 0.258), "y"))
        add("base", f"ear_cap_{s}", "white", place(disc(0.012, 0.004, 0.001), (-0.030, s * 0.0985, 0.258), "y"))
    # mast sits behind the LiDAR, so it hides a thin slice of the scan (a known weak point)
    add("mast", "mast", "navy", place(disc(0.002, 0.078, 0.0005, 24), (0, 0, 0.030)))
    add("base", "mast_foot", "navy", place(disc(0.006, 0.008), (-0.080, 0, 0.319)))
    add("mast", "mast_ball", "amber", place(trimesh.creation.icosphere(3, 0.008), (0, 0, 0.069)))
    add("base", "lidar_foot", "black", place(disc(0.033, 0.010), (-0.030, 0, 0.327)))

    # spinning LiDAR, frame at the scan plane
    add("lidar", "cap", "black", place(disc(0.029, 0.028, 0.003), (0, 0, 0.0065)))
    add("lidar", "window", "glass", place(box(0.020, 0.0296, -0.012, 0.012, -0.005, 0.005)))
    add("lidar", "dot", "teal", place(disc(0.004, 0.001, 0.0003, 32), (0.017, 0, 0.0206)))

    # wheels, frame at the axle
    for side, s in (("left", 1), ("right", -1)):
        b = f"wheel_{side}"
        add(b, "tyre", "tyre", place(disc(R_WHEEL, 0.026, 0.005), (0, 0, 0), "y"))
        add(b, "rim", "white", place(disc(0.0235, 0.028, 0.0015), (0, s * 0.0005, 0), "y"))
        add(b, "hub", "teal", place(disc(0.008, 0.004, 0.001), (0, s * 0.0155, 0), "y"))
        for k in range(5):             # dots let you see the wheel turn
            a = 2 * np.pi * k / 5
            add(b, f"dot_{k}", "navy", place(disc(0.0032, 0.0012, 0.0004, 24),
                                           (0.0155 * np.cos(a), s * 0.0147, 0.0155 * np.sin(a)), "y"))
        for n, q in (("arch", (.0355, .0385, .112, .150)), ("plate", (.0200, .0385, .1475, .150))):      # wheel cover, open at the hub
            y = sorted((s * q[2], s * q[3]))
            add("base", f"cover_{n}_{side}", "teal", place(sector(q[0], q[1], *y, -32, 212), (0, 0, R_WHEEL)))
        # arms: upper arm hangs down from the shoulder, forearm runs along its own +x
        u, f = f"upper_arm_{side}", f"forearm_{side}"
        add("base", f"shoulder_mount_{side}", "navy", place(disc(0.015, 0.030, 0.002), (SHOULDER[0], s * 0.103, SHOULDER[2]), "y"))
        add(u, "link", "teal", place(slab(0.010, 0.006, UPPER + 0.018, 0.003, 3), (0, 0, -UPPER / 2)))
        add(u, "joint", "navy", place(disc(0.012, 0.015, 0.002), (0, 0, 0), "y"))
        add(f, "joint", "navy", place(disc(0.0115, 0.015, 0.002), (0, 0, 0), "y"))
        add(f, "link", "white", place(slab(0.0055, 0.006, 0.072, 0.0025, 3), (0.040, 0, -0.001), "x"))
        for n, b_ in HOOK.items():
            add(f, n, "metal", box(*b_, 0.0006))
    return P


# Hook in the forearm frame (x0, x1, y0, y1, z0, z1): floor, back wall and lip leave a 7 mm slot
HOOK = {
    "hook_floor": (0.0765, 0.0915, -0.005, 0.005, -0.006, 0.000),
    "hook_back":  (0.0765, 0.0805, -0.005, 0.005, -0.006, 0.008),
    "hook_lip":   (0.0875, 0.0915, -0.005, 0.005, -0.006, 0.010),
}

# Simple physics shapes: (body, name, type, size, pos, mass, extra). Masses add up to 3.21 kg.
def colliders():
    C = [
        ("base", "chassis", "box", ".082 .106 .024", "-.010 0 .048", 0.62, ""),
        ("base", "battery", "box", ".0225 .070 .0135", "-.070 0 .046", 0.49, 'contype="0" conaffinity="0"'),
        ("base", "caster", "sphere", ".014", "-.080 0 .014", 0.05, 'friction=".03 .001 .0001" priority="1"'),
        ("base", "body", "box", ".070 .094 .059", "-.013 0 .133", 0.50, ""),
        ("base", "head", "box", ".062 .084 .058", "-.031 0 .262", 0.72, ""),
        ("base", "lidar", "cylinder", ".033 .018", "-.030 0 .340", 0.17, ""),
        ("mast", "mast", "capsule", ".004 .034", "0 0 .035", 0.01, ""),
        ("base", "bumper_left", "box", ".006 .054 .015", ".090 .054 .046", 0.04, ""),
        ("base", "bumper_right", "box", ".006 .054 .015", ".090 -.054 .046", 0.04, ""),
    ]
    for side in ("left", "right"):
        # Rounded tyre, as drawn: a flat cylinder scrubs its edges when turning.
        # condim 4 = sliding friction plus a little turning friction of the contact patch
        C.append((f"wheel_{side}", f"tyre_{side}", "ellipsoid", f"{R_WHEEL} .013 {R_WHEEL}", "0 0 0", 0.13,
                  'condim="4" friction="1.0 .003 .0001" priority="1"'))
        C.append(("base", f"cover_{side}", "cylinder", ".034 .002", f"0 {'' if side == 'left' else '-'}.148 .048", 0.035, 'zaxis="0 1 0" friction=".3 .005 .0001"'))
        C.append((f"upper_arm_{side}", f"upper_{side}", "capsule", f".008 {UPPER/2-.004}", f"0 0 {-UPPER/2}", 0.090, ""))
        C.append((f"forearm_{side}", f"fore_{side}", "capsule", ".006 .032", ".036 0 -.001", 0.055, 'zaxis="1 0 0"'))
        for n, (x0, x1, y0, y1, z0, z1) in HOOK.items():
            C.append((f"forearm_{side}", f"{n}_{side}", "box",
                      f"{(x1-x0)/2:.5f} {(y1-y0)/2:.5f} {(z1-z0)/2:.5f}",
                      f"{(x0+x1)/2:.5f} 0 {(z0+z1)/2:.5f}", 0.0033, 'friction=".6 .005 .0001"'))
    left = TOTAL_MASS - sum(c[5] for c in C)
    assert 0 < left < 0.2, left
    C.append(("base", "electronics", "box", ".04 .06 .02", "-.050 0 .120", round(left, 4), 'contype="0" conaffinity="0"'))
    return C


def bodies():
    """name: (parent, position, extra rotation about y in degrees)"""
    B = {"base": (None, (0, 0, 0), 0), "lidar": ("base", (-0.030, 0, 0.340), 0), "mast": ("base", MAST, 0)}
    for side, s in (("left", 1), ("right", -1)):
        B[f"wheel_{side}"] = ("base", (0, s * TRACK / 2, R_WHEEL), 0)
        B[f"upper_arm_{side}"] = ("base", (SHOULDER[0], s * SHOULDER[1], SHOULDER[2]), 0)
        B[f"forearm_{side}"] = (f"upper_arm_{side}", (0, 0, -UPPER), 90 - REST_FOREARM_DEG)
    return B


SITES = """
      <site name="imu" pos="-.02 0 .10"/>
      <site name="scan" pos="-.030 0 .340"/>
      <site name="face" pos=".037 0 .251"/>
      <site name="light_ring" pos=".0625 0 .151"/>
      <site name="module" pos=".075 0 .101"/>
      <site name="speaker" pos=".061 0 .150"/>
      <site name="charge" pos="-.101 0 .047"/>
      <site name="cliff_front_left" pos=".076 .070 .013" zaxis="0 0 -1"/>
      <site name="cliff_front_right" pos=".076 -.070 .013" zaxis="0 0 -1"/>
      <site name="cliff_rear" pos="-.092 0 .013" zaxis="0 0 -1"/>
      <site name="close_range" pos=".0985 0 .046" zaxis="1 0 0"/>
      <site name="floor_ahead" pos=".037 0 .300"/>
      <site name="bump_left" type="box" size=".012 .056 .018" pos=".092 .055 .046"/>
      <site name="bump_right" type="box" size=".012 .056 .018" pos=".092 -.055 .046"/>
      <camera name="eye" pos=".0385 0 .300" xyaxes="0 -1 0 0 0 1" fovy="100"/>"""


def write_xml(groups):
    B, C = bodies(), colliders()
    L = ['<!-- Made by tools/build_robot.py. Change that file, not this one. -->',
         '<mujoco model="unison_robot">',
         '  <compiler angle="radian" autolimits="true" meshdir="assets/robot"/>',
         '  <default>',
         '    <default class="look"><geom type="mesh" contype="0" conaffinity="0" group="2" mass="0"/></default>',
         '    <default class="shape"><geom group="3" conaffinity="3" rgba=".9 .3 .3 .4"/></default>',
         '    <default class="arm"><joint axis="0 1 0" damping=".004" armature=".0008" frictionloss=".004"/></default>',
         '    <site group="4" size=".003"/>', '  </default>', '  <asset>']
    for n, (hexc, metal, rough, glow) in MATERIALS.items():
        rgb = " ".join(f"{int(hexc[i:i+2],16)/255:.3f}" for i in (1, 3, 5))
        shine = 1 - rough
        L.append(f'    <material name="{n}" rgba="{rgb} 1" specular="{shine:.2f}" shininess="{shine:.2f}" emission="{glow*.35}"/>')
    L += [f'    <mesh name="{b}_{m}" file="{b}_{m}.obj" inertia="shell"/>' for b, m in groups]
    L += ['  </asset>', '  <worldbody>']

    def emit(name, pad):
        parent, pos, pitch = B[name]
        ang = f' euler="0 {np.radians(pitch):.6f} 0"' if pitch else ""
        L.append(f'{pad}<body name="{name}" pos="{pos[0]:g} {pos[1]:g} {pos[2]:g}"{ang}>')
        p = pad + "  "
        if name == "base":
            L.append(p + '<freejoint name="root"/>')
        elif name.startswith("wheel"):
            L.append(p + f'<joint name="{name}" axis="0 1 0" damping=".002" armature=".0006" frictionloss=".01"/>')
        elif name == "mast":               # bends when something pushes it, and springs back
            L.extend(p + f'<joint name="mast_{a}" axis="{x}" stiffness=".03" damping=".0004" armature=".00001" range="-1.4 1.4"/>' for a, x in (("roll", "1 0 0"), ("pitch", "0 1 0")))
        elif name.startswith("upper"):
            L.append(p + f'<joint name="shoulder{name[9:]}" class="arm" range="-1.75 .35"/>')
        elif name.startswith("fore"):
            L.append(p + f'<joint name="elbow{name[7:]}" class="arm" range="-1.2 1.7"/>')
        L.extend(p + f'<geom class="look" mesh="{b}_{m}" material="{m}"/>' for b, m in groups if b == name)
        for b, n, t, size, at, mass, extra in C:
            if b == name:
                L.append(p + f'<geom class="shape" name="{n}" type="{t}" size="{size}" pos="{at}" mass="{mass:g}" {extra}/>')
        if name == "base":
            L.append(SITES.strip("\n"))
        if name.startswith("fore"):
            L.append(p + f'<site name="hook{name[7:]}" pos="{FOREARM} 0 0"/>')
        for child in B:
            if B[child][0] == name:
                emit(child, p)
        L.append(pad + "</body>")

    emit("base", "    ")
    L += ['  </worldbody>', '  <contact>']
    L.append('    <exclude body1="base" body2="mast"/>')
    for s in ("left", "right"):
        L += [f'    <exclude body1="base" body2="{b}_{s}"/>' for b in ("wheel", "upper_arm", "forearm")]
        L.append(f'    <exclude body1="wheel_{s}" body2="forearm_{s}"/>')
    L += ['  </contact>', '  <actuator>']
    for s in ("left", "right"):
        L.append(f'    <velocity name="wheel_{s}" joint="wheel_{s}" kv=".4" ctrlrange="-20 20" forcerange="-.5 .5"/>')
    for s in ("left", "right"):
        L.append(f'    <position name="shoulder_{s}" joint="shoulder_{s}" kp="6" kv=".12" ctrlrange="-1.75 .35" forcerange="-.3 .3"/>')
        L.append(f'    <position name="elbow_{s}" joint="elbow_{s}" kp="4" kv=".07" ctrlrange="-1.2 1.7" forcerange="-.17 .17"/>')
    L += ['  </actuator>', '  <sensor>',
          '    <gyro name="gyro" site="imu"/>', '    <accelerometer name="accel" site="imu"/>']
    for s in ("left", "right"):
        L += [f'    <jointpos name="encoder_{s}" joint="wheel_{s}"/>', f'    <jointvel name="wheel_speed_{s}" joint="wheel_{s}"/>',
              f'    <touch name="bumper_{s}" site="bump_{s}"/>']
    L += [f'    <rangefinder name="{n}" site="{n}" cutoff="{c}"/>' for n, c in
          (("cliff_front_left", .3), ("cliff_front_right", .3), ("cliff_rear", .3), ("close_range", 1.2))]
    L += ['  </sensor>', '</mujoco>', '']
    (ROOT / "unison_robot.xml").write_text("\n".join(L))


def main():
    P, B = parts(), bodies()
    for f in (ROOT / "assets/robot").glob("*.obj"):
        f.unlink()

    # MuJoCo: one OBJ per moving body and colour
    groups = {}
    for body, _, mat, mesh in P:
        m = trimesh.Trimesh(mesh.vertices, mesh.faces, process=False)
        groups.setdefault((body, mat), []).append(m)
    for (body, mat), ms in groups.items():
        m = trimesh.util.concatenate(ms)
        (ROOT / f"assets/robot/{body}_{mat}.obj").write_text(
            trimesh.exchange.obj.export_obj(m, include_normals=True, include_texture=False, header=None))

    # Browser: same frames, under one node that turns z-up into y-up
    scene = trimesh.Scene(base_frame="world")
    scene.graph.update("unison_robot", "world", matrix=trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    for name, (parent, pos, pitch) in B.items():
        T = trimesh.transformations.rotation_matrix(np.radians(pitch), [0, 1, 0])
        T[:3, 3] = pos
        scene.graph.update(name, parent or "unison_robot", matrix=T)
    pbr = {}
    for n, (h, metal, rough, glow) in MATERIALS.items():
        rgb = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        lin = [(c / 255) ** 2.2 for c in rgb]
        pbr[n] = PBRMaterial(name=n, baseColorFactor=[*(int(255 * c) for c in lin), 255], metallicFactor=metal,
                             roughnessFactor=rough, emissiveFactor=lin if glow else None)
    merged = {}
    for body, part, mat, mesh in P:
        if mat == "eyes":
            continue                      # the browser draws the face itself
        key = part if part in ("screen", "light_ring", "mast_ball") else mat
        merged.setdefault((body, key, mat), []).append(mesh)
    for (body, key, mat), ms in merged.items():
        m = ms[0] if len(ms) == 1 else trimesh.util.concatenate([trimesh.Trimesh(x.vertices, x.faces, process=False) for x in ms])
        uv = m.visual.uv if key == "screen" else None
        m.visual = trimesh.visual.TextureVisuals(uv=uv, material=pbr[mat])
        m.vertex_normals                  # make smooth normals so they are exported
        scene.add_geometry(m, node_name=f"{body}.{key}", geom_name=f"{body}.{key}", parent_node_name=body)
    (ROOT / "assets/glb/unison_robot.glb").write_bytes(scene.export(file_type="glb", include_normals=True))

    write_xml(list(groups))
    manifest = {
        "note": "Made by tools/build_robot.py. Metres, kilograms, x forward, y left, z up.",
        "total_mass": TOTAL_MASS, "wheel_radius": R_WHEEL, "track": TRACK,
        "upper_arm": UPPER, "forearm": FOREARM, "rest_forearm_deg_from_down": REST_FOREARM_DEG,
        "bodies": {n: {"parent": p, "pos": pos, "pitch_deg": a} for n, (p, pos, a) in B.items()},
        "materials": {n: dict(zip(("colour", "metallic", "roughness", "glow"), v)) for n, v in MATERIALS.items()},
        "parts": [{"body": b, "part": n, "material": mat, "min": m.bounds[0].round(4).tolist(),
                   "max": m.bounds[1].round(4).tolist()} for b, n, mat, m in P],
        "masses": [{"body": c[0], "shape": c[1], "mass": c[5]} for c in colliders()],
    }
    (ROOT / "assets/manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"{len(P)} parts, {sum(len(p[3].faces) for p in P)} triangles")


if __name__ == "__main__":
    main()
