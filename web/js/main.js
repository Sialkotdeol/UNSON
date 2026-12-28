// The live 3D view. Positions arrive 45 times a second and are blended, so movement is smooth.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { buildSite, loadThings } from './building.js';
import { Light } from './light.js';
import { RobotView, loadRobot, setQR } from './robots.js';
import { People, loadPeople, needPeople } from './people.js';
import { Banners } from './cloth.js';
import { Effects } from './effects.js';
import { makeFree, makeProps, Overlays } from './things.js';
import { UI } from './ui.js';

const view = document.getElementById('view'), cv = document.getElementById('gl');
const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: false, powerPreference: 'high-performance', preserveDrawingBuffer: false });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.toneMapping = THREE.AgXToneMapping;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, .05, 160), controls = new OrbitControls(camera, cv);
controls.enableDamping = true; controls.dampingFactor = .08; controls.maxPolarAngle = Math.PI * .495; controls.minDistance = .5; controls.maxDistance = 45;
const fx = new Effects(renderer, scene, camera);
const world = new THREE.Group(); world.rotation.x = -Math.PI / 2; scene.add(world);
const V = (x, y, z = 0) => new THREE.Vector3(x, z, -y), light = new Light(renderer, scene, camera);

// ---------- the scene for one site ----------
let site = null, built = null, robots = [], people = null, cloth = null, free = [], props = [], over = null, info = null;
const buf = []; let offset = null;
function setSite(d) {
  setQR(d.qr);
  if (built) world.clear();
  site = d; buf.length = 0; offset = null; built = buildSite(d); world.add(built.root);
  tagged.clear(); robots = d.robots.map((n, i) => { const r = new RobotView(i, n); world.add(r.root); tagged.add(r.tag); return r; });
  people = new People(d.people, camera); cloth = new Banners(d); free = makeFree(); props = makeProps(); over = new Overlays(d); if (ui.prefs.over) Object.assign(over.on, ui.prefs.over);
  world.add(people.root, cloth.root, ...free, ...props, over.root); props.forEach((p) => { p.visible = false; });
  light.setSite(d, built, [people.root, over.root, cloth.root, ...free, ...props, ...robots.map((r) => r.root)]); light.look('day'); resize(); shadows(); fx.sun = light.sun; fx.u.lo.value.set(0, 0, -d.size[1]); fx.u.hi.value.set(d.size[0], d.height, 0);
  fx.movers = [...robots.map((r) => [r.node.base, .26, .5]), ...people.list.map((p) => [p.root, .42, 2.1])]; renderer.compile(scene, camera);
  built.root.traverse((o) => { o.matrixAutoUpdate = false; o.updateMatrix(); }); home();
}
const names = new THREE.Scene(), tagged = new THREE.Group(); tagged.rotation.x = -Math.PI / 2; names.add(tagged);      // name tags, drawn last so that they stay sharp
scene.matrixWorldAutoUpdate = false;       // the places of all parts are worked out once per frame, not for every picture
const home = () => { const w = V(...(site.site === 'test' ? [7, 5] : [4.2, 5.6]), .5); controls.target.copy(w); camera.position.copy(w).add(new THREE.Vector3(-3.1, 1.15, 3.3)); };
function shadows() { const L = fx.set(ui.prefs.quality, view.clientWidth, view.clientHeight); for (const [l, n] of [[light.sun, L.sun], [light.top, L.shadow]]) { l.shadow.mapSize.set(n, l === light.top ? n / 2 : n); l.shadow.map?.dispose(); l.shadow.map = null; } light.level = fx.level; light.sun.shadow.needsUpdate = true; }

// ---------- connection ----------
let ws; const send = (cmd, extra = {}) => ws?.readyState === 1 && ws.send(JSON.stringify({ cmd, ...extra, pin: ui.pin }));
export const app = { send, get site() { return site; }, get info() { return info; }, cam: { mode: 'free', robot: 0 }, over: () => over, home, fresh() { fx.ease = 1; pace.tries = 0; shadows(); }, record, photo, film(on) { fx.film = on; }, rays };
const ui = new UI(app);
function connect() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.k === 's') { if (site && m.n === site.serial) { m.at = performance.now() / 1000; const o = m.at - m.t / (info?.speed ?? 1); offset = offset === null || Math.abs(o - offset) > .4 ? o : Math.min(offset + .0004, o * .02 + offset * .98); buf.push(m); if (buf.length > 40) buf.shift(); } }
    else if (m.k === 'i') { if (site && m.n === site.serial) { info = m; light.look(m.daylight); ui.update(m); over.update(m, robots); } }
    else if (m.k === 'site') needPeople(m.d.people).then(() => { setSite(m.d); ui.setSite(m.d); }); else if (m.k === 'reply') ui.reply(m); else if (m.k === 'hello') ui.hello(m.local);
  };
  ws.onclose = () => { ui.offline(); setTimeout(connect, 1200); }; ws.onopen = () => ui.online();
}

