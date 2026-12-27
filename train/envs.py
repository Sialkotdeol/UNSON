"""Practice worlds for the AI: many copies of a simple robot on the graphics card (MuJoCo Warp).

Each copy gets its own mass, friction, motor strength, sensor noise and delay, so the result does not depend on one exact robot.
Every env has: obs() -> numbers in, step(action) -> reward, done. One step is 0.1 s.
"""
import mujoco
import mujoco_warp as mjw
import numpy as np
import warp as wp

wp.config.quiet = True
R, L, SUB = .0325, .2604, 20                 # wheel radius, track, physics steps per decision (5 ms each)
SECTORS, REACH = 48, 3.5
wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi

XML = f"""<mujoco><option timestep=".005" iterations="12" ls_iterations="20" integrator="implicitfast"/><worldbody>
<geom type="plane" size="0 0 1"/><body name="base"><freejoint/><inertial pos="-.017 0 .12" mass="2.95" diaginertia=".03 .025 .022"/>
<geom name="caster" type="sphere" size=".014" pos="-.08 0 .014" friction=".03 .001 .0001" priority="1"/>
{''.join(f'<body pos="0 {s * L / 2} {R}"><joint name="{n}" axis="0 1 0" damping=".002" armature=".0006" frictionloss=".01"/><geom name="{n}" type="ellipsoid" size="{R} .012 {R}" mass=".13" condim="4" friction="1 .003 .0001" priority="1"/></body>' for n, s in (("left", 1), ("right", -1)))}
</body></worldbody><actuator>{''.join(f'<velocity joint="{n}" kv=".4" ctrlrange="-20 20" forcerange="-.5 .5"/>' for n in ("left", "right"))}</actuator></mujoco>"""


