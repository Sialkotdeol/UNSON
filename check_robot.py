"""Quick check of the robot model. Run: .venv/bin/python check_robot.py [--pictures]"""
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np

ROOT = Path(__file__).resolve().parent
m = mujoco.MjModel.from_xml_path(str(ROOT / "test_robot.xml"))
R, TRACK = 0.0325, 0.2604
ok_all = True


def report(name, ok, text):
    global ok_all
    ok_all &= bool(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {text}")


def tilt(d): return np.degrees(np.arccos(np.clip(d.body("base").xmat[8], -1, 1)))


def fresh(settle=0.5):
    d = mujoco.MjData(m)
    run(d, settle)
    return d


def run(d, seconds, v=0.0, w=0.0):
    """Hold a forward speed v (m/s) and turning speed w (rad/s). Returns the largest tilt."""
    worst = 0
    for _ in range(round(seconds / m.opt.timestep)):
        d.actuator("wheel_left").ctrl = (v - w * TRACK / 2) / R
        d.actuator("wheel_right").ctrl = (v + w * TRACK / 2) / R
        mujoco.mj_step(m, d)
        worst = max(worst, tilt(d))
    return worst


def ramp(d, v0, v1, acc):
    n = max(1, round(abs(v1 - v0) / acc / 0.02))
    return max(run(d, 0.02, v) for v in np.linspace(v0, v1, n))


# 1. Size and weight
d = fresh()
mass = m.body_subtreemass[m.body("base").id]
scan = d.site("scan").xpos[2]
look = [g for g in range(m.ngeom) if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH]
top = 0
for g in look:
    k = m.geom_dataid[g]
    v = m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]]
    top = max(top, (v @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g])[:, 2].max())
report("1 size and weight", abs(mass - 3.30) < .01 and abs(scan - .34) < .003 and abs(top - .40) < .005,
       f"{mass:.3f} kg, LiDAR plane {scan:.3f} m, mast tip {top:.3f} m")

# 2. Stands still
p0 = d.body("base").xpos.copy()
t = run(d, 5)
moved = np.linalg.norm(d.body("base").xpos - p0) * 1000
report("2 stands still", moved < 2 and t < 1, f"moved {moved:.2f} mm in 5 s, tilt {t:.2f} deg")

# 3. Drives at cruise speed, then brakes, without tipping
d = fresh()
t = ramp(d, 0, .45, .5)
x0 = d.body("base").xpos.copy()
t = max(t, run(d, 4, .45))
dist = d.body("base").xpos - x0
x1 = d.body("base").xpos[0]
t = max(t, ramp(d, .45, 0, .8), run(d, .5))
stop = d.body("base").xpos[0] - x1
report("3 drives and brakes", abs(dist[0] / 4 - .45) < .02 and abs(dist[1]) < .03 and t < 3,
       f"{dist[0]/4:.3f} m/s, drift {abs(dist[1])*1000:.1f} mm, stops in {stop:.3f} m, tilt {t:.2f} deg")

# 4. Turns on the spot
d = fresh()
turned, last = 0, 0
for _ in range(200):
    run(d, .02, 0, np.pi / 2)
    M = d.body("base").xmat
    yaw = np.arctan2(M[3], M[0])
    turned += (yaw - last + np.pi) % (2 * np.pi) - np.pi
    last = yaw
slide = np.linalg.norm(d.body("base").xpos[:2]) * 1000
report("4 turns on the spot", abs(np.degrees(turned) - 360) < 20 and slide < 20,
       f"{np.degrees(turned):.0f} deg of 360 asked, moved {slide:.1f} mm")

# 5. Arms follow the billboard lift path (formula from the brief), inside the motor limits
d = fresh()


def pose(u):
    a = 49.8 - .2 * u + .0065 * u * u
    b = 79.7 + .8 * u - .0036 * u * u
    for s in ("left", "right"):
        d.actuator(f"shoulder_{s}").ctrl = np.radians(-a)
        d.actuator(f"elbow_{s}").ctrl = np.radians(a - b + 95)


pose(-3)
run(d, 1.5)
path, effort = [], 0
for u in np.linspace(-3, 52, 80):
    pose(u)
    run(d, .02)
    path.append(d.site("hook_left").xpos - d.body("base").xpos)
    effort = max(effort, *(abs(d.actuator(f"{j}_{s}").force[0]) / lim
                           for j, lim in (("shoulder", .3), ("elbow", .17)) for s in ("left", "right")))
run(d, .5)
path.append(d.site("hook_left").xpos - d.body("base").xpos)
path = np.array(path)
rise, sway = np.ptp(path[:, 2]) * 1000, np.ptp(path[:, 0]) * 1000
report("5 arm lift path", abs(rise - 55) < 4 and sway < 4 and effort < .9,
       f"hook rises {rise:.1f} mm of 55, sways {sway:.1f} mm, uses {effort*100:.0f}% of motor limit, no load")

# 6. Braking reserve: it must not nod at the hardest stop the safety controller uses (0.95 m/s2), with some room to spare
FOLD = {"shoulder": .3, "elbow": -1.0}


def nod(acc):
    e = fresh()
    for j, a in FOLD.items():
        for s in ("left", "right"):
            e.actuator(f"{j}_{s}").ctrl = a
    ramp(e, 0, .5, .5)
    run(e, .5, .5)
    return max(ramp(e, .5, 0, acc), run(e, .6))


limit = max([a for a in np.arange(.8, 1.7, .1) if nod(a) < 1.5], default=0)
report("6 braking reserve", limit >= 1.2, f"no nodding up to {limit:.1f} m/s2")

# 7. The mast bends when it is hit, and springs back
e = fresh()
for _ in range(100):
    e.body("mast").xfrc_applied[:3] = [0, .4, 0]
    mujoco.mj_step(m, e)
bent = abs(np.degrees(e.joint("mast_roll").qpos[0]))
e.body("mast").xfrc_applied[:] = 0
run(e, 2)
back = abs(np.degrees(e.joint("mast_roll").qpos[0]))
report("7 mast bends", bent > 15 and back < 1, f"bends {bent:.0f} deg with 40 g of push, {back:.1f} deg after 2 s")

if "--pictures" in sys.argv:
    from PIL import Image
    out = ROOT / "results/phase0"
    r = mujoco.Renderer(m, 1000, 1000)
    opt = mujoco.MjvOption()
    opt.flags[mujoco.mjtVisFlag.mjVIS_RANGEFINDER] = False

    def shoot(name, d, az, el, dist, look=(0, 0, .19)):
        cam = mujoco.MjvCamera()
        cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = look, dist, az, el
        r.update_scene(d, cam, opt)
        Image.fromarray(r.render()).save(out / f"{name}.png")

    arms = d
    rest = fresh()
    shoot("front", rest, 205, -12, .95)
    shoot("back", rest, 35, -18, .95)
    shoot("arms", arms, 140, -10, .8, (0.03, 0, .17))
    opt.geomgroup[2], opt.geomgroup[3] = 0, 1
    shoot("physics_shapes", rest, 205, -12, .95)
    print("pictures in", out.relative_to(ROOT))

print("\nAll 7 checks passed" if ok_all else "\nSome checks FAILED")
sys.exit(not ok_all)