// ---------- drawing ----------
const lerp = (a, b, k) => a + (b - a) * k, ang = (a, b, k) => { let d = (b - a) % 6.28318531; if (d > Math.PI) d -= 6.28318531; if (d < -Math.PI) d += 6.28318531; return a + d * k; };
const mix = (a, b, k) => { let s = 1; if (a.length > 6 && a[3] * b[3] + a[4] * b[4] + a[5] * b[5] + a[6] * b[6] < 0) s = -1; const o = a.map((v, i) => (i >= 3 && i <= 6 ? lerp(v, b[i] * s, k) : lerp(v, b[i], k))), n = Math.hypot(o[3], o[4], o[5], o[6]); for (let i = 3; i < 7; i++) o[i] /= n; return o; };
const place = (m, q) => { m.position.set(q[0], q[1], q[2]); m.quaternion.set(q[4], q[5], q[6], q[3]); };
function blend(now) {
  if (buf.length < 2) return;
  const speed = info?.speed ?? 1, t = (now - offset - .07) * speed; let i = buf.length - 2; while (i > 0 && buf[i].t > t) i--;
  const a = buf[i], b = buf[i + 1], k = Math.max(0, Math.min(1.15, (t - a.t) / Math.max(b.t - a.t, 1e-3)));
  a.r.forEach((q, j) => { if (robots[j] && b.r[j]) robots[j].pose(mix(q, b.r[j], Math.hypot(q[0] - b.r[j][0], q[1] - b.r[j][1]) > .3 ? 1 : k), dt); });
  people.level = fx.level; people.clear = ['cinema', 'follow'].includes(app.cam.mode); people.update(a.p.map((q, j) => { const w = b.p[j]; return q && w ? [lerp(q[0], w[0], k), lerp(q[1], w[1], k), ang(q[2], w[2], k), ang(q[3], w[3], k), lerp(q[4], w[4], k), w[5]] : w; }), dt);
  a.f.forEach((q, j) => place(free[j], mix(q, b.f[j], k))); b.m.forEach((q, j) => { props[j].visible = !!q; if (q) place(props[j], q); });
}
let last = performance.now() / 1000, dt = .016, fps = 60, frames = 0, cine = { t: 0, a: 0 };
const tmp = new THREE.Vector3(), aim = new THREE.Vector3();
const near = (v, to, k) => v.lerp(to, 1 - Math.exp(-k * dt));
function cameras(now) {
  const m = app.cam.mode, r = robots[app.cam.robot] ?? robots[0]; controls.enabled = m === 'free' || m === 'follow'; let fov = 42;
  if (!r?.xy) return;
  if (m === 'follow') { aim.copy(V(r.xy[0], r.xy[1], .22)); tmp.copy(aim).sub(controls.target); const k = 1 - Math.exp(-5 * dt); controls.target.addScaledVector(tmp, k); camera.position.addScaledVector(tmp, k); if (camera.position.distanceTo(controls.target) > 5) near(camera.position, V(r.xy[0] + 1.3 * Math.cos(r.yaw + .5), r.xy[1] + 1.3 * Math.sin(r.yaw + .5), .75), 2);
    if (r.xy[0] > 0 && r.xy[0] < site.size[0] && r.xy[1] > 0 && r.xy[1] < site.size[1]) { camera.position.x = Math.max(.3, Math.min(site.size[0] - .3, camera.position.x)); camera.position.z = Math.min(-.3, Math.max(.3 - site.size[1], camera.position.z)); } }
  if (m === 'eye') { fov = 88; const c = Math.cos(r.yaw), s = Math.sin(r.yaw); camera.position.copy(V(r.xy[0] + .055 * c, r.xy[1] + .055 * s, .3)); camera.lookAt(V(r.xy[0] + 3 * c, r.xy[1] + 3 * s, .55)); }
  if (m === 'top') { const [W, D] = site.size, h = Math.max(D / 2, W / 2 / camera.aspect) / Math.tan(21 * Math.PI / 180) * 1.05; near(camera.position, V(W / 2, D / 2 - .01, h), 4); camera.lookAt(V(W / 2, D / 2)); controls.target.copy(V(W / 2, D / 2)); }
  if (m === 'cinema') { fov = 36; cinema(now); }
  if (Math.abs(camera.fov - fov) > .05) { camera.fov += (fov - camera.fov) * Math.min(1, dt * 5); camera.updateProjectionMatrix(); }
}
const goal = new THREE.Vector3(), look = new THREE.Vector3(); let shotKey = '';
function cinema(now) {
  const shot = info?.day?.shot ?? null, by = (j) => robots.find((r) => r.info?.job === j); let key, c, d, h = .8, sweep = .05, a0 = 2.5;
  if (shot?.kind === 'point') { key = 'p' + shot.at; c = shot.at; d = shot.dist ?? 6; h = Math.min(2.6, d * .42); a0 = shot.side ?? a0; }
  else if (shot?.kind === 'word' || (!shot && info?.word)) { key = 'word'; const w = site.stops.welcome; c = [w[0], w[1]]; d = 2.5; h = .62; a0 = w[2]; sweep = .035; }
  else { let r = shot?.kind === 'job' ? by(shot.job) : null; if (!r) { const act = robots.filter((q) => q.info && !['idle', 'charge', 'park'].includes(q.info.job)); r = act.length ? act[Math.floor(now / 11) % act.length] : robots[Math.floor(now / 11) % robots.length]; } key = 'r' + r.i; c = r.xy; d = 2.1; h = .75; a0 = r.yaw + .65; }
  if (key !== shotKey) { shotKey = key; cine.t = 0; cine.a = a0 - .25; }
  cine.t += dt; if (key[0] === 'r') cine.a = ang(cine.a, a0, Math.min(1, dt * .5)); const a = cine.a + cine.t * sweep;
  let [x, y] = [c[0] + d * Math.cos(a), c[1] + d * Math.sin(a)]; const [W, D] = site.size; if (h < 2.8) { x = Math.max(.35, Math.min(W - .35, x)); y = Math.max(.35, Math.min(D - .35, y)); if (site.site === 'event' && c[0] > 14 && c[1] > 4.5 && c[1] < 7.5) y = Math.max(4.75, Math.min(7.25, y)); }
  goal.copy(V(x, y, h)); look.copy(V(c[0], c[1], key === 'word' ? .27 : .25)); const cut = cine.t < .05 && camera.position.distanceTo(goal) > 7;
  if (cut) { camera.position.copy(goal); controls.target.copy(look); } else { near(camera.position, goal, 1.5); near(controls.target, look, 2.6); } camera.lookAt(controls.target);
}
function cutaway() {        // hide outer walls between the camera and the rooms
  const inside = camera.position.y < site.height - .05 && camera.position.x > 0 && camera.position.x < site.size[0] && camera.position.z < 0 && camera.position.z > -site.size[1];
  for (const r of robots) if (r.xy) { const d = camera.position.distanceTo(tmp.copy(V(r.xy[0], r.xy[1], .4))); r.detail(d < 8); r.tag.scale.set(.052 * Math.min(6, Math.max(1.6, d)) * 1.6, .013 * Math.min(6, Math.max(1.6, d)) * 1.6, 1); }   // tags keep about the same size on screen
  built.lamp.visible = camera.position.y < site.height;
  for (const w of built.outer) w.g.visible = inside || tmp.copy(camera.position).sub(w.p).dot(w.n) < .05;
}
// what a camera with a real lens would do: focus on the robot or the place we look at. Wide views and the map stay sharp everywhere.
let focus = 3;
function lens() {
  const m = app.cam.mode, d = camera.position.distanceTo(controls.target), open = { cinema: 1, follow: .7, free: .3 }[m] ?? 0; focus += (d - focus) * Math.min(1, dt * 4);
  const f = .012 / Math.tan(camera.fov * Math.PI / 360); fx.look.stop = open ? 2 / open : 0; fx.look.focus = Math.max(.25, focus); fx.look.blur = open * f * f / 2 / .024;      // a 35 mm film camera at f/2
  const inside = camera.position.y < site.height && camera.position.x > 0 && camera.position.x < site.size[0] && camera.position.z < 0 && camera.position.z > -site.size[1], u = fx.u;
  u.haze.value = m === 'top' || !fx.film ? 0 : HAZE; u.sunny.value += ((inside ? 1 : 0) - u.sunny.value) * Math.min(1, dt * 3); u.sunCol.value.copy(light.sun.color).multiplyScalar(light.sun.intensity); u.sunDir.value.copy(light.sun.position).sub(light.sun.target.position).normalize(); u.air.value.copy(light.air);
}
const HAZE = .007;         // a little dust in the air, per metre
function tags() { renderer.autoClear = false; renderer.setRenderTarget(null); renderer.render(names, camera); renderer.autoClear = true; }
function frame() {
  requestAnimationFrame(frame); if (drawing && performance.now() / 1000 - last < .12) return;      // leave the graphics card to Blender
  const now = performance.now() / 1000; dt = Math.min(.1, now - last); last = now; if (!site) return;
  frames++; keepPace(dt); fps += (1 / Math.max(dt, 1e-3) - fps) * .03;
  blend(now); if (info) robots.forEach((r, i) => info.robots[i] && r.update(info.robots[i], now, dt)); info && built.bays.forEach((m, i) => m.emissive.set(info.robots[i]?.charging ? '#34d3a6' : '#4aa3ff'));
  if (over) over.bots.forEach((b, i) => robots[i].xy && b.zone.position.set(robots[i].xy[0], robots[i].xy[1], 0));
  cameras(now); if (controls.enabled) controls.update(); cutaway(); lens(); cloth.update(dt, people.now ?? []);
  const eye = app.cam.mode === 'eye' ? robots[app.cam.robot] : null; if (eye) eye.root.visible = false; const tag = eye?.tag.visible; if (eye) eye.tag.visible = false; scene.updateMatrixWorld(); light.before(); fx.render(dt); tags(); if (eye) { eye.root.visible = true; eye.tag.visible = tag; }
  if (wantPhoto) { wantPhoto = false; cv.toBlob((b) => save(b, 'png')); } if (frames % 30 === 0) ui.fps(fps);
}
const save = (b, x) => { const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `unison-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.${x}`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
// the same moment again, drawn by Blender with real light rays
async function rays() {
  const { raytrace } = await import('./raytrace.js'); if (app.cam.mode === 'top') throw new Error('Choose another camera first');
  drawing = true; try { save(await raytrace({ site, built, robots, people, others: [cloth.root, ...free, ...props], camera, focus: fx.look.focus, stop: fx.film ? fx.look.stop : 0, light, size: [1920, Math.round(1920 / camera.aspect / 2) * 2] }), 'png'); } finally { drawing = false; }
}
let drawing = false, wantPhoto = false, rec = null; function photo() { wantPhoto = true; }
function record() {         // 1080p video of the 3D view
  if (rec) { rec.stop(); return false; }
  fixed = [1920, 1080]; resize(); const film = cv.captureStream(60); if (ui.voice.tap) ui.voice.tap.stream.getAudioTracks().forEach((t) => film.addTrack(t));      // with the robots' voices
  const type = ['video/mp4;codecs=avc1.640028,mp4a.40.2', 'video/mp4;codecs=avc1.640028,opus', 'video/mp4;codecs=avc1.640028', 'video/webm;codecs=vp9', 'video/webm'].find((t) => MediaRecorder.isTypeSupported(t)), parts = [];
  rec = new MediaRecorder(film, { mimeType: type, videoBitsPerSecond: 16e6 }); rec.ondataavailable = (e) => parts.push(e.data);
  rec.onstop = () => { save(new Blob(parts, { type }), type.includes('mp4') ? 'mp4' : 'webm'); rec = null; fixed = null; resize(); }; rec.start(1000); return true;
}
let fixed = null;
// Smooth movement comes first: when the laptop cannot keep up for 3 seconds the picture gets a little smaller, and grows back when there is time again.
const pace = { n: 0, t: 0, good: 0, tries: 0 };
function keepPace(d) {
  if (d >= .1 || fixed || drawing || document.hidden) { pace.n = pace.t = 0; return; } pace.n++; pace.t += d; if (pace.t < 3) return;
  const f = pace.n / pace.t; pace.n = pace.t = 0; pace.good = f > 57 ? pace.good + 1 : 0;
  if (f < 46 && fx.ease > .66) { fx.ease = Math.max(.66, fx.ease * .86); resize(); } else if (pace.good >= 6 && fx.ease < 1 && pace.tries < 3) { pace.tries++; pace.good = 0; fx.ease = Math.min(1, fx.ease / .86); resize(); }
}
function resize() { const w = fixed?.[0] ?? view.clientWidth, h = fixed?.[1] ?? view.clientHeight; camera.aspect = w / h; camera.updateProjectionMatrix(); fx.set(ui.prefs.quality, w, h, fixed ? 1 : 0); cv.style.width = cv.style.height = '100%'; }
new ResizeObserver(() => site && resize()).observe(view);
window.unison = { people: () => people, fx, scene, renderer, voice: ui.voice, light, built: () => built, app, camera, controls, robots: () => robots, stats: () => ({ fps, frames, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, quality: fx.level, ease: fx.ease }), V, ui };
await document.fonts.load('700 40px "Noto Sans"'); await Promise.all([loadRobot(), loadPeople(), loadThings()]);
renderer.info.autoReset = true; connect(); frame();
