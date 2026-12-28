// The five robots: body from the GLB, live face screen, light ring, and a soft glow on the floor.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { C, FONT, canvas, texture, label } from './textures.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { worn } from './surface.js';

const LIGHT = { green: C.green, amber: C.amber, red: C.red, blue: '#4aa3ff' };
let model = null, QR = null;                  // QR: the code for the guests' page
export const setQR = (q) => { QR = q; };
export async function loadRobot() {
  model = (await new GLTFLoader().loadAsync('/assets/unison_robot.glb')).scene; const nodes = []; model.traverse((o) => { if (!o.isMesh) nodes.push(o); }); nodes.forEach(join);
}
// The plain parts of one moving piece become one mesh: far less to draw. Colour and finish (roughness, metal) are stored in the corners.
const OWN = /white|yellow|glass|light_ring|screen|mast_ball/;
function join(node) {
  const parts = node.children.filter((o) => o.isMesh && !(OWN.test(o.name) && (node.name === 'base' || !/white/.test(o.name)))); if (parts.length < 2) return;
  const geo = mergeGeometries(parts.map((o) => {
    o.updateMatrix(); let g = o.geometry.clone().applyMatrix4(o.matrix); if (g.index) g = g.toNonIndexed(); for (const k of Object.keys(g.attributes)) if (!['position', 'normal'].includes(k)) g.deleteAttribute(k);
    const n = g.attributes.position.count, { color: c, roughness: r, metalness: m } = o.material, fill = (v) => new THREE.BufferAttribute(new Float32Array(n * v.length).map((_, i) => v[i % v.length]), v.length); return g.setAttribute('color', fill([c.r, c.g, c.b])).setAttribute('finish', fill([r, m]));
  })), one = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true })); one.name = node.name + '.plain'; one.userData.parts = parts.map((o) => [o.geometry, o.material]);
  parts.forEach((o) => o.removeFromParent()); node.add(one);
}

const glowTex = texture(canvas(128, 128, (g) => { const q = g.createRadialGradient(64, 64, 4, 64, 64, 64); q.addColorStop(0, 'rgba(255,255,255,.9)'); q.addColorStop(.4, 'rgba(255,255,255,.28)'); q.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128); }));
const shadowTex = texture(canvas(128, 128, (g) => { const q = g.createRadialGradient(64, 64, 14, 64, 64, 64); q.addColorStop(0, 'rgba(0,0,0,.62)'); q.addColorStop(.6, 'rgba(0,0,0,.25)'); q.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = q; g.fillRect(0, 0, 128, 128); }));
export const blob = (r, o = 1) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(2 * r, 2 * r), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: o, depthWrite: false })); m.renderOrder = 1; return m; };

