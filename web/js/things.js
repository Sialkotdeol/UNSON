// Things that can move: the billboard, parcels, props, and the overlays (LiDAR, paths, zones, heat map, survey).
import * as THREE from 'three';
import { C, canvas, texture, FONT, label } from './textures.js';
import { blob } from './robots.js';

const std = (o) => new THREE.MeshStandardMaterial(o);
const box = (w, d, h, m, x = 0, y = 0, z = 0) => { const q = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), m); q.position.set(x, y, z); q.castShadow = q.receiveShadow = true; return q; };
const cyl = (r, h, m, x = 0, y = 0, z = 0) => { const q = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 24).rotateX(Math.PI / 2), m); q.position.set(x, y, z); q.castShadow = q.receiveShadow = true; return q; };

export function makeFree() {
  // billboard with its two real hand holes. Local x is the thin direction, +x is the front.
  const s = new THREE.Shape([[-.1485, -.069], [.1485, -.069], [.1485, .069], [-.1485, .069]].map((p) => new THREE.Vector2(...p)));
  for (const k of [1, -1]) s.holes.push(new THREE.Path([[k * .125 - .01, .009], [k * .125 + .01, .009], [k * .125 + .01, .039], [k * .125 - .01, .039]].map((p) => new THREE.Vector2(...p))));
  const g = new THREE.ExtrudeGeometry(s, { depth: .003, bevelEnabled: false }).translate(0, 0, -.0015), uv = g.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (g.attributes.normal.getZ(i) < -.5 ? -1 : 1) * uv.getX(i) / .297 + .5, uv.getY(i) / .138 + .5);      // printed on both sides, readable from both
  g.rotateX(Math.PI / 2).rotateZ(Math.PI / 2);
  const art = texture(canvas(1188, 552, (c) => {
    c.fillStyle = C.amber; c.fillRect(0, 0, 1188, 552); c.fillStyle = C.navy; c.fillRect(0, 440, 1188, 112); c.textAlign = 'center'; c.fillStyle = C.navy; c.font = `800 190px ${FONT}`; c.fillText('HALL B', 594, 235);
    c.font = `700 74px ${FONT}`; c.fillText('Keynote 11 AM', 594, 370); c.fillStyle = C.white; c.font = `700 62px ${FONT}`; c.fillText('UNISON · this way →', 594, 517);
  }));
  const board = new THREE.Mesh(g, [std({ map: art, roughness: .6 }), std({ color: '#fff', roughness: .7 })]); board.castShadow = board.receiveShadow = true;
  const parcel = new THREE.Group(); parcel.add(box(.06, .05, .04, std({ color: '#b98a58', roughness: .85 })), box(.0605, .012, .0405, std({ color: '#e8d9b8', roughness: .5 })));
  const bottle = new THREE.Group(); bottle.add(cyl(.022, .07, std({ color: '#4fa8c9', roughness: .15, transparent: true, opacity: .8 }), 0, 0, -.01), cyl(.0222, .03, std({ color: '#fffdf7', roughness: .6 }), 0, 0, -.01), cyl(.011, .02, std({ color: C.teal, roughness: .4 }), 0, 0, .035));
  return [board, parcel, bottle];
}
export function makeProps() {
  const card = std({ color: '#b98a58', roughness: .9 }), tape = std({ color: '#e8d9b8', roughness: .5 }), dark = std({ color: '#2a2d2f', roughness: .5 }), G = (...m) => { const g = new THREE.Group(); g.add(...m); return g; };
  const stripes = texture(canvas(512, 128, (c) => { c.fillStyle = '#fff'; c.fillRect(0, 0, 512, 128); c.fillStyle = C.red; for (let i = -2; i < 10; i++) { c.beginPath(); c.moveTo(i * 64, 128); c.lineTo(i * 64 + 40, 128); c.lineTo(i * 64 + 104, 0); c.lineTo(i * 64 + 64, 0); c.fill(); } })); stripes.wrapS = THREE.RepeatWrapping; stripes.repeat.x = 3;
  const seat = std({ color: '#d9732f', roughness: .5 }), chair = G(box(.42, .42, .03, seat, 0, 0, .45), box(.03, .4, .4, seat, -.2, 0, .7)); for (const a of [.19, -.19]) for (const b of [.19, -.19]) chair.add(cyl(.011, .44, std({ color: '#999', metalness: 1, roughness: .3 }), a, b, .22));
  const glass = G(new THREE.Mesh(new THREE.BoxGeometry(.02, 1.2, 2.1), new THREE.MeshPhysicalMaterial({ color: '#d8eef0', roughness: .03, transparent: true, opacity: .16, envMapIntensity: 2.4, clearcoat: 1, depthWrite: false })), box(.05, .05, 2.1, dark, 0, .6, 1.05), box(.05, .05, 2.1, dark, 0, -.6, 1.05), box(.05, 1.2, .05, dark, 0, 0, 2.1)); glass.children[0].position.z = 1.05;
  const wet = G(new THREE.Mesh(new THREE.CircleGeometry(.7, 48), new THREE.MeshPhysicalMaterial({ color: '#b8d4dd', roughness: .02, transparent: true, opacity: .42, envMapIntensity: 2.5, depthWrite: false }))); wet.children[0].position.z = .004;
  const blue = std({ color: '#2450a0', roughness: .35 }), rib = std({ color: '#183a7a', roughness: .4 }), steel = std({ color: '#c4c8cc', metalness: 1, roughness: .3 });
  const bag = G(box(.2, .32, .47, blue, 0, 0, .29), new THREE.Mesh(new THREE.CylinderGeometry(.1, .1, .32, 32), blue), new THREE.Mesh(new THREE.CapsuleGeometry(.014, .17, 6, 12), dark));   // a forgotten suitcase
  bag.children[1].position.z = .525; bag.children[2].position.z = .86; for (const y of [-.11, -.055, 0, .055, .11]) bag.add(box(.208, .024, .42, rib, 0, y, .3)); for (const y of [.12, -.12]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.03, .03, .03, 20), dark); w.position.set(0, y, .03); bag.add(w, cyl(.007, .24, steel, 0, y * .7, .74)); }
  return [G(box(.4, .3, .14, card, 0, 0, .07), box(.401, .05, .141, tape, 0, 0, .07)), chair, G(box(.1, 2.9, .56, std({ map: stripes, roughness: .6 }), 0, 0, .36), box(.4, .08, .1, dark, 0, 1.2, .05), box(.4, .08, .1, dark, 0, -1.2, .05)), glass, wet, G(box(.44, .44, .6, card, 0, 0, .3), box(.441, .06, .601, tape, 0, 0, .3)), bag];
}

