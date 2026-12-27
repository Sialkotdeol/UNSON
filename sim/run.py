"""Puts the world, the robots and the team together. Used by the live server and by every test."""
import numpy as np

from common.site import load
from robot.robot import Robot
from sim.world import TICK, World


class Run:
    def __init__(self, site=None, robots=None, people=None, seed=None, cfg=None):
        self.cfg = cfg or load("team")
        c = self.cfg
        self.world = World(site or c["site"], robots or c["robots"], c["people"] if people is None else people,
                           c["seed"] if seed is None else seed, c)
        w = self.world
        self.robots = [Robot(i, c["names"][i], w.site, w.grid_for_robots(), c, w.dock_pose(i)) for i in range(w.n)]
        for i, r in enumerate(self.robots):
            r.ears = lambda i=i: w.hear(i)
        self.scan_k = [i * 1.4 for i in range(w.n)]
        self.hooks = []                       # called every step: team, tests, recorder

    @property
    def t(self):
        return self.world.t

    def tick(self):
        w = self.world
        for i, r in enumerate(self.robots):
            if w.k >= self.scan_k[i]:         # LiDAR at 7 Hz
                self.scan_k[i] += 1 / 7 / TICK
                r.new_scan(w.lidar(i))
            left, right, arms = r.step(w.fast_sensors(i), w.t, TICK)
            w.command(i, left, right, arms)
        if w.k % 5 == 0:                      # robots tell each other where they think they are, 10 times a second
            for r in self.robots:
                if r.link:
                    for q in self.robots:
                        if q is not r:
                            q.mates[r.i] = dict(p=r.p.copy(), v=r.loc.v, rank=r.i)
        w.tick()
        for h in self.hooks:
            h()

    def until(self, test, limit):
        """Run until test() is true. Returns True, or False after limit seconds."""
        end = self.t + limit
        while self.t < end:
            self.tick()
            if test():
                return True
        return False
