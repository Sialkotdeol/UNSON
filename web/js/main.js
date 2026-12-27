// The live 3D view. Positions arrive 45 times a second and are blended, so movement is smooth.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { buildSite } from './building.js';
import { RobotView, loadRobot } from './robots.js';
import { People, loadPeople } from './people.js';
import { Effects } from './effects.js';
import { makeFree, makeProps, Overlays } from './things.js';
import { UI } from './ui.js';

const view = document.getElementById('view'), cv = document.getElementById('gl');
const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: false, powerPreference: 'high-performance', preserveDrawingBuffer: false });
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.25;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, .05, 160), controls = new OrbitControls(camera, cv);
controls.enableDamping = true; controls.dampingFactor = .08; controls.maxPolarAngle = Math.PI * .495; controls.minDistance = .5; controls.maxDistance = 45;
const fx = new Effects(renderer, scene, camera), pmrem = new THREE.PMREMGenerator(renderer);
const world = new THREE.Group(); world.rotation.x = -Math.PI / 2; scene.add(world);
const V = (x, y, z = 0) => new THREE.Vector3(x, z, -y);

// ---------- light ----------
const sun = new THREE.DirectionalLight('#ffe2b8', 3), sky = new THREE.HemisphereLight('#dfeaf0', '#b9a58a', .8), top = new THREE.DirectionalLight('#fff3df', 1.2);
sun.castShadow = top.castShadow = true; scene.add(sun, sun.target, sky, top, top.target);
const LOOKS = {
  day: { sun: 4.4, col: '#ffdcae', dir: [-.38, .72, .78], sky: .38, top: 1.6, env: .5, lamp: 1.5, bg: ['#4f93d6', '#d6eaf5'], exp: .92 },
  evening: { sun: 4.8, col: '#ff9350', dir: [-1.0, .42, .62], sky: .16, top: 1.0, env: .28, lamp: 2.4, bg: ['#34416e', '#f3a877'], exp: .95 },
  night: { sun: .5, col: '#8fb0ff', dir: [.5, 1, .6], sky: .3, top: .45, env: .3, lamp: .25, bg: ['#070d1c', '#1b2740'], exp: 1.25 },
};
const skyMat = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { a: { value: new THREE.Color() }, b: { value: new THREE.Color() } }, vertexShader: 'varying vec3 p;void main(){p=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying vec3 p;uniform vec3 a,b;void main(){float h=normalize(p).y;gl_FragColor=vec4(mix(b,a,smoothstep(-.02,.5,h)),1.);}' });
scene.add(new THREE.Mesh(new THREE.SphereGeometry(140, 32, 16), skyMat));
let looks = '';
function daylight(name) {
  if (name === looks || !site) return; looks = name; const L = LOOKS[name], [W, D] = site.size, c = V(W / 2, D / 2);
  skyMat.uniforms.a.value.set(L.bg[0]); skyMat.uniforms.b.value.set(L.bg[1]);
  sun.color.set(L.col); sun.intensity = L.sun; const d = new THREE.Vector3(...L.dir).normalize(); sun.position.copy(c).addScaledVector(d, 30); sun.target.position.copy(c);
  sky.intensity = L.sky; top.intensity = L.top; renderer.toneMappingExposure = L.exp; built.lamps.forEach((m) => { m.emissiveIntensity = L.lamp; });
  const R = Math.hypot(W, D) / 2 + 1; Object.assign(sun.shadow.camera, { left: -R, right: R, top: R, bottom: -R, near: 1, far: 70 }); sun.shadow.camera.updateProjectionMatrix(); sun.shadow.bias = -.0004; sun.shadow.normalBias = .03;
  // the lamp light starts just under the ceiling, so the ceiling does not block it
  top.position.copy(c).add(new THREE.Vector3(.35, site.height - .06, .25)); top.target.position.copy(c); Object.assign(top.shadow.camera, { left: -W / 2 - .3, right: W / 2 + .3, top: D / 2 + .3, bottom: -D / 2 - .3, near: .01, far: 5 }); top.shadow.camera.up.set(0, 0, -1); top.shadow.camera.updateProjectionMatrix(); top.shadow.bias = -.0006; top.shadow.normalBias = .03; top.shadow.radius = 5; sun.shadow.radius = 3;
  scene.environment = roomLight(L, name); scene.environmentIntensity = L.env;
  sun.shadow.needsUpdate = true;
}
// reflections: a small made-up room with bright windows and ceiling lamps
function roomLight(L, name) {
  const s = new THREE.Scene(), n = name === 'night' ? .25 : 1, add = (w, h, d, x, y, z, c, i) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(i * n) })); m.position.set(x, y, z); s.add(m); };
  s.add(new THREE.Mesh(new THREE.BoxGeometry(20, 8, 20), new THREE.MeshBasicMaterial({ color: new THREE.Color('#cfc6b4').multiplyScalar(.55 * n), side: THREE.BackSide })));
  add(20, .1, 20, 0, -3.9, 0, '#a89878', .45); for (let i = -2; i <= 2; i++) { add(2.3, 4.5, .1, i * 3.6, .6, -9.8, L.bg[1], 5.5); for (let j = -2; j <= 2; j++) add(2, .1, .5, i * 3.6, 3.85, j * 3.6, '#fff0d8', name === 'night' ? 1 : 6); } add(.1, 4, 5, 9.8, .4, 0, L.bg[1], 3.5);
  const t = pmrem.fromScene(s, .03).texture; return t;
}

