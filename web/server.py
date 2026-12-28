"""The live program: runs the simulation at real speed and serves the 3D view, the dashboard and the cameras.

Controls work without a PIN on this laptop. Other devices on the same Wi-Fi can look, and need the PIN to control.
"""
import argparse
import asyncio
import json
import logging
import os
import queue
import socket
import struct
import subprocess
import threading
import time
import urllib.request

import cv2
import numpy as np
from aiohttp import WSMsgType, web

from common.site import ROOT, load
from sim.run import Run
from sim.stage import Stage
from sim.world import ITEMS, PROPS
from team.day import Day
from team.report import page as report_page
from team.team import Team
from voice_app import chat
from voice_app.commands import awake

log = logging.getLogger("unison")
BLENDER = os.environ.get("BLENDER", os.path.expanduser("~/.local/share/unison-tools/blender-5.3.1-linux-x64/blender"))      # only for ray-traced photos
r3 = lambda v: [round(float(x), 4) for x in v]


def own_map(r):
    """Picture of the map that a robot draws itself: north is up."""
    m, z = r.sketch, 6
    img = np.full((*m.solid.shape, 3), (95, 82, 60), np.uint8)
    img[m.known], img[m.edge], img[m.solid] = (253, 255, 253), (33, 168, 246), (40, 30, 10)
    img = cv2.resize(img.transpose(1, 0, 2), None, fx=z, fy=z, interpolation=cv2.INTER_NEAREST)
    at = lambda q: tuple(int(v) for v in (np.asarray(q[:2]) / m.nres + .5) * z)
    if len(r.path):
        cv2.polylines(img, [np.array([at(q) for q in r.path], np.int32)], False, (122, 122, 31), 3, cv2.LINE_AA)
    cv2.circle(img, at(r.p), 11, (122, 122, 31), -1, cv2.LINE_AA)
    cv2.line(img, at(r.p), at(r.p[:2] + .35 * np.array([np.cos(r.p[2]), np.sin(r.p[2])])), (122, 122, 31), 5, cv2.LINE_AA)
    return img[::-1]


