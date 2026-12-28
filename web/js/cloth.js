// Hanging banners. The cloth is a net of points moved by Verlet integration: the next place of a point follows from where it is
// and where it was, then the threads pull neighbours back to their distance. Only for looks: they hang above everything the robots can touch.
import * as THREE from 'three';
import { C, FONT, canvas, texture } from './textures.js';
import { rim } from './surface.js';

const NX = 9, NY = 13, STEP = 1 / 60;
const picture = (title, line, bg) => texture(canvas(512, 700, (g) => {
  g.fillStyle = bg; g.fillRect(0, 0, 512, 700); g.fillStyle = C.amber; g.fillRect(0, 560, 512, 12); g.fillStyle = C.white; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = `800 92px ${FONT}`; g.fillText(title, 256, 470, 450); g.font = `400 36px ${FONT}`; g.fillText(line, 256, 625, 450);
  g.beginPath(); g.roundRect(136, 130, 240, 190, 60); g.fill(); g.fillStyle = '#071013'; g.beginPath(); g.roundRect(162, 160, 188, 128, 34); g.fill(); g.fillStyle = '#7ff5e0'; for (const x of [215, 297]) { g.beginPath(); g.ellipse(x, 222, 17, 27, 0, 0, 7); g.fill(); }
}));

class Banner {
  constructor([x, y, turn, title, line, bg], top) {
    this.w = .8; this.h = 1.0; this.t = 0; this.seed = x * 3 + y; this.root = new THREE.Group(); this.root.position.set(x, y, top - .04); this.root.rotation.z = turn;
    const n = NX * NY; this.p = new Float32Array(n * 3); this.old = new Float32Array(n * 3); const uv = [], ix = [];
    for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) { const k = (j * NX + i) * 3; this.p[k] = (i / (NX - 1) - .5) * this.w; this.p[k + 2] = -.12 - j / (NY - 1) * this.h; uv.push(i / (NX - 1), 1 - j / (NY - 1)); if (i && j) { const a = j * NX + i; ix.push(a - NX - 1, a - 1, a, a - NX - 1, a, a - NX); } }
    this.old.set(this.p);
    this.links = []; for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) { const a = j * NX + i, dx = this.w / (NX - 1), dy = this.h / (NY - 1); if (i) this.links.push([a, a - 1, dx]); if (j > 0) this.links.push([a, a - NX, dy]); if (i && j) this.links.push([a, a - NX - 1, Math.hypot(dx, dy)]); if (i > 1) this.links.push([a, a - 2, dx * 2]); }
    const g = this.geo = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(this.p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ix); g.computeVertexNormals();
    // two sheets, so that the text reads correctly from both sides
    const map = picture(title, line, bg), back = map.clone(); back.wrapS = THREE.RepeatWrapping; back.repeat.x = -1;
    for (const [m, side] of [[map, THREE.FrontSide], [back, THREE.BackSide]]) { const q = new THREE.MeshStandardMaterial({ map: m, side, shadowSide: THREE.DoubleSide, roughness: .95 }); q.onBeforeCompile = (s) => rim(s, .7); const o = new THREE.Mesh(g, q); o.castShadow = side === THREE.FrontSide; o.receiveShadow = true; o.frustumCulled = false; this.root.add(o); }
    const metal = new THREE.MeshStandardMaterial({ color: '#aeb6b8', metalness: 1, roughness: .35 }), bar = new THREE.Mesh(new THREE.CylinderGeometry(.012, .012, this.w + .06, 16).rotateZ(Math.PI / 2), metal); bar.position.z = -.12; this.root.add(bar);
    for (const s of [1, -1]) { const q = new THREE.Mesh(new THREE.CylinderGeometry(.002, .002, .16, 6).rotateX(Math.PI / 2), metal); q.position.set(s * this.w * .42, 0, -.04); this.root.add(q); }
  }
  // near: people as [x, y, speed]; somebody who walks past moves the air
  step(near) {
    const { p, old } = this, x0 = this.root.position.x, y0 = this.root.position.y; this.t += STEP; let gust = 0;
    for (const q of near) gust += q[2] * Math.exp(-((q[0] - x0) ** 2 + (q[1] - y0) ** 2) / .6);
    for (let a = NX; a < NX * NY; a++) { const k = a * 3, low = Math.floor(a / NX) / NY, wind = (.05 * Math.sin(this.t * .9 + this.seed + p[k] * 3) + .04 * Math.sin(this.t * 2.3 + this.seed * 2 + a * .13) + .55 * gust * Math.sin(this.t * 5 + a * .2)) * low;
      for (let c = 0; c < 3; c++) { const now = p[k + c], acc = c === 1 ? wind * 6 : c === 2 ? -9.81 : 0; p[k + c] = now + (now - old[k + c]) * .985 + acc * STEP * STEP; old[k + c] = now; } }
    for (let r = 0; r < 8; r++) for (const [a, b, d] of this.links) { const i = a * 3, j = b * 3, x = p[i] - p[j], y = p[i + 1] - p[j + 1], z = p[i + 2] - p[j + 2], l = Math.hypot(x, y, z) || 1e-6, fa = a < NX ? 0 : 1, fb = b < NX ? 0 : 1; if (!(fa + fb)) continue; const q = (l - d) / l / (fa + fb); p[i] -= x * q * fa; p[i + 1] -= y * q * fa; p[i + 2] -= z * q * fa; p[j] += x * q * fb; p[j + 1] += y * q * fb; p[j + 2] += z * q * fb; }
  }
}
const PLACES = {
  event: [[3.6, 8.2, -.4, 'UNISON', 'Five robots. One team.', C.teal], [6.2, 8.2, -.4, 'WELCOME', 'Ask a robot', C.navy], [15.6, 6.95, Math.PI / 2, 'TALKS', 'Auditorium', C.navy], [22.4, 6.95, Math.PI / 2, 'ROBOTS', 'Robotics lab', C.teal]],
  library: [[3, 1.2, 0, 'READ', 'Ask a robot', C.teal]],
};
export class Banners {
  constructor(site) { this.root = new THREE.Group(); this.left = 0; this.list = (PLACES[site.site] ?? []).map((q) => new Banner(q, site.height)); this.root.add(...this.list.map((b) => b.root)); for (const b of this.list) for (let i = 0; i < 90; i++) b.step([]); }
  update(dt, near) {
    this.left = Math.min(this.left + dt, 4 * STEP); let moved = false; while (this.left >= STEP) { this.left -= STEP; moved = true; this.list.forEach((b) => b.step(near)); }
    if (moved) for (const b of this.list) { b.geo.attributes.position.needsUpdate = true; b.geo.computeVertexNormals(); }
  }
}