// ---------- the scene for one site ----------
let site = null, built = null, robots = [], people = null, free = [], props = [], over = null, info = null;
const buf = []; let offset = null;
function setSite(d) {
  if (built) world.clear();
  site = d; looks = ''; buf.length = 0; offset = null; built = buildSite(d); world.add(built.root);
  robots = d.robots.map((n, i) => { const r = new RobotView(i, n); world.add(r.root); return r; });
  people = new People(d.people); free = makeFree(); props = makeProps(); over = new Overlays(d); if (ui.prefs.over) Object.assign(over.on, ui.prefs.over);
  world.add(people.root, ...free, ...props, over.root); props.forEach((p) => { p.visible = false; });
  daylight('day'); shadows(); renderer.compile(scene, camera);
  if (!homeDone) { home(); homeDone = true; } else home();
}
let homeDone = false;
const home = () => { const w = V(...(site.site === 'test' ? [7, 5] : [4.2, 5.6]), .3); controls.target.copy(w); camera.position.copy(w).add(new THREE.Vector3(-3.4, 1.55, 3.6)); };
function shadows() { const L = fx.set(ui.prefs.quality, view.clientWidth, view.clientHeight); for (const [l, n] of [[sun, L.sun], [top, L.shadow]]) { l.shadow.mapSize.set(n, l === top ? n / 2 : n); l.shadow.map?.dispose(); l.shadow.map = null; } sun.shadow.autoUpdate = false; sun.shadow.needsUpdate = true; }

// ---------- connection ----------
let ws; const send = (cmd, extra = {}) => ws?.readyState === 1 && ws.send(JSON.stringify({ cmd, ...extra, pin: ui.pin }));
export const app = { send, get site() { return site; }, get info() { return info; }, cam: { mode: 'free', robot: 0 }, over: () => over, home, shadows: () => shadows(), record, photo };
const ui = new UI(app);
function connect() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.k === 's') { if (site && m.n === site.serial) { m.at = performance.now() / 1000; const o = m.at - m.t / (info?.speed ?? 1); offset = offset === null || Math.abs(o - offset) > .4 ? o : Math.min(offset + .0004, o * .02 + offset * .98); buf.push(m); if (buf.length > 40) buf.shift(); } }
    else if (m.k === 'i') { if (site && m.n === site.serial) { info = m; daylight(m.daylight); ui.update(m); over.update(m, robots); sunTick = true; } }
    else if (m.k === 'site') { setSite(m.d); ui.setSite(m.d); } else if (m.k === 'reply') ui.reply(m); else if (m.k === 'hello') ui.hello(m.local);
  };
  ws.onclose = () => { ui.offline(); setTimeout(connect, 1200); }; ws.onopen = () => ui.online();
}
let sunTick = true;

