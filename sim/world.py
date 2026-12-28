"""The simulated world: MuJoCo physics, people, props and sensors. Only this part knows the true positions."""
import math
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np

from common.grid import Grid
from common.site import BAY, FLOOR, furniture_shapes, load, NEAR, NEAR_MAX, ROOT, rot, Site, STAND
from robot.ears import GAP, RATE, SOUND
from sim.people import People, pose

DT = 0.002                 # physics step
TICK = 0.02                # one control step: 50 Hz
RAYS = 360
SEG = {"torso": ["torso", "skin", "eyes", "hair"], "uarm": ["upper_arm"], "farm": ["forearm"], "thigh": ["thigh"], "shin": ["shin", "shoe"]}
PROPS = ["low_box", "chair", "barrier", "glass", "wet", "box_b", "bag"]
LOOSE = {"low_box": 1.5, "chair": 4.0, "box_b": 3.0, "bag": 6.0}     # kg. These can be pushed; the others stand firm
STALL, FREE = .5, 27.0    # wheel motor: turning force at standstill (N m), and speed without load (rad/s)
PARTS = 5                 # people's legs move in this many small steps per tick, so that a leg pushes instead of jumping into a robot
ITEMS = ["parcel", "bottle"]
MODULES = {"tray": .09, "sign": .06, "survey": .15}
BOARD_Z = .081             # board centre when it rests on a stand
FLOORS = {"terrazzo": ".84 .82 .77", "wood": ".66 .50 .36", "tile": ".80 .83 .83", "carpet": ".28 .38 .44"}


# centre of mass and inertia of the loose things
INERTIA = {"low_box": ("0 0 .07", ".014 .022 .031"), "box_b": ("0 0 .22", ".13 .13 .09"), "chair": ("-.04 0 .42", ".33 .33 .12"), "bag": ("0 0 .26", ".19 .14 .08")}
LEGS = ("thigh_l", "thigh_r", "shin_l", "shin_r")


def rgb(h):
    return " ".join(f"{int(h[i:i+2], 16) / 255:.3f}" for i in (1, 3, 5)) + " 1"


def quat(yaw, pitch=0.0):
    cy, sy, cp, sp = math.cos(yaw / 2), math.sin(yaw / 2), math.cos(pitch / 2), math.sin(pitch / 2)
    return cy * cp, -sy * sp, cy * sp, sy * cp


def split_floor(size, pits):
    rects = [(-1.5, -1.5, size[0] + 1.5, size[1] + 1.5)]
    for a0, b0, a1, b1 in pits:
        out = []
        for x0, y0, x1, y1 in rects:
            if a0 >= x1 or a1 <= x0 or b0 >= y1 or b1 <= y0:
                out.append((x0, y0, x1, y1))
                continue
            out += [(x0, y0, a0, y1), (a1, y0, x1, y1), (a0, b1, a1, y1), (a0, y0, a1, b0)]
        rects = [r for r in out if r[2] - r[0] > .01 and r[3] - r[1] > .01]
    return rects


def board_geoms():
    """Billboard 297 x 138 x 3 mm with two real holes for the hooks (x is the thin direction)."""
    m = 'mass="%.5f" friction=".5 .005 .0001" group="0" rgba=".96 .66 .13 1"'
    parts = [((0, 0), (.115, .069)), ((.1418, 0), (.0068, .069)), ((-.1418, 0), (.0068, .069))]
    for s in (1, -1):
        parts += [((s * .125, .054), (.010, .015)), ((s * .125, -.0293), (.010, .0397))]
    area = sum(a * b for _, (a, b) in parts)
    return "".join(f'<geom type="box" size=".0015 {a} {b}" pos="0 {y} {z}" {m % (.065 * a * b / area)}/>' for (y, z), (a, b) in parts)


def camera_details(kind):
    """Parts that only the robot's camera sees, so that it meets the same plants, bins and doors as the browser view."""
    look = 'group="2" contype="0" conaffinity="0"'
    if kind == "plant":                                          # leaves; the LiDAR sees a plain cylinder of the same size
        r, out = np.random.default_rng(4), f'<geom type="cylinder" size=".18 .004" pos="0 0 .402" rgba=".25 .17 .11 1" {look}/><geom type="cylinder" size=".018 .25" pos="0 0 .62" rgba=".3 .24 .16 1" {look}/>'
        for k in range(38):
            a, up, z = r.uniform(0, 2 * np.pi), r.uniform(.2, 1.25), r.uniform(.5, .95)
            n = np.array([np.cos(a) * np.cos(up), np.sin(a) * np.cos(up), np.sin(up)])
            p = np.array([0, 0, z]) + .17 * n
            g = r.uniform(.75, 1.2)
            out += f'<geom type="ellipsoid" size=".048 .006 .17" pos="{p[0]:.3f} {p[1]:.3f} {p[2]:.3f}" zaxis="{n[0]:.3f} {n[1]:.3f} {n[2]:.3f}" rgba="{.17 * g:.2f} {.46 * g:.2f} {.21 * g:.2f} 1" {look}/>'
        return out
    if kind == "bin":                                            # dark lid with a flap
        return f'<geom type="cylinder" size=".168 .03" pos="0 0 .67" rgba=".12 .13 .14 1" {look}/><geom type="cylinder" size=".09 .004" pos="0 0 .702" rgba=".02 .02 .02 1" {look}/><geom type="cylinder" size=".163 .008" pos="0 0 .1" rgba=".07 .3 .3 1" {look}/>'
    if kind == "door":                                           # frame, handle and two panels
        return "".join(f'<geom type="box" size="{s}" pos="{p}" rgba="{c} 1" {look}/>' for s, p, c in ((".035 .034 1.05", ".485 0 1.05", ".93 .92 .88"), (".035 .034 1.05", "-.485 0 1.05", ".93 .92 .88"), (".52 .034 .035", "0 0 2.085", ".93 .92 .88"),
                       (".055 .05 .012", ".36 0 1.0", ".8 .8 .82"), (".3 .029 .36", "0 0 .5", ".58 .12 .1"), (".3 .029 .42", "0 0 1.45", ".58 .12 .1")))
    return ""


