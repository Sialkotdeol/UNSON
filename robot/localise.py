"""Finds the robot's position: wheel encoders and gyro in between, LiDAR matched to the floor plan 7 times a second."""
import numpy as np


class Localiser:
    def __init__(self, site, pose, wheel_radius=.0325, track=.2604):
        self.p = np.array(pose, float)
        self.R, self.L = wheel_radius, track
        self.enc = None
        self.bias, self.still = 0.0, 0
        self.cov = np.diag([1e-4, 1e-4, 1e-4])
        self.fit = 1.0                       # share of LiDAR points that agree with the plan
        self.v = self.w = 0.0
        self.use(site)

    def use(self, site):
        """Take this map from now on."""
        self.site, self.D = site, site.scan_dist
        self.G = np.gradient(site.scan_dist, site.res)

    def predict(self, enc, gyro_z, dt):
        """Dead reckoning. Returns the movement in the robot frame."""
        if self.enc is None:
            self.enc = enc.copy()
        d = (enc - self.enc) * self.R
        self.enc = enc.copy()
        if np.abs(d).max() < 1e-6:
            self.still += 1
            if self.still > 25:
                self.bias += (gyro_z - self.bias) * .01
        else:
            self.still = 0
        ds = d.mean()
        da = 0.0 if self.still > 25 else (gyro_z - self.bias) * dt
        a = self.p[2] + da / 2
        self.p += [ds * np.cos(a), ds * np.sin(a), da]
        self.v += (ds / dt - self.v) * .2
        self.w += (da / dt - self.w) * .3
        self.cov += np.diag([(.06 * ds) ** 2 + 1e-9, (.06 * ds) ** 2 + 1e-9, (.03 * da) ** 2 + 2e-8])
        return ds, 0.0, da

    def correct(self, xy):
        """Slide the scan (robot frame) onto the plan with a few Gauss-Newton steps."""
        if len(xy) < 30:
            return
        prior, p = self.p.copy(), self.p.copy()
        info0 = np.linalg.inv(self.cov)
        nx, ny = self.D.shape
        H = info0
        for _ in range(6):
            c, s = np.cos(p[2]), np.sin(p[2])
            wx, wy = c * xy[:, 0] - s * xy[:, 1], s * xy[:, 0] + c * xy[:, 1]
            u, v = (p[0] + wx) / self.site.res, (p[1] + wy) / self.site.res
            i, j = u.astype(int), v.astype(int)
            k = (u > 0) & (v > 0) & (i < nx - 1) & (j < ny - 1)
            i, j, fu, fv, wx, wy = i[k], j[k], (u - i)[k], (v - j)[k], wx[k], wy[k]

            def look(M):
                return (M[i, j] * (1 - fu) + M[i + 1, j] * fu) * (1 - fv) + (M[i, j + 1] * (1 - fu) + M[i + 1, j + 1] * fu) * fv
            e, gx, gy = look(self.D), look(self.G[0]), look(self.G[1])
            near = np.abs(e) < .25
            if near.sum() < 25:
                return
            W = near / (1 + (e / .05) ** 2) / .03 ** 2 * .25
            J = np.c_[gx, gy, -gx * wy + gy * wx]
            H = info0 + (J * W[:, None]).T @ J
            step = np.linalg.solve(H, -(J * W[:, None]).T @ e - info0 @ (p - prior))
            p += step
            if np.abs(step).max() < 1e-4:
                break
        self.fit = float((np.abs(e) < .10).mean())
        if self.fit > .3 and np.hypot(*(p - prior)[:2]) < .4:
            self.p, self.cov = p, np.linalg.inv(H) + np.diag([1e-6, 1e-6, 1e-6])