export class RobotView {
  constructor(i, name) {
    this.i = i; this.name = name; this.info = null; this.key = ''; this.blink = 2 + i; this.spin = 0;
    this.root = new THREE.Group(); this.small = [];
    const base = model.getObjectByName('base').clone(true);
    this.root.add(base); this.node = { base };
    base.traverse((o) => {
      this.node[o.name] = o;
      if (o.isMesh) { o.geometry.computeBoundingSphere(); const r = o.geometry.boundingSphere.radius; o.castShadow = r > .03 && !/light_ring|screen|dot/.test(o.name); o.receiveShadow = true; if (r < .02) this.small.push(o); }
    });
    const find = (n) => { let r = null; base.traverse((o) => { if (o.name.replace(/[._]/g, '') === n.replace(/[._]/g, '')) r = o; }); return r; };
    this.lidar = find('lidar'); this.mast = find('mast'); this.wl = find('wheel_left'); this.wr = find('wheel_right');
    this.arm = ['upper_arm_left', 'forearm_left', 'upper_arm_right', 'forearm_right'].map(find);
    this.rest = this.arm.map((a) => a.quaternion.clone());
    for (const [n, o] of [['base.white', { roughness: .28, clearcoat: .5, clearcoatRoughness: .25 }], ['base.yellow', { roughness: .36, clearcoat: .35, clearcoatRoughness: .3 }], ['base.glass', { roughness: .05, clearcoat: 1, envMapIntensity: 1.6 }]]) {
      const q = find(n); if (q) q.material = new THREE.MeshPhysicalMaterial({ color: q.material.color, ...o });
    }
    base.traverse((o) => { if (o.isMesh && !/light_ring|screen|mast_ball/.test(o.name)) worn(o.material, /glass/.test(o.name) ? .35 : 1); });
    this.cv = canvas(800, 480, () => {}); this.g = this.cv.getContext('2d');
    this.tex = texture(this.cv, { aniso: 16 }); this.tex.generateMipmaps = true; this.tex.flipY = false;
    this.screen = find('base.screen');
    this.screen.material = new THREE.MeshPhysicalMaterial({ color: '#000', emissive: '#fff', emissiveMap: this.tex, emissiveIntensity: 1.15, roughness: .08, clearcoat: 1, clearcoatRoughness: .04 });
    this.ring = find('base.light_ring'); this.ring.material = new THREE.MeshStandardMaterial({ color: '#111', emissive: C.green, emissiveIntensity: 2.4 });
    this.ball = find('mast.mast_ball'); this.ball.material = new THREE.MeshStandardMaterial({ color: C.amber, emissive: C.amber, emissiveIntensity: 1.3 });
    this.glow = new THREE.Mesh(new THREE.PlaneGeometry(.75, .75), new THREE.MeshBasicMaterial({ map: glowTex, transparent: true, opacity: .3, blending: THREE.AdditiveBlending, depthWrite: false }));
    this.glow.position.set(.24, 0, .004); this.glow.renderOrder = 2; this.shade = blob(.2, .8); this.shade.position.set(-.01, 0, .003);
    this.floor = new THREE.Group(); this.floor.add(this.glow, this.shade); this.root.add(this.floor);
    this.mods = this.makeModules(); base.add(...Object.values(this.mods));
    this.tag = this.makeTag();
    this.draw(0);
  }