def build_xml(site, n_people):
    P = People(site, Grid(site.solid, site.clear, site.nres, .22), n_people, np.random.default_rng(1))
    A, W = [], []
    for part in ("torso", "skin", "eyes", "hair_short", "hair_long", "upper_arm", "forearm", "thigh", "shin", "shoe"):
        for k, h in {p: P.h[i] for i, p in enumerate(P.kind)}.items():
            s = h / 1.75
            A.append(f'<mesh name="{part}_{k}" file="{ROOT}/assets/people/{part}.obj" scale="{s} {s} {s}" inertia="shell"/>')
    for x0, y0, x1, y1 in split_floor(site.size, site.d["pits"]):
        W.append(f'<geom type="box" pos="{(x0+x1)/2} {(y0+y1)/2} -.05" size="{(x1-x0)/2} {(y1-y0)/2} .05" material="floor"/>')
    for x0, y0, x1, y1 in site.d["pits"]:
        for k in range(4):
            top, back = -.16 * (k + 1), y1 - .45 * k
            W.append(f'<geom type="box" pos="{(x0+x1)/2} {back-.225} {top-.4}" size="{(x1-x0)/2} .225 .4" rgba=".7 .68 .64 1"/>')
    for r in site.d["rooms"].values():                       # thin coloured floors, only to look at
        x0, y0, x1, y1 = r["rect"]
        for a0, b0, a1, b1 in split_floor(site.size, site.d["pits"]):
            a0, b0, a1, b1 = max(a0, x0), max(b0, y0), min(a1, x1), min(b1, y1)
            if a1 > a0 and b1 > b0 and r["floor"] != "terrazzo":
                W.append(f'<geom type="box" pos="{(a0+a1)/2} {(b0+b1)/2} .0004" size="{(a1-a0)/2} {(b1-b0)/2} .0004" rgba="{FLOORS[r["floor"]]} 1" '
                         'contype="0" conaffinity="0" group="2"/>')
    H = site.d["height"] / 2
    for w in site.d["walls"]:
        a, b = np.array(w[:2], float), np.array(w[2:4], float)
        v = b - a
        L, yaw = np.hypot(*v) / 2, np.arctan2(v[1], v[0])
        look = 'group="1" rgba=".7 .85 .9 .18"' if len(w) > 4 else 'material="wall"'
        W.append(f'<geom type="box" pos="{(a+b)[0]/2} {(a+b)[1]/2} {H-.3}" euler="0 0 {yaw}" size="{L+.06} .06 {H+.3}" {look}/>')
        if len(w) == 4:
            W.append(f'<geom type="box" pos="{(a+b)[0]/2} {(a+b)[1]/2} .05" euler="0 0 {yaw}" size="{L+.07} .07 .05" rgba=".06 .23 .26 1" group="2" contype="0" conaffinity="0"/>')
    for f in site.d["furniture"]:
        x, y, a = f["at"]
        W.append(f'<body pos="{x} {y} 0" euler="0 0 {np.radians(a)}">' + "".join(
            f'<geom type="{t}" pos="{c[0]} {c[1]} {c[2]}" size="{" ".join(map(str, s))}" rgba="{rgb(col)}"{' group="3"' if f["kind"] == "plant" and k else ""}/>'
            for k, (t, c, s, col) in enumerate(furniture_shapes(f))) + camera_details(f["kind"]) + "</body>")
    for x, y, a, _ in site.d["posters"]:
        W.append(f'<geom type="box" pos="{x} {y} 1.5" euler="0 0 {np.radians(a)}" size=".01 .35 .5" rgba=".96 .66 .13 1" group="2" contype="0" conaffinity="0"/>')

    def post(s, r):
        return f'<geom type="cylinder" size="{r} .21" pos="{{x}} {s} .21" rgba=".12 .48 .48 1"/>'
    for i, (x, y, a) in enumerate(site.bays):
        W.append(f'<body name="bay_{i}" pos="{x} {y} 0" euler="0 0 {a}">' +
                 "".join(post(s * BAY["post_y"], BAY["post_r"]).format(x=BAY["post_x"]) for s in (1, -1)) +
                 '<geom type="box" size=".02 .215 .10" pos="0 0 .10" rgba=".06 .23 .26 1"/>'
                 '<geom name="bay_pad_%d" type="box" size=".004 .06 .012" pos=".023 0 .047" rgba=".8 .7 .3 1" solref=".02 1"/></body>' % i)
    for k, (x, y, a) in site.stands.items():
        W.append(f'<body name="stand_{k}" pos="{x} {y} 0" euler="0 0 {a}">' +
                 "".join(post(s * STAND["post_y"], STAND["post_r"]).format(x=0) for s in (1, -1)) +
                 # sloped ledge, low front lip, back rest: the board slides forward at the bottom and leans back
                 '<geom type="box" size=".012 .085 .004" pos="0 0 .0075" euler="0 .12 0" friction=".12 .005 .0001" priority="1"/>'
                 '<geom type="box" size=".002 .085 .017" pos=".0095 0 .023" friction=".2 .005 .0001"/>'
                 '<geom type="box" size=".002 .085 .067" pos="-.0125 0 .072" euler="0 -.02 0" friction=".3 .005 .0001"/>'
                 '<geom type="box" size=".02 .215 .008" pos="-.05 0 .008" rgba=".06 .23 .26 1"/>'
                 '<geom type="box" size=".025 .02 .006" pos="-.03 0 .006" rgba=".06 .23 .26 1"/></body>')
    W.append('<geom type="box" pos="0 0 -4" size="40 40 .1" rgba="0 0 0 0"/>')       # hidden shelf for parked things
    W.append(f'<body name="board" pos="0 0 1" sleep="never"><freejoint name="board"/>{board_geoms()}</body>')
    W.append('<body name="parcel" pos="1 0 -3.8" sleep="never"><freejoint name="parcel"/><geom type="box" size=".03 .025 .02" mass=".1" rgba=".72 .52 .33 1" friction=".45 .005 .0001"/></body>')
    W.append('<body name="bottle" pos="2 0 -3.8" sleep="never"><freejoint name="bottle"/><geom type="cylinder" size=".022 .045" mass=".2" rgba=".3 .65 .8 1" friction=".45 .005 .0001"/></body>')
    chair = "".join(f'<geom type="cylinder" size=".011 .22" pos="{a} {b} .22" rgba=".2 .2 .2 1"/>' for a in (.19, -.19) for b in (.19, -.19))
    shapes = {
        "low_box": '<geom type="box" size=".20 .15 .07" pos="0 0 .07" rgba=".72 .52 .33 1"/>',
        "box_b": '<geom type="box" size=".22 .22 .30" pos="0 0 .30" rgba=".72 .52 .33 1"/>',
        "chair": chair + '<geom type="box" size=".21 .21 .015" pos="0 0 .45" rgba=".85 .45 .2 1"/><geom type="box" size=".015 .2 .2" pos="-.2 0 .7" rgba=".85 .45 .2 1"/>',
        "barrier": '<geom type="box" size=".05 1.45 .28" pos="0 0 .36" rgba=".9 .3 .2 1"/><geom type="box" size=".2 .04 .05" pos="0 1.2 .05"/><geom type="box" size=".2 .04 .05" pos="0 -1.2 .05"/>',
        "glass": '<geom type="box" size=".01 .6 1.05" pos="0 0 1.05" group="1" rgba=".7 .85 .9 .18"/>',
        "bag": '<geom type="box" size=".10 .16 .235" pos="0 0 .29" rgba=".13 .30 .62 1"/><geom type="cylinder" size=".10 .16" pos="0 0 .525" euler="1.5708 0 0" rgba=".13 .30 .62 1"/>'       # a forgotten suitcase
               + "".join(f'<geom type="box" size=".004 .012 .21" pos="{x} {y} .30" rgba=".09 .21 .45 1"/>' for x in (.102, -.102) for y in (-.11, -.055, 0, .055, .11))
               + "".join(f'<geom type="cylinder" size=".03 .015" pos="0 {y} .03" euler="1.5708 0 0" rgba=".1 .1 .1 1"/><geom type="cylinder" size=".007 .12" pos="0 {.7 * y} .74" rgba=".75 .75 .78 1"/>' for y in (.12, -.12))
               + '<geom type="capsule" size=".014 .085" pos="0 0 .86" euler="1.5708 0 0" rgba=".1 .1 .1 1"/>',
        "wet": '<geom type="cylinder" size=".7 .0004" pos="0 0 .0004" rgba=".55 .75 .9 .5" friction=".12 .001 .0001" priority="3"/>'}
    for j, k in enumerate(PROPS):
        if k in LOOSE:                                       # its weight is spread over its shapes
            W.append(f'<body name="prop_{k}" pos="{4 + j} 0 -3.89"><freejoint name="{k}"/><inertial pos="{INERTIA[k][0]}" mass="{LOOSE[k]}" diaginertia="{INERTIA[k][1]}"/>{shapes[k].replace("<geom ", '<geom friction=".4 .005 .0001" priority="1" ')}</body>')
        else:
            W.append(f'<body name="prop_{k}" mocap="true" pos="0 0 -9">{shapes[k]}</body>')
    for i in range(n_people):
        L, k, s = P.look[i], P.kind[i], P.h[i] / 1.75
        col = {"torso": L["shirt"], "skin": L["skin"], "eyes": "#1A1A1A", "hair": L["hair"], "upper_arm": L["shirt"], "forearm": L["skin"],
               "thigh": L["trousers"], "shin": L["trousers"], "shoe": "#F2F2F2" if i % 3 else "#2A2A2A"}
        solid = {"thigh": (.062, .19, -.21), "shin": (.046, .17, -.2)}
        for seg in LEGS:                     # physics and LiDAR need only the legs; the camera draws the rest itself
            b = seg.split("_")[0]
            g = "".join(f'<geom type="mesh" mesh="{"hair_" + L["style"] if q == "hair" else q}_{k}" rgba="{rgb(col[q])}" group="2" contype="0" conaffinity="0"/>' for q in SEG[b])
            if b in solid:
                r, h, z = (v * s for v in solid[b])
                g += f'<geom type="capsule" size="{r} {h-r}" pos="0 0 {z}" group="3" contype="2" conaffinity="0" rgba="1 0 0 0.3"/>'
                if b == "shin":
                    g += f'<geom type="box" size="{.12*s} {.045*s} {.03*s}" pos="{.045*s} 0 {-.42*s}" group="3" contype="2" conaffinity="0" rgba="1 0 0 0.3"/>'
            W.append(f'<body name="p{i}_{seg}" mocap="true" pos="0 0 -9">{g}</body>')
    cx, cy = site.size / 2
    return f"""<mujoco model="unison_world"><compiler angle="radian" autolimits="true"/>
<option timestep="{DT}" integrator="implicitfast" cone="elliptic" impratio="5"/>
<size memory="64M"/>
<visual><headlight ambient=".45 .45 .45" diffuse=".35 .35 .35" specular="0 0 0"/><quality shadowsize="2048" offsamples="2"/>
<global offwidth="1280" offheight="1280"/><map znear=".003" zfar="8"/></visual>
<asset><texture name="sky" type="skybox" builtin="gradient" rgb1=".93 .95 .96" rgb2=".85 .88 .9" width="64" height="384"/>
<texture name="tile" type="2d" builtin="checker" rgb1=".84 .82 .77" rgb2=".81 .79 .74" width="128" height="128"/>
<material name="floor" texture="tile" texrepeat="1 1" texuniform="true" reflectance="0"/>
<material name="wall" rgba=".95 .93 .88 1"/>{''.join(A)}</asset>
<worldbody><light name="sun" pos="{cx} {cy} 9" dir=".25 .2 -1" directional="true" diffuse=".45 .44 .40" castshadow="false"/>{''.join(W)}</worldbody></mujoco>"""


