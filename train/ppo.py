"""A small, clear PPO: try things, keep what scored better than expected, change only a little each time."""
import json
import time

import numpy as np
import torch
from torch import nn

from common.site import ROOT


class Net(nn.Module):
    def __init__(self, n_obs, n_act, size=128):
        super().__init__()
        mlp = lambda out: nn.Sequential(nn.Linear(n_obs, size), nn.Tanh(), nn.Linear(size, size), nn.Tanh(), nn.Linear(size, out))
        self.pi, self.vf, self.logstd = mlp(n_act), mlp(1), nn.Parameter(torch.full((n_act,), -.5))
        with torch.no_grad():
            self.pi[-1].weight *= .01
            self.pi[-1].bias.zero_()

    def forward(self, x):                                    # this part becomes the ONNX file
        return torch.tanh(self.pi(x))

    def dist(self, x):
        return torch.distributions.Normal(self(x), self.logstd.clamp(-3, 0).exp())


def train(name, env, seconds, folder, horizon=48, gamma=.985, lam=.95, lr=6e-4, seed=0):
    """Train for a fixed time. Saves settings, the learning curve and the best network."""
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    net = Net(env.n_obs, env.n_act)
    opt = torch.optim.Adam(net.parameters(), lr)
    n, T = env.n, horizon
    X, A, LP, RW, D, V = [torch.zeros(T, n, *s) for s in ((env.n_obs,), (env.n_act,), (), (), (), ())]
    log, best, t0, ends, wins, steps = [], -9, time.time(), 0, 0, 0
    ret, rets = np.zeros(n), []
    while time.time() - t0 < seconds:
        for t in range(T):
            x = torch.from_numpy(env.obs())
            with torch.no_grad():
                d = net.dist(x)
                a = d.sample()
                X[t], A[t], LP[t], V[t] = x, a, d.log_prob(a).sum(-1), net.vf(x)[:, 0]
            r, done = env.step(a.numpy())
            RW[t], D[t] = torch.from_numpy(r.astype(np.float32)), torch.from_numpy(done.astype(np.float32))
            ret += r
            if done.any():
                k = np.flatnonzero(done)
                ends, wins = ends + len(k), wins + env.good[k].sum()
                rets += ret[k].tolist()
                ret[k] = 0
                env.reset(k)
        steps += T * n
        with torch.no_grad():
            nxt, adv, g = net.vf(torch.from_numpy(env.obs()))[:, 0], torch.zeros(T, n), 0
            for t in reversed(range(T)):
                g = RW[t] + gamma * nxt * (1 - D[t]) - V[t] + gamma * lam * (1 - D[t]) * g
                adv[t], nxt = g, V[t]
        x, a, lp, ad, target = X.flatten(0, 1), A.flatten(0, 1), LP.flatten(), adv.flatten(), (adv + V).flatten()
        ad = (ad - ad.mean()) / (ad.std() + 1e-6)
        for group in opt.param_groups:
            group["lr"] = lr * max(.1, 1 - (time.time() - t0) / seconds)
        for _ in range(5):
            for i in torch.randperm(len(x)).split(4096):
                d = net.dist(x[i])
                k = (d.log_prob(a[i]).sum(-1) - lp[i]).exp()
                loss = -torch.min(k * ad[i], k.clamp(.8, 1.2) * ad[i]).mean() + .5 * (net.vf(x[i])[:, 0] - target[i]).pow(2).mean() - .002 * d.entropy().sum(-1).mean()
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), .5)
                opt.step()
        if ends >= max(200, n // 2):
            win, mean = wins / ends, float(np.mean(rets))
            log.append((round(time.time() - t0, 1), steps, round(float(win), 3), round(mean, 3)))
            if mean > best:
                best = mean
                torch.save(net.state_dict(), folder / f"{name}.pt")
            if len(log) % 5 == 1:
                print(f"{name}: {log[-1][0]:.0f} s, {steps / 1e6:.2f} M steps, success {win:.2f}, score {mean:.2f}", flush=True)
            ends = wins = 0
            rets = []
    net.load_state_dict(torch.load(folder / f"{name}.pt"))
    torch.onnx.export(net, (torch.zeros(1, env.n_obs),), str(ROOT / f"models/policy_{name}.onnx"), input_names=["obs"], output_names=["act"], dynamo=False,
                      dynamic_axes={"obs": {0: "n"}, "act": {0: "n"}})
    json.dump(dict(task=name, copies=n, seconds=seconds, steps=steps, horizon=T, gamma=gamma, lam=lam, lr=lr, seed=seed, best_score=best, curve=log), open(folder / f"{name}.json", "w"))
    return log