// ---------- drawing ----------
const lerp = (a, b, k) => a + (b - a) * k, ang = (a, b, k) => { let d = (b - a) % 6.28318531; if (d > Math.PI) d -= 6.28318531; if (d < -Math.PI) d += 6.28318531; return a + d * k; };
const mix = (a, b, k) => { let s = 1; if (a.length > 6 && a[3] * b[3] + a[4] * b[4] + a[5] * b[5] + a[6] * b[6] < 0) s = -1; const o = a.map((v, i) => (i >= 3 && i <= 6 ? lerp(v, b[i] * s, k) : lerp(v, b[i], k))), n = Math.hypot(o[3], o[4], o[5], o[6]); for (let i = 3; i < 7; i++) o[i] /= n; return o; };
const place = (m, q) => { m.position.set(q[0], q[1], q[2]); m.quaternion.set(q[4], q[5], q[6], q[3]); };
function blend(now) {
  if (buf.length < 2) return;
  const speed = info?.speed ?? 1, t = (now - offset - .07) * speed; let i = buf.length - 2; while (i > 0 && buf[i].t > t) i--;
  const a = buf[i], b = buf[i + 1], k = Math.max(0, Math.min(1.15, (t - a.t) / Math.max(b.t - a.t, 1e-3)));
  a.r.forEach((q, j) => { if (robots[j] && b.r[j]) robots[j].pose(mix(q, b.r[j], Math.hypot(q[0] - b.r[j][0], q[1] - b.r[j][1]) > .3 ? 1 : k), dt); });
  people.update(a.p.map((q, j) => { const w = b.p[j]; return q && w ? [lerp(q[0], w[0], k), lerp(q[1], w[1], k), ang(q[2], w[2], k), ang(q[3], w[3], k), lerp(q[4], w[4], k), w[5]] : w; }));
  a.f.forEach((q, j) => place(free[j], mix(q, b.f[j], k))); b.m.forEach((q, j) => { props[j].visible = !!q; if (q) place(props[j], q); });
}
let last = performance.now() / 1000, dt = .016, fps = 60, frames = 0, cine = { t: 0, a: 0 };
const tmp = new THREE.Vector3(), aim = new THREE.Vector3();
const near = (v, to, k) => v.lerp(to, 1 - Math.exp(-k * dt));
function cameras(now) {
  const m = app.cam.mode, r = robots[app.cam.robot] ?? robots[0]; controls.enabled = m === 'free' || m === 'follow'; let fov = 42;
  if (!r?.xy) return;
  if (m === 'follow') { aim.copy(V(r.xy[0], r.xy[1], .22)); tmp.copy(aim).sub(controls.target); const k = 1 - Math.exp(-5 * dt); controls.target.addScaledVector(tmp, k); camera.position.addScaledVector(tmp, k); if (camera.position.distanceTo(controls.target) > 5) near(camera.position, V(r.xy[0] + 1.3 * Math.cos(r.yaw + .5), r.xy[1] + 1.3 * Math.sin(r.yaw + .5), .75), 2); }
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
  for (const r of robots) if (r.xy) { const d = camera.position.distanceTo(tmp.copy(V(r.xy[0], r.xy[1], .4))); r.tag.scale.set(.052 * Math.min(6, Math.max(1.6, d)) * 1.6, .013 * Math.min(6, Math.max(1.6, d)) * 1.6, 1); }   // tags keep about the same size on screen
  built.lamp.visible = camera.position.y < site.height;
  for (const w of built.outer) w.g.visible = inside || tmp.copy(camera.position).sub(w.p).dot(w.n) < .05;
}
function frame() {
  requestAnimationFrame(frame); const now = performance.now() / 1000; dt = Math.min(.1, now - last); last = now; if (!site) return;
  frames++; fps += (1 / Math.max(dt, 1e-3) - fps) * .03;
  blend(now); if (info) robots.forEach((r, i) => info.robots[i] && r.update(info.robots[i], now, dt)); info && built.bays.forEach((m, i) => m.emissive.set(info.robots[i]?.charging ? '#34d3a6' : '#4aa3ff'));
  if (over) over.bots.forEach((b, i) => robots[i].xy && b.zone.position.set(robots[i].xy[0], robots[i].xy[1], 0));
  cameras(now); if (controls.enabled) controls.update(); cutaway();
  if (sunTick || frames % 3 === 0) { sun.shadow.needsUpdate = true; sunTick = false; }
  const eye = app.cam.mode === 'eye' ? robots[app.cam.robot] : null; if (eye) eye.root.visible = false; fx.render(); if (eye) eye.root.visible = true;
  if (wantPhoto) { wantPhoto = false; cv.toBlob((b) => save(b, 'png')); } if (frames % 30 === 0) ui.fps(fps);
}
const save = (b, x) => { const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `unison-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.${x}`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
let wantPhoto = false, rec = null; function photo() { wantPhoto = true; }
function record() {         // 1080p video of the 3D view
  if (rec) { rec.stop(); return false; }
  fx.composer && renderer.setPixelRatio(1); fixed = [1920, 1080]; resize(); const type = ['video/mp4;codecs=avc1.640028', 'video/webm;codecs=vp9', 'video/webm'].find((t) => MediaRecorder.isTypeSupported(t)), parts = [];
  rec = new MediaRecorder(cv.captureStream(60), { mimeType: type, videoBitsPerSecond: 16e6 }); rec.ondataavailable = (e) => parts.push(e.data);
  rec.onstop = () => { save(new Blob(parts, { type }), type.includes('mp4') ? 'mp4' : 'webm'); rec = null; fixed = null; resize(); }; rec.start(1000); return true;
}
let fixed = null;
function resize() { const w = fixed?.[0] ?? view.clientWidth, h = fixed?.[1] ?? view.clientHeight; camera.aspect = w / h; camera.updateProjectionMatrix(); fx.set(ui.prefs.quality, w, h); if (fixed) { renderer.setPixelRatio(1); renderer.setSize(w, h, false); fx.composer.setSize(w, h); fx.target.setSize(w, h); fx.ao?.uniforms.size.value.set(w, h); } cv.style.width = cv.style.height = '100%'; }
new ResizeObserver(() => site && resize()).observe(view);
window.unison = { app, camera, controls, robots: () => robots, stats: () => ({ fps, frames, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, quality: fx.level }), V, ui };
await document.fonts.load('700 40px "Noto Sans"'); await Promise.all([document.fonts.load('700 40px "Noto Sans Devanagari"', 'हि'), document.fonts.load('700 40px "Noto Sans Gurmukhi"', 'ਪੰ'), loadRobot(), loadPeople()]);
renderer.info.autoReset = true; connect(); frame();
