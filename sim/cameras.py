"""Robot cameras: a 160 degree fisheye picture, made from two wide MuJoCo views and bent into the lens shape."""
import cv2
import mujoco
import numpy as np

from sim.people import pose
from sim.world import quat


class Cameras:
    def __init__(self, world, width=640, height=360):
        self.w = world
        self.size = (width, height)
        n = self.n = int(width * .9)
        world.m.vis.global_.offwidth = max(world.m.vis.global_.offwidth, n)
        world.m.vis.global_.offheight = max(world.m.vis.global_.offheight, n)
        self.r = mujoco.Renderer(world.m, n, n, max_geom=6000)
        self.opt = mujoco.MjvOption()
        self.opt.geomgroup[:] = [1, 1, 1, 0, 0, 0]
        self.opt.flags[mujoco.mjtVisFlag.mjVIS_RANGEFINDER] = False
        self.cam = mujoco.MjvCamera()
        self.eye = [world.m.camera(f"r{i}_eye").id for i in range(world.n)]
        # equidistant lens: angle from the centre grows evenly with the distance in pixels
        k = np.radians(160) / width
        u, v = np.meshgrid((np.arange(width) - width / 2 + .5) * k, (np.arange(height) - height / 2 + .5) * k)
        th = np.hypot(u, v) + 1e-9
        ray = np.stack([np.sin(th) * u / th, np.sin(th) * v / th, np.cos(th)], -1)       # right, down, forward
        self.maps = []
        f = n / 2 / np.tan(np.radians(50))
        for yaw in (-40, 40):
            c, s = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
            x, z = c * ray[..., 0] - s * ray[..., 2], s * ray[..., 0] + c * ray[..., 2]
            z = np.where(z > .05, z, .05)
            self.maps.append(((x / z * f + n / 2).astype(np.float32), (ray[..., 1] / z * f + n / 2).astype(np.float32)))
        self.brightness = 1.0

    def _people(self, scene):
        """Draw the upper bodies. They are not in the physics model, because nothing can touch them there."""
        w, P = self.w, self.w.people
        q, mat = np.zeros(4), np.zeros(9)
        for i in np.flatnonzero(P.active):
            J, yaw = pose(P.h[i], P.phase[i], P.speed[i], P.hand[i], P.gait[i]), float(P.yaw[i])
            c, s = np.cos(yaw), np.sin(yaw)
            for part, mesh, col in w.upper[i]:
                x, y, z, pitch = J[part]
                body = np.array(quat(yaw, pitch))
                mujoco.mju_mulQuat(q, body, w.m.mesh_quat[mesh])
                mujoco.mju_quat2Mat(mat, q)
                off = np.zeros(3)
                mujoco.mju_rotVecQuat(off, w.m.mesh_pos[mesh], body)
                g = scene.geoms[scene.ngeom]
                mujoco.mjv_initGeom(g, mujoco.mjtGeom.mjGEOM_MESH, np.ones(3), off + [P.p[i][0] + c * x - s * y, P.p[i][1] + s * x + c * y, z], mat, col)
                g.dataid = 2 * mesh
                scene.ngeom += 1

    def shot(self, i):
        w = self.w
        cid = self.eye[i]
        out = np.empty((self.size[1], self.size[0], 3), np.uint8)
        half = self.size[0] // 2
        q0 = w.m.cam_quat[cid].copy()
        for k, yaw in enumerate((40, -40)):                       # left view, right view
            q = np.zeros(4)
            mujoco.mju_mulQuat(q, np.array([np.cos(np.radians(yaw / 2)), 0, 0, np.sin(np.radians(yaw / 2))]), q0)
            w.m.cam_quat[cid] = q
            mujoco.mj_camlight(w.m, w.d)
            self.r.update_scene(w.d, cid, self.opt)
            self._people(self.r.scene)
            img = self.r.render()
            part = cv2.remap(img, *self.maps[k], cv2.INTER_LINEAR)
            if k == 0:
                out[:, :half] = part[:, :half]
            else:
                out[:, half:] = part[:, half:]
        w.m.cam_quat[cid] = q0
        if self.brightness < 1:
            noise = np.random.default_rng(w.k).normal(0, 6 * (1 - self.brightness), out.shape)
            out = np.clip(out * self.brightness + noise, 0, 255).astype(np.uint8)
        return out