export class Overlays {
  constructor(site) {
    this.root = new THREE.Group(); this.on = { lidar: false, paths: true, zones: false, camera: false, heat: false, names: true }; this.site = site;
    const N = site.robots.length, col = ['#34d3a6', '#f6a821', '#4aa3ff', '#ff7d9c', '#c792ea', '#9ccc65', '#ffd54f'];
    this.bots = Array.from({ length: N }, (_, i) => {
      const pts = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(200 * 3), 3)), new THREE.PointsMaterial({ color: col[i], size: .045, transparent: true, opacity: .95, toneMapped: false })); pts.frustumCulled = false;
      const path = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: col[i], transparent: true, opacity: .6, depthWrite: false, side: THREE.DoubleSide })); path.frustumCulled = false; path.renderOrder = 3;
      const ring = (r, c) => { const m = new THREE.Mesh(new THREE.RingGeometry(r - .012, r, 64), new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: .85, depthWrite: false })); m.position.z = .008; m.renderOrder = 3; return m; };
      const zone = new THREE.Group(); zone.add(ring(.70, C.amber), ring(.40, C.red));       // 0.6 m and 0.3 m from the robot's outline
      this.root.add(pts, path, zone); return { pts, path, zone, col: col[i] };
    });
    this.marks = Array.from({ length: 40 }, () => { const m = new THREE.Mesh(new THREE.TorusGeometry(.28, .014, 8, 40), new THREE.MeshBasicMaterial({ color: C.green, toneMapped: false })); m.visible = false; m.position.z = .03; this.root.add(m); return m; });
    const [W, D] = site.size; this.hc = canvas(W * 8, D * 8, () => {}); this.ht = texture(this.hc);
    this.heat = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshBasicMaterial({ map: this.ht, transparent: true, opacity: .75, depthWrite: false })); this.heat.position.set(W / 2, D / 2, .012); this.heat.renderOrder = 2; this.root.add(this.heat);
  }
  update(info, views) {
    let k = 0;
    info.robots.forEach((r, i) => {
      const b = this.bots[i], xy = views[i].xy ?? [0, 0]; if (!b) return;
      b.pts.visible = this.on.lidar; if (this.on.lidar) { const p = b.pts.geometry.attributes.position; r.scan.slice(0, 200).forEach((q, j) => p.setXYZ(j, q[0], q[1], .34)); p.needsUpdate = true; b.pts.geometry.setDrawRange(0, Math.min(r.scan.length, 200)); }
      b.path.visible = this.on.paths && r.path.length > 1; if (b.path.visible) ribbon(b.path.geometry, r.path, .022);
      b.zone.visible = this.on.zones; b.zone.position.set(xy[0], xy[1], 0);
      if (this.on.camera) for (const s of r.seen) if (k < this.marks.length) { const m = this.marks[k++]; m.visible = true; m.position.x = s.xy[0]; m.position.y = s.xy[1]; m.material.color.set(s.hand ? C.amber : C.green); }
      views[i].tag.visible = this.on.names;
    });
    for (; k < this.marks.length; k++) this.marks[k].visible = false;
    const S = info.survey?.points?.length ? info.survey : null; this.heat.visible = this.on.heat || !!S;
    if (this.heat.visible) this.drawHeat(info, S);
  }
  drawHeat(info, survey) {
    const g = this.hc.getContext('2d'), H = this.hc.height; g.clearRect(0, 0, this.hc.width, H);
    const spot = (x, y, r, c) => { const q = g.createRadialGradient(x * 8, H - y * 8, 0, x * 8, H - y * 8, r * 8); q.addColorStop(0, c + 'cc'); q.addColorStop(1, c + '00'); g.fillStyle = q; g.fillRect((x - r) * 8, H - (y + r) * 8, r * 16, r * 16); };
    if (survey) { const v = survey.points.map((p) => p[2]), a = Math.min(...v), b = Math.max(...v); for (const [x, y, q] of survey.points) { const k = (q - a) / Math.max(b - a, 1e-6); spot(x, y, .62, '#' + new THREE.Color().setHSL(.6 - .6 * k, .85, .5).getHexString()); } }
    if (this.on.heat) for (const r of info.robots) for (const s of r.seen) spot(s.xy[0], s.xy[1], 1.4, '#ff6a3d');
    this.ht.needsUpdate = true;
  }
}
function ribbon(g, path, w) {
  const v = [], n = [];
  for (let i = 0; i < path.length; i++) { const a = path[Math.max(i - 1, 0)], b = path[Math.min(i + 1, path.length - 1)], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, nx = -(b[1] - a[1]) / L * w, ny = (b[0] - a[0]) / L * w; v.push(path[i][0] + nx, path[i][1] + ny, .01, path[i][0] - nx, path[i][1] - ny, .01); if (i) n.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i, 2 * i - 1, 2 * i + 1); }
  g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setIndex(n);
}