class Live:
    def __init__(self, args):
        self.args, self.cfg = args, load("team")
        self.opt = dict(site=args.site or self.cfg["site"], role=args.role or self.cfg["role"], robots=args.robots or self.cfg["robots"],
                        people=self.cfg["people"] if args.people is None else args.people)
        self.inbox = queue.Queue()
        self.state, self.info = "{}", "{}"
        self.speed, self.paused, self.daylight = 1.0, False, "auto"
        self.lag, self.serial, self.error = 0.0, 0, ""
        self.jpeg = {}
        self.day, self.speech = None, False
        self.ros = None
        self.build()

    def build(self):
        c, o = self.cfg, self.opt
        c["role"] = o["role"]
        self.run = Run(o["site"], o["robots"], 40, None, c)
        self.run.world.people.set_active(o["people"])
        self.team = Team(self.run, o["role"])
        self.team.voice_on, self.team.autopilot = voice_alive(), bool(self.cfg.get("autopilot"))
        self.team.chat_on = chat.ready()
        self.stage = Stage(self.run, self.team, live=True)
        self.serial += 1
        self.site_json = json.dumps(self.describe())
        self.pic_seen = {}
        self.jpeg = {}

    # ---------- what the browser needs ----------
    def describe(self):
        """Everything that does not move: building, people's looks, names. Sent once."""
        s, P = self.run.world.site, self.run.world.people
        d = s.d
        return dict(serial=self.serial, site=self.opt["site"], name=d["name"], size=d["size"], height=d["height"], walls=d["walls"], windows=d["windows"],
                    pits=d["pits"], rooms=d["rooms"], furniture=d["furniture"], posters=d["posters"], decor=d.get("decor", []), stops={k: r3(v) for k, v in s.stops.items()},
                    exits=d["exits"], exit_signs=d["exit_signs"], bays=[r3(b) for b in s.bays], stands={k: r3(v) for k, v in s.stands.items()}, zones=d["zones"],
                    robots=[r.name for r in self.run.robots], people=[dict(h=float(P.h[i]), **{k: str(v) for k, v in P.look[i].items()}) for i in range(P.n)],
                    roles=self.team.roles(), role=self.team.role_id, role_name=self.team.role["name"], tour=list(self.team.role["tour"]), word=self.team.role["word"],
                    props=PROPS, items=ITEMS, qr=self.qr(), rays=os.path.isfile(BLENDER), policies=[p.stem for p in (ROOT / "models").glob("policy_*.onnx")])

    def qr(self):
        """The code for the guests' page. Phones reach it only when the program was started with --wifi."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect(("10.255.255.255", 1))               # sends nothing; it only tells which address this laptop has
                ip = s.getsockname()[0]
            except OSError:
                ip = "127.0.0.1"
        url = f"http://{ip}:{self.args.port or self.cfg['web']['port']}/guest"
        return dict(url=url, rows=["".join("1" if v < 128 else "0" for v in row) for row in cv2.QRCodeEncoder.create().encode(url)])

    def guest(self):
        s, T = self.run.world.site, self.team
        return dict(name=s.d["name"], size=s.d["size"], walls=[w[:4] for w in s.d["walls"]], clock=T.clock_text(),
                    places=[(T.stop_name(k), *r3(v[:2])) for k, v in s.stops.items()], schedule=[dict(time=e["time"], title=e["title"], stop=T.stop_name(e["stop"])) for e in T.role["schedule"]])

    def fast(self):
        w, P = self.run.world, self.run.world.people
        d = w.d
        R = []
        for i in range(w.n):
            q, j = w.rq[i], w.jq[i]
            R.append(r3(d.qpos[q:q + 7]) + r3([d.qpos[j[k]] for k in ("wheel_left", "wheel_right", "shoulder_left", "elbow_left", "shoulder_right", "elbow_right")] + [d.qpos[a] for a in w.mast[i]]))
        return dict(k="s", n=self.serial, t=round(w.t, 3), clock=round(self.team.clock, 1), r=R,
                    p=[[*r3(P.p[i]), round(float(P.yaw[i]), 3), round(float(P.phase[i]) % (2 * np.pi), 3), round(float(P.speed[i]), 3), int(P.hand[i])] if P.active[i] else 0 for i in range(P.n)],
                    f=[r3(d.qpos[w.free[k]:w.free[k] + 7]) for k in ("board", *ITEMS)],
                    m=[0 if d.mocap_pos[w.prop[k]][2] < -5 else r3([*d.mocap_pos[w.prop[k]], *d.mocap_quat[w.prop[k]]]) for k in PROPS])

    def slow(self):
        T, w = self.team, self.run.world
        R = []
        for r in self.run.robots:
            s = r.sen
            state = r.safety.latched or ("no link" if not r.link else r.safety.reason)
            R.append(dict(name=r.name, job=r.job_name, to=str(r.job_info.get("stop", r.job_info.get("text", ""))), battery=round(s["battery"], 3), v=round(float(r.loc.v), 2),
                          state=state, latched=bool(r.safety.latched), light="red" if state and state != "careful" and (r.safety.latched or r.safety.link_lost or not r.link) else r.light,
                          face=r.face, caption=r.caption if r.caption_t > w.t - 7 else "", said=round(r.caption_t, 2), charging=bool(s["charging"]), power=round(s["power"], 1),
                          est=r3(r.p), path=[r3(q) for q in r.path[::3]][:60], module=w.module[r.i], gap=round(r.safety.gap, 2), look=bool(r.look),
                          scan=np.round(r.scan_world()[::2], 2).tolist(), seen=[dict(box=[round(v) for v in f["box"]], xy=r3(f["xy"]), hand=f["hand"], score=round(f["score"], 2)) for f in r.seen] if r.seen_t > w.t - 3 else [],
                          quiet=r.quiet, ai={k: [p.n, p.used] for k, p in r.policies.items()}, pic=self.pic_seen.get(r.i, 0), own=r.sketch.k // 14 + 1 if r.sketch else 0))
        W = T.word
        return dict(k="i", n=self.serial, clock=T.clock_text(), robots=R, alerts=T.alerts[-25:], crowd=T.crowd(), seen_total=len(T.people_seen), on_duty=T.on_duty(), waiting=len(T.waiting),
                    word=None if not W else dict(text=W["text"], ready=bool(W["ready"]), took=W.get("took")), role=T.role_id, role_name=T.role["name"], quiet=T.quiet,
                    auto=T.auto, autopilot=T.autopilot, speech=self.speech, voice=T.voice_on, chat=T.chat_on, emergency=T.emergency_on, blocked_exits=list(T.blocked_exits), unanswered=T.unanswered[-8:], survey=T.survey_data,
                    daylight=self.light_now(), speed=self.speed, paused=self.paused, clock_rate=T.clock_rate, ff=self.cfg["battery"]["fast_forward"], lag=round(self.lag, 2),
                    people=int(w.people.active.sum()), board=T.board_at, day=self.day.info() if self.day else None, ros=bool(self.ros and self.ros.clients), error=self.error,
                    faults=[list(f) for f in w.fault], reports=[dict(t=round(x["t"]), what=x["what"], at=r3(x["at"]), lost=x["lost"], n=n) for n, x in list(enumerate(self.stage.reports))[-8:]])

    def light_now(self):
        if self.daylight != "auto":
            return self.daylight
        h = self.team.clock / 3600
        return "day" if 7 <= h < 17 else "evening" if 17 <= h < 20 else "night"

    # ---------- commands ----------
    def handle(self, c):
        k = c.pop("cmd", None)
        P = self.run.world.people
        if k == "release":                                        # a fallen robot must be lifted by a person first
            for i in range(self.run.world.n) if c.get("robot") is None else [int(c["robot"])]:
                self.stage.rescue(i)
        if k == "trouble":
            return self.stage.trouble(c["kind"], int(c.get("robot", 0)), bool(c.get("on", True)))
        if k == "guest":                                          # someone walks up, then a robot guides them
            s = self.team.site.stops[c.get("start", "welcome")]
            self.stage.call_guest(s[:2] + 1.1 * np.array([np.cos(s[2]), np.sin(s[2])]))
            return self.team.command(dict(cmd="tour" if c.get("tour") else "guide", **{a: b for a, b in c.items() if a != "tour"}))
        if k == "qr" and not self.args.wifi:
            self.team.command(dict(cmd=k, **c))
            return "The code is on the screen. Phones can open it only after ./unison.sh start --wifi"
        if k == "drive":                                          # arrow keys; still goes through the safety controller
            r = self.run.robots[int(c["robot"])]
            r.manual = (float(c["v"]), float(c["w"]), self.run.t)
            r.docked = False
            return "OK"
        if k == "people":
            P.set_active(int(np.clip(c["n"], 0, P.n)))
        elif k == "speed":
            self.speed = float(np.clip(c["x"], .25, 4))
        elif k == "pause":
            self.paused = bool(c["on"])
        elif k == "daylight":
            self.daylight = c["mode"]
        elif k == "clock":
            self.team.clock = float(c["hour"]) * 3600
        elif k == "clock_rate":
            self.team.clock_rate = float(np.clip(c["x"], 0, 120))
        elif k == "battery_ff":
            self.cfg["battery"]["fast_forward"] = float(np.clip(c["x"], 1, 60))
        elif k == "module":
            self.run.world.set_module(int(c["robot"]), c["kind"] or None)
        elif k == "role":
            role = c["role"]
            if role not in self.team.roles():
                return "Unknown role"
            site = load(f"roles/{role}")["site"]
            self.opt["role"] = role
            if site != self.opt["site"]:
                self.opt["site"] = site
                self.build()
            else:
                self.team.set_role(role)
                self.serial += 1
                self.site_json = json.dumps(self.describe())
        elif k == "setup":                                        # other hall or another number of robots
            self.opt.update({a: c[a] for a in ("site", "robots", "people") if a in c})
            self.opt["robots"] = int(np.clip(self.opt["robots"], 1, 7))
            if self.opt["site"] not in [p.stem for p in (ROOT / "config/sites").glob("*.yaml")]:
                self.opt["site"] = "event"
            self.build()
        elif k == "day":
            on = c.get("action", "start")
            if on == "start":
                self.opt.update(site="event", role="event_host")
                self.build()
                self.day = Day(self)
            elif self.day and on == "stop":
                self.day.stop()
                self.day = None
            elif self.day:
                self.day.paused = on == "pause"
        elif k == "take_board":
            self.run.world.put_board(c.get("stand", self.team.site.d["board_on"]))
            self.team.board_at = c.get("stand", self.team.site.d["board_on"])
        else:
            return self.team.command(dict(cmd=k, **c))
        return "OK"

    # ---------- the main loop ----------
    def loop(self):
        next_t, k = time.perf_counter(), 0
        while True:
            while not self.inbox.empty():
                c, reply = self.inbox.get()
                asked = c.get("cmd") == "ask"
                try:
                    text = self.handle(c)
                except Exception as e:                           # a wrong command must not stop the simulation
                    log.exception("command failed")
                    text = f"That did not work: {e}"
                reply(text)
                if asked and self.team.thinking:
                    self.team.thinking[-1]["reply"] = reply      # the real answer comes a moment later
            now = time.perf_counter()
            if self.paused:
                time.sleep(.03)
                next_t = time.perf_counter()
            else:
                self.stage.cams.brightness = {"day": 1.0, "evening": .7, "night": .28}[self.light_now()]
                self.run.tick()
                if self.day:
                    self.day.step()
                if self.ros:
                    self.ros.step()
                next_t += .02 / self.speed
                if next_t > now + .001:
                    time.sleep(max(0, next_t - time.perf_counter()))
                elif now - next_t > .25:
                    self.lag += (now - next_t)                    # too slow: say so instead of jumping
                    next_t = now
            k += 1
            if k % (1 if self.speed <= 1 else 2) == 0:
                self.state = json.dumps(self.fast(), separators=(",", ":"))
            if k % 8 == 0 or self.paused:
                for i, (img, found) in list(self.stage.pictures.items()):
                    if self.pic_seen.get(i) != round(self.stage.last_shot[i] * 10):
                        self.pic_seen[i] = round(self.stage.last_shot[i] * 10)
                        self.jpeg[i] = cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
                for r in self.run.robots:
                    if r.sketch and k % 48 == 0:
                        self.jpeg[f"map{r.i}"] = cv2.imencode(".jpg", own_map(r))[1].tobytes()
                for n, x in enumerate(self.stage.reports):             # photos of found things stay only in memory
                    if x["lost"] and x["picture"] and f"lost{n}" not in self.jpeg:
                        self.jpeg[f"lost{n}"] = cv2.imencode(".jpg", x["picture"][0][:, :, ::-1])[1].tobytes()
                self.info = json.dumps(self.slow(), separators=(",", ":"), default=float)
            if k % 500 == 0:
                threading.Thread(target=self._voice, daemon=True).start()

    def _voice(self):
        self.team.voice_on, self.team.chat_on, self.speech = voice_alive(), chat.ready(), voice_alive(8001)


def voice_alive(port=8000):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=.4)
        return True
    except OSError:
        return False


def serve(live, port, pin, public):
    async def ws(req):
        sock = web.WebSocketResponse(max_msg_size=1 << 20, compress=False)
        await sock.prepare(req)
        local = req.remote in ("127.0.0.1", "::1")
        await sock.send_str('{"k":"hello","local":%s}' % ("true" if local else "false"))
        run = asyncio.get_running_loop()
        wrong = 0

        async def push():
            site, last, info = "", "", ""
            while not sock.closed:
                if live.site_json is not site:                # compare the text itself: it is complete, the number changes earlier
                    site = live.site_json
                    await sock.send_str('{"k":"site","d":%s}' % site)
                if live.state != last:
                    last = live.state
                    await sock.send_str(last)
                if live.info != info:
                    info = live.info
                    await sock.send_str(info)
                await asyncio.sleep(1 / 45)
        task = asyncio.create_task(push())
        try:
            async for msg in sock:
                if msg.type != WSMsgType.TEXT:
                    continue
                c = json.loads(msg.data)
                if not local and (wrong > 5 or str(c.pop("pin", "")) != pin):
                    wrong += 1
                    await sock.send_str(json.dumps(dict(k="reply", text="Wrong PIN. This device can only look.", bad=True)))
                    continue
                c.pop("pin", None)
                name = c.get("cmd")

                def reply(text, name=name):
                    run.call_soon_threadsafe(lambda: asyncio.ensure_future(sock.send_str(json.dumps(dict(k="reply", cmd=name, text=str(text))))) if not sock.closed else None)
                live.inbox.put((c, reply))
        finally:
            task.cancel()
        return sock

    async def cam(req):
        b = live.jpeg.get(int(req.match_info["i"]) if req.match_info["i"].isdigit() else req.match_info["i"])
        return web.Response(body=b, content_type="image/jpeg", headers={"Cache-Control": "no-store"}) if b else web.Response(status=404)

    async def hear(req):
        """Sound from this laptop's microphone (16 kHz, float32) to text. Nothing is stored. Other devices cannot use it."""
        if req.remote not in ("127.0.0.1", "::1") or "application/octet-stream" not in req.headers.get("Content-Type", ""):
            return web.json_response(dict(error="only on this laptop"), status=403)
        body = await req.read()

        def ask():
            q = urllib.request.Request("http://127.0.0.1:8001/hear", body)
            return json.load(urllib.request.urlopen(q, timeout=25))["text"]
        try:
            text = await asyncio.get_running_loop().run_in_executor(None, ask)
        except OSError:
            return web.json_response(dict(error="Speech is off"), status=503)
        return web.json_response(dict(text=text, awake=awake(text)))

    async def say(req):
        """The words of a robot as sound, for this laptop's speaker."""
        if req.remote not in ("127.0.0.1", "::1"):
            return web.Response(status=403)
        names = live.cfg["voices"]
        body = json.dumps(dict(text=req.query["text"], voice=names[int(req.query.get("robot", 0)) % len(names)])).encode()
        try:
            b = await asyncio.get_running_loop().run_in_executor(None, lambda: urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8001/say", body), timeout=25).read())
        except OSError:
            return web.Response(status=503)
        return web.Response(body=b, content_type="audio/wav")

    drawing = asyncio.Lock()

    async def raytrace(req):
        """A photo of this moment, drawn by Blender with real light rays. Body: length of the text, text (camera, light), scene."""
        if req.remote not in ("127.0.0.1", "::1"):
            return web.Response(status=403)
        if drawing.locked():
            return web.Response(status=503, text="One photo at a time, please")
        async with drawing:
            d, parts = ROOT / ".run/photo", []
            d.mkdir(parents=True, exist_ok=True)
            async for part in req.content.iter_chunked(1 << 20):       # about 40 MB
                parts.append(part)
            body = b"".join(parts)
            n = struct.unpack("<I", body[:4])[0]
            (d / "info.json").write_bytes(body[4:4 + n])
            (d / "scene.glb").write_bytes(body[4 + n:])
            (d / "photo.png").unlink(missing_ok=True)
            cmd = ["nice", BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", ROOT / "tools/blender/photo.py", "--", d / "scene.glb", d / "info.json", d / "photo.png"]

            def draw():
                with open(d / "log.txt", "w") as f:
                    for chip, rays in (("GPU", "64"), ("CPU", "16")):                   # the graphics card can be out of memory: then the processor does it, slower
                        code = subprocess.run([*cmd, rays, chip, ROOT / "web/textures/outside.webp"], stdout=f, stderr=subprocess.STDOUT, timeout=300).returncode
                        if not code:
                            break
                return code
            try:
                code = await asyncio.get_running_loop().run_in_executor(None, draw)
            except (OSError, subprocess.TimeoutExpired):
                code = 1
            if code or not (d / "photo.png").is_file():
                return web.Response(status=500, text="The photo did not work. See .run/photo/log.txt")
            return web.Response(body=(d / "photo.png").read_bytes(), content_type="image/png")

    async def results(req):
        p = ROOT / "results/summary.json"
        return web.Response(text=p.read_text() if p.is_file() else "{}", content_type="application/json")

    @web.middleware
    async def fresh(req, handler):
        res = await handler(req)
        if not isinstance(res, web.WebSocketResponse):
            res.headers.setdefault("Cache-Control", "no-cache")
        return res
    app = web.Application(middlewares=[fresh], client_max_size=2 << 20)
    app.add_routes([web.get("/", lambda r: web.FileResponse(ROOT / "web/index.html")), web.get("/ws", ws), web.get("/guest", lambda r: web.FileResponse(ROOT / "web/guest.html")), web.get("/guest.json", lambda r: web.json_response(live.guest())),
                    web.get("/report", lambda r: web.Response(text=report_page(live.team), content_type="text/html")), web.get(r"/cam/{i:(lost|map)?\d+}.jpg", cam), web.get("/results.json", results), web.post("/hear", hear), web.get("/say", say), web.post("/raytrace", raytrace),
                    web.static("/js", ROOT / "web/js"), web.static("/textures", ROOT / "web/textures"), web.static("/vendor", ROOT / "web/vendor"), web.static("/fonts", ROOT / "web/fonts"),
                    web.static("/assets", ROOT / "assets/glb"), web.static("/css", ROOT / "web/css")])
    try:
        web.run_app(app, host="0.0.0.0" if public else "127.0.0.1", port=port, print=None, handle_signals=False)
    except Exception as e:                                        # for example: the port is already used
        print("The web server stopped:", e, flush=True)
        os._exit(1)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--site")
    a.add_argument("--role")
    a.add_argument("--robots", type=int)
    a.add_argument("--people", type=int)
    a.add_argument("--port", type=int)
    a.add_argument("--day", action="store_true")
    a.add_argument("--ros", action="store_true")
    a.add_argument("--wifi", action="store_true", help="also let phones on the same Wi-Fi look (controls need the PIN)")
    args = a.parse_args()
    logging.basicConfig(level=logging.WARNING)
    live = Live(args)
    W = live.cfg["web"]
    threading.Thread(target=serve, args=(live, args.port or W["port"], str(W["pin"]), args.wifi), daemon=True).start()
    if args.ros:
        from ros.link import RosLink
        live.ros = RosLink(live)
    if args.day:
        live.handle(dict(cmd="day"))
    print(f"UNISON runs at http://localhost:{args.port or W['port']}", flush=True)
    live.loop()