  detail(on) { if (on !== this.fine) { this.fine = on; this.small.forEach((o) => { o.visible = on; }); } }      // screws and other tiny parts are left out from far away
  makeModules() {
    const teal = new THREE.MeshStandardMaterial({ color: C.teal, roughness: .4 }), navy = new THREE.MeshStandardMaterial({ color: C.navy, roughness: .45 }), amber = new THREE.MeshStandardMaterial({ color: C.amber, roughness: .4 });
    const b = (p, w, d, h, x, y, z, m) => { const q = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), m); q.position.set(x, y, z); q.castShadow = q.receiveShadow = true; p.add(q); };
    const tray = new THREE.Group(), sign = new THREE.Group(), survey = new THREE.Group();
    b(tray, .1, .17, .004, .123, 0, .1, teal); b(tray, .004, .17, .02, .173, 0, .108, teal); b(tray, .004, .17, .02, .075, 0, .108, teal); for (const s of [1, -1]) b(tray, .1, .004, .02, .123, s * .085, .108, teal);
    b(sign, .006, .16, .048, .082, 0, .101, navy);
    const t = new THREE.Mesh(new THREE.PlaneGeometry(.156, .044).rotateX(Math.PI / 2).rotateZ(Math.PI / 2), new THREE.MeshStandardMaterial({ map: label('ASK ME', { w: 512, h: 144, size: 92, bg: C.white, fg: C.navy }), roughness: .5 })); t.position.set(.0855, 0, .101); sign.add(t);
    b(survey, .05, .09, .04, .1, 0, .101, navy); b(survey, .008, .008, .024, .1, .03, .13, amber); b(survey, .002, .05, .015, .126, 0, .104, amber);
    return { tray, sign, survey };
  }
  makeTag() {
    this.tc = canvas(512, 128, () => {}); this.tt = texture(this.tc);
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: this.tt, transparent: true, depthTest: false, toneMapped: false })); s.scale.set(.30, .075, 1); s.position.z = .56; return s;
  }

  pose(a, dt) {   // a: x y z, w x y z, wheels, arms
    this.root.position.set(0, 0, 0);
    const b = this.node.base; b.position.set(a[0], a[1], a[2]); b.quaternion.set(a[4], a[5], a[6], a[3]);
    const yaw = Math.atan2(2 * (a[3] * a[6] + a[4] * a[5]), 1 - 2 * (a[5] ** 2 + a[6] ** 2));
    this.yaw = yaw; this.xy = [a[0], a[1]];
    this.floor.position.set(a[0], a[1], 0); this.floor.rotation.z = yaw; this.floor.visible = Math.abs(a[2]) < .05;
    this.wl.rotation.set(0, a[7], 0); this.wr.rotation.set(0, a[8], 0);
    this.arm.forEach((n, k) => { n.quaternion.copy(this.rest[k]).multiply(Q.setFromAxisAngle(Y, a[9 + k])); });
    this.mast.rotation.set(a[13], a[14], 0); this.spin += dt * 44; this.lidar.rotation.z = this.spin;
    this.tag.position.set(a[0], a[1], .46);
  }

  update(info, t, dt) {
    this.info = info;
    const col = LIGHT[info.light] ?? C.green;
    this.ring.material.emissive.set(col); this.glow.material.color.set(col);
    this.ring.material.emissiveIntensity = info.light === 'amber' ? 1.9 + Math.sin(t * 4) * .7 : 2.3;
    for (const [k, m] of Object.entries(this.mods)) m.visible = info.module === k;
    this.blink -= dt; const shut = this.blink < 0; if (this.blink < -.13) this.blink = 1.8 + Math.random() * 3.5;
    const f = info.face, key = JSON.stringify([f, info.caption, Math.round(info.battery * 100), info.charging, shut, info.state, f.mode === 'busy' || f.mode === 'wait' || f.mode === 'arrow' || f.mode === 'guide' ? Math.floor(t * 8) : 0]);
    if (key !== this.key) { this.key = key; this.draw(t, shut); }
    const tk = info.name + info.job + Math.round(info.battery * 100); if (tk !== this.tk && this.tag.visible) { this.tk = tk; this.drawTag(info, col); }
  }
  drawTag(n, col) {
    const g = this.tc.getContext('2d'); g.clearRect(0, 0, 512, 128); g.fillStyle = 'rgba(14,59,67,.88)'; g.beginPath(); g.roundRect(4, 8, 504, 112, 34); g.fill();
    g.fillStyle = col; g.beginPath(); g.arc(50, 64, 15, 0, 7); g.fill(); g.fillStyle = '#fffdf7'; g.textBaseline = 'middle'; g.font = `700 46px ${FONT}`; g.fillText(n.name, 82, 48); g.font = `400 31px ${FONT}`; g.fillStyle = '#cfe6e2'; g.fillText(`${n.job.replace('_', ' ')} · ${Math.round(n.battery * 100)}%`, 82, 91); this.tt.needsUpdate = true;
  }

  // ---- the face: 800 x 480 like the real screen ----
  draw(t, shut = false) {
    const g = this.g, n = this.info, f = n?.face ?? { mode: 'eyes' }; g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
    const bg = g.createLinearGradient(0, 0, 0, 480); bg.addColorStop(0, '#06151a'); bg.addColorStop(1, '#0a2229'); g.fillStyle = bg; g.fillRect(0, 0, 800, 480);
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineCap = g.lineJoin = 'round';
    const eyes = (y = 215, s = 1, look = 0, happy = false) => { for (const k of [-1, 1]) { const x = 400 + k * 125 * s + look; g.fillStyle = g.strokeStyle = '#7ff5e0'; g.shadowColor = '#34d3a6'; g.shadowBlur = 26;
      if (happy) { g.lineWidth = 24 * s; g.beginPath(); g.arc(x, y + 24 * s, 46 * s, Math.PI * 1.12, Math.PI * 1.88); g.stroke(); } else if (shut) { g.fillRect(x - 40 * s, y - 5, 80 * s, 11); } else { g.beginPath(); g.ellipse(x, y, 41 * s, 64 * s, 0, 0, 7); g.fill(); g.shadowBlur = 0; g.fillStyle = '#eafffb'; g.beginPath(); g.ellipse(x - 13 * s, y - 24 * s, 11 * s, 15 * s, 0, 0, 7); g.fill(); } } g.shadowBlur = 0; };
    const mouth = (y = 330, w = 60) => { g.strokeStyle = '#7ff5e0'; g.lineWidth = 11; g.beginPath(); g.arc(400, y - 30, w, .25 * Math.PI, .75 * Math.PI); g.stroke(); };
    const wrap = (text, y, h, size, w = 720) => { let s = size, lines; do { g.font = `700 ${s}px ${FONT}`; lines = ['']; for (const q of String(text).split(' ')) { const j = lines.length - 1, a = (lines[j] + ' ' + q).trim(); if (g.measureText(a).width > w && lines[j]) lines.push(q); else lines[j] = a; } s -= 2; } while ((lines.length * s * 1.42 > h || lines.some((q) => g.measureText(q).width > w)) && s > 16); lines.forEach((q, i) => g.fillText(q, 400, y + (i - (lines.length - 1) / 2) * s * 1.42)); };
    const arrow = (x, y, ang, s) => { g.save(); g.translate(x, y); g.rotate(ang); g.fillStyle = C.amber; g.shadowColor = C.amber; g.shadowBlur = 24; g.beginPath(); g.moveTo(0, -s); g.lineTo(s * .8, -s * .08); g.lineTo(s * .32, -s * .08); g.lineTo(s * .32, s); g.lineTo(-s * .32, s); g.lineTo(-s * .32, -s * .08); g.lineTo(-s * .8, -s * .08); g.closePath(); g.fill(); g.restore(); g.shadowBlur = 0; };
    const seen = (a) => Math.PI - a;             // a robot's left is the guest's right
    switch (f.mode) {
      case 'letter': g.fillStyle = '#fffdf7'; g.font = `800 440px ${FONT}`; g.textBaseline = 'alphabetic'; { const q = g.measureText(f.text), h = q.actualBoundingBoxAscent + q.actualBoundingBoxDescent; const k = Math.min(1.3, 400 / Math.max(h, 1), 700 / Math.max(q.width, 1)); g.translate(400, 240); g.scale(k, k); g.fillText(f.text, 0, (q.actualBoundingBoxAscent - q.actualBoundingBoxDescent) / 2); } break;
      case 'arrow': arrow(200, 190, seen(f.angle), 135 + 9 * Math.sin(t * 5)); g.fillStyle = '#fffdf7'; g.font = `800 92px ${FONT}`; g.fillText('EXIT', 555, 175); g.fillStyle = '#ffe2ab'; wrap(f.text, 390, 130, 40); break;
      case 'guide': eyes(150, .72); g.fillStyle = '#9fd9cf'; g.font = `400 34px ${FONT}`; g.fillText('Follow me to', 400, 290); g.fillStyle = '#fffdf7'; wrap(f.text, 372, 110, 72); break;
      case 'caption': eyes(95, .5); g.fillStyle = '#fffdf7'; wrap(f.text, 310, 280, 54); break;
      case 'happy': eyes(200, 1, 0, true); mouth(340, 70); break;
      case 'wait': eyes(190, .9, Math.sin(t * 2) * 40); g.fillStyle = C.amber; for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(340 + i * 60, 370, Math.floor(t * 3) % 3 === i ? 17 : 10, 0, 7); g.fill(); } break;
      case 'busy': eyes(180, .85); g.strokeStyle = C.amber; g.lineWidth = 14; g.beginPath(); g.arc(400, 370, 38, t * 4, t * 4 + 4.4); g.stroke(); break;
      case 'ask': eyes(150, .8); mouth(270, 46); g.fillStyle = C.teal; g.beginPath(); g.roundRect(220, 335, 360, 92, 28); g.fill(); g.fillStyle = '#fffdf7'; g.font = `700 48px ${FONT}`; g.fillText('Ask me', 400, 383); break;
      case 'rate': g.fillStyle = '#fffdf7'; g.font = `700 60px ${FONT}`; g.fillText('How was it?', 400, 82); for (const [x, c, up] of [[230, '#34d3a6', 1], [570, C.amber, 0]]) { g.fillStyle = c; g.beginPath(); g.arc(x, 250, 105, 0, 7); g.fill(); g.fillStyle = g.strokeStyle = '#0e3b43'; g.lineWidth = 13; for (const k of [-1, 1]) { g.beginPath(); g.arc(x + k * 38, 222, 13, 0, 7); g.fill(); } g.beginPath(); up ? g.arc(x, 258, 52, .15 * Math.PI, .85 * Math.PI) : g.arc(x, 322, 48, 1.2 * Math.PI, 1.8 * Math.PI); g.stroke(); } break;
      case 'qr': if (QR) { const k = Math.floor(400 / QR.rows.length), w = k * QR.rows.length; g.fillStyle = '#fff'; g.fillRect(40, 240 - w / 2 - 14, w + 28, w + 28); g.fillStyle = '#000'; QR.rows.forEach((r, y) => [...r].forEach((q, x) => q === '1' && g.fillRect(54 + x * k, 240 - w / 2 + y * k, k, k))); g.fillStyle = '#fffdf7'; g.textAlign = 'left'; g.font = `700 50px ${FONT}`; ['Scan me', 'for the map', 'and the', 'schedule'].forEach((q, i) => g.fillText(q, 490, 150 + i * 62)); g.textAlign = 'center'; } break;
      case 'battery': { const b = n.battery; g.strokeStyle = '#bfe0ff'; g.lineWidth = 12; g.beginPath(); g.roundRect(240, 130, 300, 150, 26); g.stroke(); g.fillStyle = '#bfe0ff'; g.fillRect(552, 178, 20, 54); g.fillStyle = b < .2 ? C.red : '#4aa3ff'; g.beginPath(); g.roundRect(256, 146, Math.max(14, 268 * b), 118, 16); g.fill(); g.fillStyle = '#fffdf7'; g.font = `800 74px ${FONT}`; g.fillText(`${Math.round(b * 100)}%`, 400, 360); break; }
      default: eyes(); mouth(355, 52);
    }
    g.setTransform(1, 0, 0, 1, 0, 0); g.textBaseline = 'middle';
    if (n && !['letter', 'qr'].includes(f.mode)) {
      g.textAlign = 'right'; g.font = `700 25px ${FONT}`; g.fillStyle = n.battery < .2 ? '#ff8a80' : '#7fb8b0'; g.fillText(`${n.charging ? '⚡' : ''}${Math.round(n.battery * 100)}%`, 780, 26); g.textAlign = 'left'; g.fillStyle = '#7fb8b0'; g.fillText(n.name, 20, 26);
      if (n.caption && !['caption', 'arrow', 'rate'].includes(f.mode)) { g.fillStyle = 'rgba(6,21,26,.92)'; g.fillRect(0, 398, 800, 82); g.textAlign = 'center'; g.fillStyle = '#ffe9bf'; wrap(n.caption, 440, 74, 34, 770); }
    }
    if (n?.latched) { g.fillStyle = C.red; g.fillRect(0, 418, 800, 62); g.textAlign = 'center'; g.fillStyle = '#fff'; g.font = `700 36px ${FONT}`; g.fillText('STOPPED: ' + n.state, 400, 450); }
    g.restore(); this.tex.needsUpdate = true;
  }
}
const Q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