class Robots:
    """n simple robots, one per world, with the smooth speed changes of the safety controller."""
    def __init__(self, n, seed=0):
        self.n, self.rng = n, np.random.default_rng(seed)
        self.mj = mujoco.MjModel.from_xml_string(XML)
        self.m = mjw.put_model(self.mj, batch_sizes=dict(body_mass=n, geom_friction=n, actuator_gainprm=n, actuator_biasprm=n))
        self.m.opt.warn_overflow &= ~mjw.OverflowType.LS_ITERATIONS        # good enough for practice, and very noisy
        self.d = mjw.make_data(self.mj, nworld=n, nconmax=12, njmax=48)
        self.q0 = np.array(self.mj.qpos0, np.float32)
        self.v, self.w = np.zeros(n), np.zeros(n)
        self.vary()

    def vary(self):
        n, u = self.n, self.rng.uniform
        mass = np.tile(self.mj.body_mass, (n, 1))
        mass[:, 1] *= u(.85, 1.25, n)
        fr = np.tile(self.mj.geom_friction, (n, 1, 1))
        fr[:, 2:, 0] *= u(.4, 1.1, (n, 1))
        g, b, k = np.tile(self.mj.actuator_gainprm, (n, 1, 1)), np.tile(self.mj.actuator_biasprm, (n, 1, 1)), u(.7, 1.2, (n, 2))
        g[:, :, 0] *= k
        b[:, :, 2] *= k
        self.m.body_mass.assign(mass.astype(np.float32))
        self.m.geom_friction.assign(fr.astype(np.float32))
        self.m.actuator_gainprm.assign(g.astype(np.float32))
        self.m.actuator_biasprm.assign(b.astype(np.float32))

    def place(self, ids, pose):
        q, v = self.d.qpos.numpy().copy(), self.d.qvel.numpy().copy()
        q[ids], v[ids] = self.q0, 0
        q[ids, 0], q[ids, 1], q[ids, 3], q[ids, 6] = pose[:, 0], pose[:, 1], np.cos(pose[:, 2] / 2), np.sin(pose[:, 2] / 2)
        self.d.qpos.assign(q)
        self.d.qvel.assign(v)
        self.v[ids] = self.w[ids] = 0
        self.read()

    def read(self):
        q, v = self.d.qpos.numpy(), self.d.qvel.numpy()
        yaw = 2 * np.arctan2(q[:, 6], q[:, 3])
        self.p = np.c_[q[:, 0], q[:, 1], wrap(yaw)].astype(float)
        self.vel = v[:, 0] * np.cos(yaw) + v[:, 1] * np.sin(yaw)
        self.turn = v[:, 5].astype(float)

    def drive(self, v, w, up=.5, down=.8):
        """0.1 s of driving. v and w are the wanted speeds."""
        for _ in range(4):
            dv = v - self.v
            slow = (np.abs(v) < np.abs(self.v)) | (v * self.v < 0)
            lim = np.where(slow, down, up) * .025
            self.v += np.clip(dv, -lim, lim)
            self.w += np.clip(w - self.w, -.15, .15)
            self.d.ctrl.assign(np.c_[self.v - self.w * L / 2, self.v + self.w * L / 2].astype(np.float32) / R)
            for _ in range(SUB // 4):
                mjw.step(self.m, self.d)
        self.read()


def sectors(ranges):
    """Nearest thing in each of 48 directions, 1 = far. Works for the real scan (0 = nothing seen) and for training."""
    r = np.atleast_2d(ranges)
    r = np.where(r > 0, r, REACH)
    k = r.shape[1] // SECTORS
    r = np.roll(r, k // 2, 1)[:, :k * SECTORS] if r.shape[1] % SECTORS == 0 else np.stack([q.min(1) for q in np.array_split(np.roll(r, k // 2, 1), SECTORS, 1)], 1)
    r = r.reshape(len(r), SECTORS, -1).min(2)
    return np.minimum(r, REACH) / REACH


class Crowd:
    """Drive to a point while people walk through the room. The safety controller's stop is part of the world."""
    n_obs, n_act, limit = 2 * SECTORS + 6, 2, 300
    RAYS, K = 192, 7

    def __init__(self, n, seed):
        self.n, self.bots, self.rng = n, Robots(n, seed), np.random.default_rng(seed + 1)
        self.a = np.arange(self.RAYS) * 2 * np.pi / self.RAYS
        self.p, self.vel, self.wall = np.zeros((n, self.K, 2)), np.zeros((n, self.K, 2)), np.ones((n, 2))
        self.goal, self.t, self.top, self.noise = np.zeros((n, 2)), np.zeros(n), np.full(n, .45), np.zeros(n)
        self.phase = np.zeros((n, self.K))
        self.prev, self.now = np.ones((n, SECTORS)), np.ones((n, SECTORS))
        self.reset(np.arange(n))
        self.t = self.rng.integers(0, self.limit, n).astype(float)

    def reset(self, ids):
        g, m = self.rng, len(ids)
        self.bots.place(ids, np.c_[np.zeros(m), g.uniform(-.3, .3, m), g.uniform(-.8, .8, m)])
        self.goal[ids] = np.c_[g.uniform(3.5, 7, m), g.uniform(-.8, .8, m)]
        self.wall[ids] = g.uniform(1.0, 4.0, (m, 2))
        self.p[ids] = np.stack([g.uniform(1.0, 8, (m, self.K)), g.uniform(-2.5, 2.5, (m, self.K))], -1)
        far = g.random((m, self.K)) < g.uniform(0, .8, (m, 1))                       # some rooms are nearly empty
        self.p[ids] += far[..., None] * [0, 40.]
        a, s = g.uniform(-np.pi, np.pi, (m, self.K)), g.uniform(.4, 1.4, (m, self.K)) * (g.random((m, self.K)) > .3)
        self.vel[ids] = np.stack([s * np.cos(a), s * np.sin(a)], -1)
        self.t[ids], self.top[ids], self.noise[ids] = 0, g.uniform(.3, .45, m), g.uniform(.003, .03, m)
        self._scan()
        self.prev[ids] = self.now[ids]
        self.last = np.hypot(*(self.goal - self.bots.p[:, :2]).T) if not hasattr(self, "last") else self.last
        self.last[ids] = np.hypot(*(self.goal[ids] - self.bots.p[ids, :2]).T)

    def _legs(self):
        d = self.vel / np.maximum(np.hypot(self.vel[..., 0], self.vel[..., 1]), .2)[..., None]
        side = np.stack([-d[..., 1], d[..., 0]], -1) * .09 + .03
        step = d * (.16 * np.sin(self.phase))[..., None]
        return np.concatenate([self.p + side + step, self.p - side - step], 1)

    def _scan(self):
        q = self.bots.p
        c, s = np.cos(q[:, 2]), np.sin(q[:, 2])
        o = q[:, :2] - .03 * np.c_[c, s]                                             # the LiDAR sits behind the centre
        g = self._legs() - o[:, None]
        self.legs = np.hypot(self._legs()[..., 0] - q[:, None, 0], self._legs()[..., 1] - q[:, None, 1])
        x, y = c[:, None] * g[..., 0] + s[:, None] * g[..., 1], -s[:, None] * g[..., 0] + c[:, None] * g[..., 1]
        ca, sa = np.cos(self.a), np.sin(self.a)
        along = x[..., None] * ca + y[..., None] * sa
        off2 = (x ** 2 + y ** 2)[..., None] - along ** 2
        hit = (along > 0) & (off2 < .06 ** 2)
        r = np.where(hit, along - np.sqrt(np.maximum(.06 ** 2 - off2, 0)), 9).min(1)
        sy = np.sin(self.a + q[:, 2:3])
        for side, wall in ((1, self.wall[:, :1]), (-1, self.wall[:, 1:])):
            k = side * sy > 1e-3
            r = np.minimum(r, np.where(k, (wall - side * o[:, 1:2]) / np.where(k, side * sy, 1), 9))
        r = np.maximum(r + self.rng.normal(0, 1, r.shape) * self.noise[:, None], .1)
        self.r, self.prev = r, self.now
        self.now = sectors(r)

    def target(self):
        d = self.goal - self.bots.p[:, :2]
        left = np.hypot(*d.T)
        ahead = np.minimum(left, .5 + 1.2 * np.abs(self.bots.vel))
        a = np.arctan2(d[:, 1], d[:, 0]) - self.bots.p[:, 2]
        return np.c_[ahead * np.cos(a), ahead * np.sin(a)], left

    @staticmethod
    def make_obs(now, prev, target, left, v, w, top):
        return np.concatenate([now, prev, target, np.stack([np.minimum(left, 4) / 4, v * 2, w / 1.5, top * 2], -1)], -1).astype(np.float32)

    def obs(self):
        t, left = self.target()
        return self.make_obs(self.now, self.prev, t, left, self.bots.vel, self.bots.turn, self.top)

    @staticmethod
    def decode(a, top):
        """Network output (-1..1) to speeds."""
        return (np.clip(a[..., 0], -1, 1) + 1) / 2 * top, np.clip(a[..., 1], -1, 1) * 1.5

    def step(self, a):
        v, w = self.decode(a, self.top)
        x, y = self.r * np.cos(self.a) - .03, self.r * np.sin(self.a)                # what the safety controller does with it
        way = (x > .05) & (np.abs(y) < .2)
        gap = np.where(way, x - .098, 9).min(1)
        v = np.minimum(v, np.sqrt(1.6 * np.maximum(gap - .32, 0)))
        v = np.where(gap < .6, np.minimum(v, .12 + .33 * np.maximum(gap - .2, 0) / .4), v)
        self.bots.drive(v, w)
        self.p += self.vel * .1                                                      # people walk on and give the robot little room
        self.phase += np.hypot(self.vel[..., 0], self.vel[..., 1]) * .55
        back = np.abs(self.p[..., 1]) > 3
        self.vel[..., 1] = np.where(back & (self.p[..., 1] < 20), -np.sign(self.p[..., 1]) * np.abs(self.vel[..., 1]), self.vel[..., 1])
        self.t += 1
        self._scan()
        left = np.hypot(*(self.goal - self.bots.p[:, :2]).T)
        near = np.minimum(self.legs.min(1) - .06, np.minimum(self.wall[:, 0] - self.bots.p[:, 1], self.wall[:, 1] + self.bots.p[:, 1]))
        touch = near < .16
        there = left < .3
        rew = 3 * (self.last - left) - .03 - .5 * np.clip(.38 - near, 0, .2) - .012 * np.abs(self.bots.turn) - 6 * touch + 4 * there
        self.last = left
        done = touch | there | (self.t >= self.limit)
        self.good = there
        return rew, done


class Dock:
    """The last 60 cm into a charging bay (backwards) or to the billboard stand (forwards). Same numbers in as the normal code gets."""
    n_obs, n_act, limit = 5, 2, 200

    def __init__(self, n, seed, sign=-1):
        self.n, self.sign, self.bots, self.rng = n, sign, Robots(n, seed), np.random.default_rng(seed + 1)
        self.t, self.noise, self.bias = np.zeros(n), np.zeros((n, 3)), np.zeros((n, 3))
        self.old = np.zeros((n, 3))
        self.reset(np.arange(n))
        self.t = self.rng.integers(0, self.limit, n).astype(float)

    def reset(self, ids):
        g, m = self.rng, len(ids)
        x = g.uniform(.25, .7, m)
        self.bots.place(ids, np.c_[-self.sign * x, g.uniform(-.07, .07, m), g.uniform(-.2, .2, m)])
        self.t[ids] = 0
        self.noise[ids], self.bias[ids] = g.uniform(0, [.002, .002, .008], (m, 3)), g.normal(0, [.001, .001, .004], (m, 3))
        self._look()
        self.old[ids] = self.see[ids]
        self.score = getattr(self, "score", np.zeros(self.n))
        self.score[ids] = self._error()[ids]

    def _look(self):
        p = self.bots.p
        true = np.c_[-self.sign * p[:, 0], p[:, 1], p[:, 2]]
        self.old = getattr(self, "see", true).copy()
        self.see = true + self.bias + self.rng.normal(0, 1, true.shape) * self.noise

    def _error(self):
        """Where we would end up sideways if we went on like this, plus the angle."""
        x, y, th = -self.sign * self.bots.p[:, 0], self.bots.p[:, 1], self.bots.p[:, 2]
        return np.abs(y + self.sign * th * np.maximum(x, 0) * .7) + .12 * np.abs(th) + .5 * np.abs(y) + .25 * np.maximum(x, 0)

    @staticmethod
    def make_obs(x, y, th, v, w):
        return np.stack([np.asarray(x) * 2, np.asarray(y) * 12, np.asarray(th) * 5, np.asarray(v) * 8, np.asarray(w)], -1).astype(np.float32)

    def obs(self):
        s = self.old                                                                 # one step late, like the real sensors
        return self.make_obs(s[:, 0], s[:, 1], s[:, 2], self.bots.vel, self.bots.turn)

    @staticmethod
    def decode(a, top=.08):
        return .012 + (np.clip(a[..., 0], -1, 1) + 1) / 2 * (top - .012), np.clip(a[..., 1], -1, 1) * .7

    def step(self, a):
        v, w = self.decode(a)
        x_left = self.old[:, 0]
        self.bots.drive(self.sign * np.minimum(v, .012 + np.maximum(x_left, 0) * .9), w)
        self._look()
        self.t += 1
        x, y, th = -self.sign * self.bots.p[:, 0], self.bots.p[:, 1], self.bots.p[:, 2]
        there = x < .002
        e = self._error()
        self.good = there & (np.abs(y) < .005) & (np.abs(th) < .035)
        rew = 12 * (self.score - e) - .01 - .02 * np.abs(self.bots.turn) + there * (4 * np.exp(-(y / .004) ** 2) + 2 * np.exp(-(th / .02) ** 2)) - 3 * (np.abs(y) > .15)
        self.score = e
        return rew, there | (np.abs(y) > .15) | (self.t >= self.limit)


class Lead:
    """Drive in front of a guest who walks at their own pace and sometimes stops. Action: how fast (0 to 1)."""
    n_obs, n_act, limit = 5, 1, 300

    def __init__(self, n, seed):
        self.n, self.bots, self.rng = n, Robots(n, seed), np.random.default_rng(seed + 1)
        self.g, self.gv, self.pace, self.like, self.pause, self.t = [np.zeros(n) for _ in range(6)]
        self.gap = np.ones(n)
        self.old = np.ones(n)
        self.reset(np.arange(n))
        self.t = self.rng.integers(0, self.limit, n).astype(float)

    def reset(self, ids):
        g, m = self.rng, len(ids)
        self.bots.place(ids, np.zeros((m, 3)))
        self.g[ids], self.gv[ids], self.t[ids], self.pause[ids] = -g.uniform(.6, 2.2, m), 0, 0, 0
        self.pace[ids], self.like[ids] = g.uniform(.25, 1.3, m), g.uniform(.8, 1.4, m)   # own speed, distance the guest likes
        self.gap[ids] = self.old[ids] = -self.g[ids]

    @staticmethod
    def make_obs(gap, rate, v, waited, straight=1.0):
        return np.stack([np.asarray(gap) - 1.3, np.asarray(rate), np.asarray(v) * 2, np.asarray(waited) / 3, np.broadcast_to(straight, np.shape(gap))], -1).astype(np.float32)

    def obs(self):
        return self.make_obs(self.gap, (self.gap - self.old) / .1 * .3, self.bots.vel, np.maximum(self.pause, 0) * 0)

    @staticmethod
    def decode(a, top=1.0):
        return (np.clip(a[..., 0], -1, 1) + 1) / 2 * top

    def step(self, a):
        x0 = self.bots.p[:, 0].copy()
        self.bots.drive(self.decode(a) * .35, -2 * self.bots.p[:, 2])
        self.pause = np.where((self.pause <= 0) & (self.rng.random(self.n) < .006), self.rng.uniform(1, 6, self.n), self.pause - .1)
        true = self.bots.p[:, 0] - self.g
        want = np.where(self.pause > 0, 0, np.clip(1.2 * (true - self.like), 0, self.pace))
        self.gv += np.clip(want - self.gv, -.15, .15)
        self.g += self.gv * .1
        self.t += 1
        self.old = self.gap
        self.gap = .7 * self.gap + .3 * (self.bots.p[:, 0] - self.g + self.rng.normal(0, .05, self.n))
        true = self.bots.p[:, 0] - self.g
        rew = 6 * (self.bots.p[:, 0] - x0) - 2.2 * np.maximum(true - 1.9, 0) * .1 - 1.2 * np.maximum(.8 - true, 0) * .1 - .02 * np.abs(self.bots.v - self.bots.vel)
        lost = true > 3.2
        self.good = ~lost
        return rew - 3 * lost, lost | (self.t >= self.limit)


TASKS = {"crowd": Crowd, "dock": lambda n, s: Dock(n, s, -1), "stand": lambda n, s: Dock(n, s, 1), "lead": Lead}