class World:
    def __init__(self, site_name, robots=5, people=20, seed=7, cfg=None):
        self.cfg = cfg or load("team")
        self.site = Site(site_name)
        self.n = robots
        self.rng = np.random.default_rng(seed)
        self.max_people = max(people, 1)
        spec = mujoco.MjSpec.from_string(build_xml(self.site, self.max_people))
        for i in range(robots):
            child = mujoco.MjSpec.from_file(str(ROOT / "unison_robot.xml"))
            self._add_module(child)
            if self.cfg.get("design", {}).get("front_glides"):
                for s in (.06, -.06):
                    child.body("base").add_geom(name=f"glide_{s}", type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[.010, 0, 0], pos=[.072, s, .0125], mass=.002,
                                                group=3, contype=1, conaffinity=3, friction=[.08, .001, .0001], priority=1)
            f = spec.worldbody.add_frame()
            f.attach_body(child.body("base"), f"r{i}_", "")
        self.m = m = spec.compile()
        m.opt.enableflags |= mujoco.mjtEnableBit.mjENBL_SLEEP          # things that lie still cost no time until something touches them
        self.d = d = mujoco.MjData(m)
        self.grid = Grid(self.site.solid, self.site.clear, self.site.nres, .22)
        self.people = People(self.site, self.grid, self.max_people, np.random.default_rng(seed + 1))
        ref = People(self.site, self.grid, self.max_people, np.random.default_rng(1))
        self.people.h, self.people.kind, self.people.look, self.people.gait = ref.h, ref.kind, ref.look, ref.gait
        self.people.set_active(people)
        jn = lambda i, j: m.joint(f"r{i}_{j}")
        self.base = [m.body(f"r{i}_base").id for i in range(robots)]
        self.rq = [jn(i, "root").qposadr[0] for i in range(robots)]
        self.rv = [jn(i, "root").dofadr[0] for i in range(robots)]
        self.jq = [{j: jn(i, j).qposadr[0] for j in ("wheel_left", "wheel_right", "shoulder_left", "elbow_left", "shoulder_right", "elbow_right")} for i in range(robots)]
        self.jv = [{j: jn(i, j).dofadr[0] for j in self.jq[i]} for i in range(robots)]
        self.act = [{j: m.actuator(f"r{i}_{j}").id for j in self.jq[i]} for i in range(robots)]
        self.sen = [{s: m.sensor(f"r{i}_{s}").adr[0] for s in ("gyro", "accel", "bumper_left", "bumper_right", "cliff_front_left", "cliff_front_right", "cliff_rear")} for i in range(robots)]
        self.sid = [{s: m.site(f"r{i}_{s}").id for s in ("scan", "close_range", "charge", "floor_ahead")} for i in range(robots)]
        self.pm = [[m.body(f"p{i}_{s}").mocapid[0] for s in LEGS] for i in range(self.max_people)]
        self.upper = []                                              # what the camera adds to each person: (part, mesh, colour)
        for i in range(self.max_people):
            L, k = self.people.look[i], self.people.kind[i]
            col = {"torso": L["shirt"], "skin": L["skin"], "eyes": "#1A1A1A", "hair": L["hair"], "upper_arm": L["shirt"], "forearm": L["skin"]}
            self.upper.append([(s, m.mesh(f"{'hair_' + L['style'] if q == 'hair' else q}_{k}").id, np.array(rgb(col[q]).split(), float).astype(np.float32))
                               for s in ("torso", "uarm_l", "uarm_r", "farm_l", "farm_r") for q in SEG[s.split("_")[0]]])
        self.shown = np.full((self.max_people, 6), np.nan)
        self.prop = {k: m.body(f"prop_{k}").mocapid[0] for k in PROPS if k not in LOOSE}
        self.free = {k: m.joint(k).qposadr[0] for k in ("board", *ITEMS, *LOOSE)}
        self.legs = np.array(self.pm).ravel()
        self.goal = [d.mocap_pos[self.legs].copy(), d.mocap_quat[self.legs].copy()]          # where the legs are at the end of this tick
        self.modbody = [m.body(f"r{i}_module").id for i in range(robots)]
        self.modgeoms = [{k: [g for g in range(m.ngeom) if m.geom_bodyid[g] == self.modbody[i] and m.geom(g).name.split("_", 1)[1].startswith(k)] for k in MODULES} for i in range(robots)]
        a = np.arange(RAYS) * 2 * np.pi / RAYS
        self.ray_local = np.c_[np.cos(a), np.sin(a), np.zeros(RAYS)]
        self.near_local = np.c_[np.cos(NEAR), np.sin(NEAR), np.zeros(len(NEAR))]
        b = np.c_[FLOOR - [.037, 0], np.full(3, -.300)]
        self.floor_local = b / np.linalg.norm(b, axis=1)[:, None]
        self.mast = [[jn(i, f"mast_{a}").qposadr[0] for a in ("roll", "pitch")] for i in range(robots)]
        r = self.rng
        self.wheel_scale = 1 + r.normal(0, .004, (robots, 2))        # each wheel is a little different
        self.gyro_bias = r.normal(0, .004, robots)
        self.enc = np.zeros((robots, 2))
        self.battery = np.full(robots, 1.0)
        self.power = np.zeros(robots)
        self.estop = np.zeros(robots, bool)
        self.fault = [set() for _ in range(robots)]                  # broken sensors, for the trouble maker
        self.module = [None] * robots
        self._bays = [tuple(map(float, b)) for b in self.site.bays]
        self.voice = None                                            # (x, y, until): someone who calls out
        self.t, self.k = 0.0, 0
        for i in range(robots):
            self.place(i, *self.dock_pose(i))
            self.set_module(i, None)
        self.put_board(self.site.d["board_on"])
        self._pose_people()
        d.mocap_pos[self.legs], d.mocap_quat[self.legs] = self.goal
        mujoco.mj_forward(m, d)
        self.events = []

    @staticmethod
    def _add_module(child):
        """Clip-on parts at the front. Only one is switched on at a time."""
        base = child.body("base")
        mod = base.add_body(name="module", pos=[0, 0, 0])
        box = mujoco.mjtGeom.mjGEOM_BOX

        def g(name, size, pos, rgba):
            mod.add_geom(name=name, type=box, size=size, pos=pos, rgba=rgba, mass=.0001, group=0, friction=[.45, .005, .0001])
        c = [.12, .48, .48, 1]
        g("tray_plate", [.05, .085, .002], [.123, 0, .100], c)
        for n, s, p in (("tray_front", [.002, .085, .010], [.173, 0, .108]), ("tray_back", [.002, .085, .010], [.075, 0, .108]),
                        ("tray_l", [.05, .002, .010], [.123, .085, .108]), ("tray_r", [.05, .002, .010], [.123, -.085, .108])):
            g(n, s, p, c)
        g("sign_plate", [.003, .080, .024], [.082, 0, .101], [1, 1, .98, 1])
        g("survey_box", [.025, .045, .020], [.100, 0, .101], [.05, .23, .26, 1])
        g("survey_probe", [.004, .004, .012], [.100, .03, .130], [.96, .66, .13, 1])

    def grid_for_robots(self):
        """The robots share one planning map, separate from the one the people use."""
        if not hasattr(self, "_rgrid"):
            self._rgrid = Grid(self.site.solid, self.site.clear, self.site.nres)
        return self._rgrid

    def dock_pose(self, i):
        x, y, a = self.site.bays[i % len(self.site.bays)]
        return x + (.027 + .101) * np.cos(a), y + (.027 + .101) * np.sin(a), a

    # ---- the world can be changed by the operator and by tests ----
    def place(self, i, x, y, yaw):
        q, v = self.rq[i], self.rv[i]
        self.d.qpos[q:q + 7] = [x, y, .0005, *quat(yaw)]
        self.d.qvel[v:v + 6] = 0
        for j in self.jq[i]:
            self.d.qpos[self.jq[i][j]] = 0
            self.d.qvel[self.jv[i][j]] = 0
        for a in ("roll", "pitch"):
            j = self.m.joint(f"r{i}_mast_{a}")
            self.d.qpos[j.qposadr[0]] = self.d.qvel[j.dofadr[0]] = 0
        mujoco.mj_kinematics(self.m, self.d)

    def set_module(self, i, kind):
        for k, gs in self.modgeoms[i].items():
            on = k == kind
            for g in gs:
                self.m.geom_contype[g] = self.m.geom_conaffinity[g] = int(on)
                self.m.geom_rgba[g, 3] = float(on)
        self.m.body_mass[self.modbody[i]] = MODULES.get(kind, 1e-4)
        self.m.body_ipos[self.modbody[i]] = [.12 if kind == "tray" else .09, 0, .1]
        self.m.body_inertia[self.modbody[i]] = np.array([1, 1, 1]) * max(MODULES.get(kind, 0) * 1.5e-3, 1e-7)
        mujoco.mj_setConst(self.m, mujoco.MjData(self.m))
        self.module[i] = kind

    def put_item(self, item, i):
        """The operator puts something on the tray by hand."""
        q = self.free[item]
        x, y, a = self.truth(i)
        o = rot(a) @ np.array([.113, .03 if item == "parcel" else -.03])
        z = self.d.qpos[self.rq[i] + 2] + .102 + (.021 if item == "parcel" else .046)
        self._free(q, x + o[0], y + o[1], z, a)

    def take_item(self, item):
        self._free(self.free[item], 1 + ITEMS.index(item), 0, -3.85, 0)

    def put_board(self, stand):
        x, y, a = self.site.stands[stand]
        q = self.free["board"]                                        # leaning back a little, as a person would put it
        self._free(q, x - .003 * np.cos(a), y - .003 * np.sin(a), BOARD_Z + .001, a)
        self.d.qpos[q + 3:q + 7] = quat(a, -.10)

    def _free(self, q, x, y, z, a):
        self.d.qpos[q:q + 7] = [x, y, z, *quat(a)]
        v = self.m.jnt_dofadr[np.flatnonzero(self.m.jnt_qposadr == q)[0]]
        self.d.qvel[v:v + 6] = 0
        self.d.tree_asleep[self.m.dof_treeid[v]] = -(1 + mujoco.mjMINAWAKE)      # wake up

    def set_prop(self, name, x=None, y=0, yaw=0):
        if name in LOOSE:
            if x is None:
                self._free(self.free[name], 4 + PROPS.index(name), 0, -3.89, 0)
            else:
                self._free(self.free[name], x, y, .001, np.radians(yaw))
            return
        k = self.prop[name]
        self.d.mocap_pos[k] = [0, 0, -9] if x is None else [x, y, 0]
        self.d.mocap_quat[k] = quat(np.radians(yaw))

    def prop_at(self, name):
        """Position and turn of a prop, or None while it is put away."""
        if name in LOOSE:
            q = self.d.qpos[self.free[name]:self.free[name] + 7]
            return None if q[2] < -2 else q
        k = self.prop[name]
        return None if self.d.mocap_pos[k][2] < -5 else np.r_[self.d.mocap_pos[k], self.d.mocap_quat[k]]

    def push(self, i, fx, fy, fz=0.0):
        self.d.xfrc_applied[self.base[i], :3] = [fx, fy, fz]

    # ---- true positions: only for drawing and for scoring tests ----
    def truth(self, i):
        b = self.base[i]
        M = self.d.xmat[b]
        return np.array([self.d.xpos[b][0], self.d.xpos[b][1], np.arctan2(M[3], M[0])])

    def speed(self, i):
        v = self.rv[i]
        return float(np.hypot(*self.d.qvel[v:v + 2]))

    def tilt(self, i):
        return float(np.degrees(np.arccos(np.clip(self.d.xmat[self.base[i]][8], -1, 1))))

    # ---- sensors ----
    def lidar(self, i):
        """One turn of the YDLIDAR X2: 360 ranges, 0 = nothing seen. It cannot see glass."""
        s = self.sid[i]["scan"]
        M = self.d.site_xmat[s].reshape(3, 3)
        dist, gid = np.zeros(RAYS), np.zeros(RAYS, np.int32)
        groups = np.array([1, 0, 0, 1, 0, 0], np.uint8)
        mujoco.mj_multiRay(self.m, self.d, self.d.site_xpos[s], (self.ray_local @ M.T).ravel(), groups, 1, self.base[i], gid, dist, None, RAYS, 8.0)
        r = self.rng
        ok = (dist > .10) & (dist < 8.0) & (r.random(RAYS) > .01)
        out = np.where(ok, dist + r.normal(0, .004 + .008 * np.maximum(dist, 0) / 2, RAYS), 0)
        out[176:185] = 0                                              # the robot's own mast hides this slice
        if "lidar" in self.fault[i]:
            out[:] = 0
        return out.astype(np.float32)

    def close_range(self, i):
        """Low front depth sensor, 4.6 cm above the floor: 31 directions over 150 degrees, up to 2 m. We assume a type that also sees glass."""
        return self._rays(i, "close_range", self.near_local, NEAR_MAX)

    def floor_ahead(self, i):
        """Three beams from the forehead to the floor 0.4 m in front of the bumper. A long reading means: no floor."""
        return self._rays(i, "floor_ahead", self.floor_local, 1.5)

    def _rays(self, i, name, local, far):
        n, s = len(local), self.sid[i][name]
        M = self.d.xmat[self.base[i]].reshape(3, 3)
        dist, gid = np.zeros(n), np.zeros(n, np.int32)
        groups = np.array([1, 1, 0, 1, 0, 0], np.uint8)
        mujoco.mj_multiRay(self.m, self.d, self.d.site_xpos[s], (local @ M.T).ravel(), groups, 1, self.base[i], gid, dist, None, n, far)
        out = np.where((dist > 0) & (dist < far), dist + self.rng.normal(0, .004, n), far)
        return np.full(n, far) if name in self.fault[i] else out

    def fast_sensors(self, i):
        """What the robot reads 50 times a second."""
        s, sd, r = self.sen[i], self.d.sensordata, self.rng
        cliff = np.array([sd[s[k]] for k in ("cliff_front_left", "cliff_front_right", "cliff_rear")])
        cliff = np.where((cliff < 0) | (cliff > .3), .3, cliff) + r.normal(0, .001, 3)
        q, v = self.jq[i], self.jv[i]
        return dict(
            enc=np.round(self.enc[i] / (2 * np.pi) * 1320) / 1320 * 2 * np.pi,
            gyro=sd[s["gyro"]:s["gyro"] + 3] + r.normal(0, .004, 3) + [0, 0, self.gyro_bias[i]],
            accel=sd[s["accel"]:s["accel"] + 3] + r.normal(0, .05, 3),
            cliff=np.full(3, .3) if "cliff" in self.fault[i] else cliff,
            near=self.close_range(i), near_ok="close_range" not in self.fault[i], floor=self.floor_ahead(i),
            bumper=np.array([sd[s["bumper_left"]] > .5, sd[s["bumper_right"]] > .5]),
            estop=bool(self.estop[i]), battery=float(self.battery[i]), power=float(self.power[i]), charging=self.contact(i),
            loud=self.loud(i), arms=np.array([self.d.qpos[q[j]] for j in ("shoulder_left", "elbow_left", "shoulder_right", "elbow_right")]))

    def loud(self, i):
        """How loud a voice is at the robot. 1 = someone speaking one metre away."""
        return 0.0 if self.voice is None or self.t > self.voice[2] else float(1 / max(np.hypot(*(self.truth(i)[:2] - self.voice[:2])), .5))

    def hear(self, i, n=4800):
        """0.1 s of sound from both microphones, with room noise and two echoes from other directions."""
        r, x, y, a = self.rng, *self.truth(i)
        out = r.normal(0, .06, (2, n))
        if self.loud(i):
            f = np.fft.rfftfreq(n, 1 / RATE)
            S = np.fft.rfft(np.convolve(r.normal(0, 1, n), np.ones(6) / 6, "same"))       # voice-like: more low tones
            b = np.arctan2(self.voice[1] - y, self.voice[0] - x) - a
            for ang, gain in ((b, 1), (r.uniform(-np.pi, np.pi), .25), (r.uniform(-np.pi, np.pi), .25)):
                late = r.uniform(.004, .02) * (gain < 1)
                for k, side in enumerate((1, -1)):
                    out[k] += np.fft.irfft(S * np.exp(-2j * np.pi * f * (late - side * GAP / 2 * np.sin(ang) / SOUND)), n) * gain * self.loud(i)
        return out

    def contact(self, i):
        """True when both charging contacts really touch a bay."""
        x, y, _ = self.d.site_xpos[self.sid[i]["charge"]].tolist()
        yaw = None
        for bx, by, a in self._bays:
            u, v = x - bx, y - by
            if u * u + v * v < .01:                                   # near this bay: look closely
                yaw = self.truth(i)[2] if yaw is None else yaw
                c, s = math.cos(a), math.sin(a)
                if abs(c * v - s * u) < .022 and c * u + s * v < .031 and abs((yaw - a + math.pi) % (2 * math.pi) - math.pi) < .12:
                    return True
        return False

    def env_at(self, i, kind):
        """Survey sensor reading at the robot (a made-up but smooth pattern of the building)."""
        x, y, _ = self.truth(i)
        W, H = self.site.size
        v = {"temperature": 24 + 3.5 * np.exp(-((x - .3 * W) ** 2 + (y - .15 * H) ** 2) / 9) + 1.2 * np.sin(x / 3),
             "air": 520 + 380 * np.exp(-((x - .2 * W) ** 2 + (y - .4 * H) ** 2) / 12),
             "wifi": -38 - 2.6 * np.hypot(x - 4.3, y - .9 * H)}[kind]
        return float(v + self.rng.normal(0, abs(v) * .004))

    # ---- moving forward in time ----
    def command(self, i, left, right, arms=None):
        """Wheel speeds in rad/s and arm angles. Called by the safety controller's output only."""
        a = self.act[i]
        dead = self.battery[i] <= 0
        self.d.ctrl[a["wheel_left"]] = 0 if dead else left * self.wheel_scale[i][0]
        self.d.ctrl[a["wheel_right"]] = 0 if dead else right * self.wheel_scale[i][1]
        if arms is not None:
            for j, v in zip(("shoulder_left", "elbow_left", "shoulder_right", "elbow_right"), arms):
                self.d.ctrl[a[j]] = v

    def _pose_people(self):
        P, (pos, turn) = self.people, self.goal
        for i in range(self.max_people):
            ids = range(4 * i, 4 * i + 4)
            if not P.active[i]:
                if pos[4 * i][2] > -5:
                    pos[4 * i:4 * i + 4] = [0, 0, -9]
                    self.shown[i] = np.nan
                continue
            now = (P.p[i][0], P.p[i][1], P.yaw[i], P.phase[i], P.speed[i], 1)
            if np.abs(self.shown[i] - now).max() < 1e-4:              # stands still
                continue
            self.shown[i] = now
            J, x0, y0, yaw = pose(P.h[i], P.phase[i], P.speed[i], P.hand[i], P.gait[i]), *map(float, now[:3])
            c, s_ = math.cos(yaw), math.sin(yaw)
            for k, s in zip(ids, LEGS):
                x, y, z, pitch = J[s]
                pos[k] = x0 + c * x - s_ * y, y0 + s_ * x + c * y, z
                q = quat(yaw, pitch)
                turn[k] = q if sum(a * b for a, b in zip(q, turn[k])) >= 0 else [-v for v in q]

    def tick(self):
        """Advance 20 ms."""
        d = self.d
        self.people.step(TICK, [self.truth(i) for i in range(self.n)])
        p0, q0 = d.mocap_pos[self.legs], d.mocap_quat[self.legs]
        self._pose_people()
        dp, dq = self.goal[0] - p0, self.goal[1] - q0
        far = np.abs(dp).max(1) > .3                                  # somebody was put in another place
        p0[far], dp[far] = self.goal[0][far], 0
        for i in range(self.n):                                       # a motor is strong when it turns slowly and weak when it turns fast
            for j in ("wheel_left", "wheel_right"):
                w = d.qvel[self.jv[i][j]] / (FREE * (.88 + .12 * self.battery[i]))
                self.m.actuator_forcerange[self.act[i][j]] = -STALL * min(1, max(0, 1 + w)), STALL * min(1, max(0, 1 - w))
        for s in range(1, PARTS + 1):
            d.mocap_pos[self.legs], d.mocap_quat[self.legs] = p0 + dp * (s / PARTS), q0 + dq * (s / PARTS)
            mujoco.mj_step(self.m, d, round(TICK / DT / PARTS))
        self.t += TICK
        self.k += 1
        B = self.cfg["battery"]
        for i in range(self.n):
            w = np.array([self.d.qvel[self.jv[i][j]] for j in ("wheel_left", "wheel_right")])
            self.enc[i] += w * TICK
            tau = np.array([self.d.actuator_force[self.act[i][j]] for j in ("wheel_left", "wheel_right")])
            arm = sum(abs(self.d.actuator_force[self.act[i][j]]) for j in ("shoulder_left", "elbow_left", "shoulder_right", "elbow_right"))
            self.power[i] = B["base_w"] + np.abs(tau * w).sum() / .4 + 12 * np.abs(tau).sum() + 8 * arm
            net = B["charger_w"] - self.power[i] if self.contact(i) else -self.power[i]
            self.battery[i] = np.clip(self.battery[i] + net * TICK / 3600 / B["capacity_wh"] * B["fast_forward"], 0, 1)
