// Draws the building from the floor plan: walls with windows, door frames, floors, furniture, signs and plants.
// Everything uses simulator axes (x east, y north, z up); the parent group turns z up into y up.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { C, floorMaps, plaster, ceilingTile, label, poster } from './textures.js';

const std = (o) => new THREE.MeshStandardMaterial(o);
let M = null;
function materials() {
  if (M) return M;
  const pl = plaster();
  M = {
    wall: std({ map: pl, color: '#fbf8f1', roughness: .92 }), skirting: std({ color: C.navy, roughness: .45 }), frame: std({ color: '#5b4334', roughness: .5 }),
    metal: std({ color: '#aeb6b8', metalness: 1, roughness: .32 }), dark: std({ color: '#23292b', roughness: .55, metalness: .25 }), white: std({ color: '#f1eee6', roughness: .38 }),
    teal: std({ color: C.teal, roughness: .4 }), navy: std({ color: C.navy, roughness: .5 }), amber: std({ color: C.amber, roughness: .45 }),
    pot: std({ color: '#d8cfbd', roughness: .75 }), soil: std({ color: '#33251b', roughness: 1 }), leaf: std({ color: '#3f8f55', roughness: .55, side: THREE.DoubleSide }),
    glass: new THREE.MeshPhysicalMaterial({ color: '#d8eef0', roughness: .03, metalness: 0, transparent: true, opacity: .17, envMapIntensity: 2.2, clearcoat: 1, side: THREE.DoubleSide, depthWrite: false }),
    pane: std({ color: '#cfe6ee', roughness: .05, transparent: true, opacity: .12, envMapIntensity: 1.6, depthWrite: false, side: THREE.DoubleSide }),
    step: std({ color: '#cdc6b6', roughness: .7 }), nosing: std({ color: C.amber, roughness: .5 }), copper: std({ color: '#d8a24a', metalness: 1, roughness: .3 }),
    cloth: std({ color: '#dfeaec', roughness: .95 }), screen: std({ color: '#071013', roughness: .15, emissive: '#1b6f7a', emissiveIntensity: .6 }),
  };
  const f = floorMaps('wood');
  M.wood = std({ map: f.map, roughness: .5, color: '#f0dcc0' });
  M.floor = {};
  return M;
}
const box = (w, d, h, r = .008) => new RoundedBoxGeometry(w, d, h, 2, Math.min(r, w / 2.1, d / 2.1, h / 2.1));
const cyl = (r, h, r2 = r, n = 40) => new THREE.CylinderGeometry(r2, r, h, n).rotateX(Math.PI / 2);
function mesh(geo, mat, x = 0, y = 0, z = 0, cast = true) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = true;
  return m;
}
// a flat picture that stands upright and looks along +x of its group
export function sign(w, h, tex, glow = 0) {
  const g = new THREE.PlaneGeometry(w, h).rotateX(Math.PI / 2).rotateZ(Math.PI / 2);
  return new THREE.Mesh(g, std({ map: tex, roughness: .5, emissive: glow ? '#ffffff' : '#000000', emissiveMap: glow ? tex : null, emissiveIntensity: glow }));
}

export function buildSite(site) {
  const m = materials(), root = new THREE.Group(), outer = [], lamps = [], H = site.height, [W, D] = site.size;
  root.name = 'building';

  // ---- floors, with holes for the stairs ----
  for (const r of Object.values(site.rooms)) {
    const [x0, y0, x1, y1] = r.rect;
    const s = new THREE.Shape([[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map((p) => new THREE.Vector2(...p)));
    for (const [a, b, c, d] of site.pits) if (a >= x0 && c <= x1 && b >= y0 && d <= y1) {
      const e = .002; s.holes.push(new THREE.Path([[a, b + e], [c, b + e], [c, d], [a, d]].map((p) => new THREE.Vector2(...p))));
    }
    m.floor[r.floor] ??= std({ ...floorMaps(r.floor), roughness: 1, envMapIntensity: .8 });
    root.add(mesh(new THREE.ShapeGeometry(s), m.floor[r.floor], 0, 0, 0, false));
  }
  for (const [x0, y0, x1, y1] of site.pits) {
    const w = x1 - x0, cx = (x0 + x1) / 2;
    for (let k = 0; k < 4; k++) {
      const top = -.16 * (k + 1), back = y1 - .45 * k;
      root.add(mesh(new THREE.BoxGeometry(w, .45, .8), m.step, cx, back - .225, top - .4), mesh(new THREE.BoxGeometry(w, .04, .012), m.nosing, cx, back - .43, top + .003, false));
    }
    root.add(mesh(new THREE.BoxGeometry(w + .16, .07, .006), m.nosing, cx, y1 + .06, .003, false));
    for (const x of [x0 - .05, x1 + .05]) {                       // hand rails beside the opening
      root.add(mesh(cyl(.02, y1, .02, 12).rotateX(Math.PI / 2), m.metal, x, y1 / 2, .95));
      for (let y = .15; y <= y1; y += .75) root.add(mesh(cyl(.015, .95, .015, 12), m.metal, x, y, .475));
      root.add(mesh(new THREE.BoxGeometry(.02, y1, .85), m.step, x < cx ? x0 - .01 : x1 + .01, y1 / 2, -.43));
    }
  }

  // ---- walls ----
  const T = .12;
  const onOuter = (x0, y0, x1, y1) => (x0 === x1 && (x0 === 0 || x0 === W)) || (y0 === y1 && (y0 === 0 || y0 === D));
  for (const [x0, y0, x1, y1, kind] of site.walls) {
    const L = Math.hypot(x1 - x0, y1 - y0), g = new THREE.Group();
    g.position.set((x0 + x1) / 2, (y0 + y1) / 2, 0); g.rotation.z = Math.atan2(y1 - y0, x1 - x0);
    if (kind === 'glass') {
      g.add(mesh(new THREE.BoxGeometry(L, .02, 2.5), m.glass, 0, 0, 1.3, false));
      const n = Math.max(1, Math.round(L / 1.2));
      for (let i = 0; i <= n; i++) g.add(mesh(box(.05, .07, 2.6), m.dark, -L / 2 + i * L / n, 0, 1.3));
      for (const z of [.04, 2.58]) g.add(mesh(box(L, .07, .08), m.dark, 0, 0, z));
      const dots = mesh(new THREE.BoxGeometry(L - .1, .024, .06), m.amber, 0, 0, 1.25, false); g.add(dots);
      g.add(mesh(new THREE.BoxGeometry(L + T, T, H - 2.62), m.wall, 0, 0, (H + 2.62) / 2));
    } else {
      const holes = site.windows.map(([a, b, c, d]) => {           // windows that lie on this wall, along its length
        const u = (px, py) => ((px - x0) * (x1 - x0) + (py - y0) * (y1 - y0)) / L, v = (px, py) => Math.abs((px - x0) * (y1 - y0) - (py - y0) * (x1 - x0)) / L;
        return v(a, b) < .01 && v(c, d) < .01 && u(a, b) >= 0 && u(c, d) <= L + .01 ? [u(a, b) - L / 2, u(c, d) - L / 2] : null;
      }).filter(Boolean).sort((a, b) => a[0] - b[0]);
      const solid = (a, b, z0, z1) => { const q = new THREE.BoxGeometry(b - a, T, z1 - z0); const uv = q.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * (b - a), uv.getY(i) * (z1 - z0)); g.add(mesh(q, m.wall, (a + b) / 2, 0, (z0 + z1) / 2)); };
      let at = -L / 2 - T / 2;
      for (const [a, b] of holes) {
        solid(at, a, 0, H); solid(a, b, 0, .8); solid(a, b, 2.5, H); at = b;
        const w = b - a, c = (a + b) / 2, n = Math.max(1, Math.round(w / 1.1));
        g.add(mesh(new THREE.BoxGeometry(w, .012, 1.7), m.pane, c, 0, 1.65, false));
        for (let i = 0; i <= n; i++) g.add(mesh(box(.05, .1, 1.7), m.white, a + i * w / n, 0, 1.65));
        for (const z of [.82, 2.48]) g.add(mesh(box(w, .1, .05), m.white, c, 0, z));
        g.add(mesh(box(w + .1, .24, .03), m.white, c, 0, .8));
      }
      solid(at, L / 2 + T / 2, 0, H);
      for (const s of [1, -1]) g.add(mesh(box(L + T + .02, .014, .1, .004), m.skirting, 0, s * (T / 2 + .007), .05, false));
    }
    root.add(g);
    if (onOuter(x0, y0, x1, y1)) outer.push({ g, n: new THREE.Vector3(x0 === x1 ? (x0 === 0 ? -1 : 1) : 0, 0, y0 === y1 ? (y0 === 0 ? 1 : -1) : 0), p: new THREE.Vector3((x0 + x1) / 2, 0, -(y0 + y1) / 2) });
  }

  // ---- door frames in the gaps between walls ----
  const lines = {};
  for (const [x0, y0, x1, y1] of site.walls) {
    const k = x0 === x1 ? `x${x0}` : `y${y0}`;
    (lines[k] ??= []).push(x0 === x1 ? [Math.min(y0, y1), Math.max(y0, y1)] : [Math.min(x0, x1), Math.max(x0, x1)]);
  }
  const roomAt = (x, y) => Object.values(site.rooms).find((r) => x > r.rect[0] && y > r.rect[1] && x < r.rect[2] && y < r.rect[3]);
  for (const [k, segs] of Object.entries(lines)) {
    segs.sort((a, b) => a[0] - b[0]);
    for (let i = 0; i + 1 < segs.length; i++) {
      const a = segs[i][1], b = segs[i + 1][0], w = b - a, at = +k.slice(1);
      if (w < .7 || w > 2.2) continue;
      const g = new THREE.Group(), vert = k[0] === 'x', c = (a + b) / 2;
      g.position.set(vert ? at : c, vert ? c : at, 0); g.rotation.z = vert ? Math.PI / 2 : 0;
      g.add(mesh(new THREE.BoxGeometry(w, T, H - 2.2), m.wall, 0, 0, (H + 2.2) / 2));
      for (const s of [1, -1]) g.add(mesh(box(.06, T + .05, 2.2), m.frame, s * (w / 2 - .03), 0, 1.1));
      g.add(mesh(box(w, T + .05, .07), m.frame, 0, 0, 2.2));
      const p = vert ? [[at - .5, c], [at + .5, c]] : [[c, at - .5], [c, at + .5]], rooms = p.map((q) => roomAt(...q));
      const main = rooms.find((r) => r && !/corridor|hall$/i.test(r.label) || r?.label === 'Workshop hall');
      if (main && rooms.every(Boolean)) for (const s of [1, -1]) {
        const q = sign(Math.min(w, 1.3), .26, label(main.label)); q.rotation.z = s * Math.PI / 2; q.position.set(0, s * (T / 2 + .012), 2.5); g.add(q);
      }
      root.add(g);
      if (vert ? at === 0 || at === W : at === 0 || at === D) outer.push({ g, n: new THREE.Vector3(vert ? (at === 0 ? -1 : 1) : 0, 0, vert ? 0 : at === 0 ? 1 : -1), p: new THREE.Vector3(vert ? at : c, 0, vert ? -c : -at) });
    }
  }

  // ---- ceiling with light panels. Only seen from below ----
  const ceil = mesh(new THREE.PlaneGeometry(W, D).rotateX(Math.PI), std({ map: ceilingTile(), roughness: .95 }), W / 2, D / 2, H, false);
  const uv = ceil.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * W, uv.getY(i) * D);
  root.add(ceil);
  const sunBlock = mesh(new THREE.PlaneGeometry(W + .3, D + .3), new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false, side: THREE.DoubleSide }), W / 2, D / 2, H + .04); root.add(sunBlock);
  const lampMat = std({ color: '#ffffff', emissive: '#fff4e0', emissiveIntensity: 1.6 }), spots = [];
  for (let x = 2.0; x < W; x += 3) for (let y = 1.7; y < D; y += 2.7) spots.push([x, y]);
  const lamp = new THREE.InstancedMesh(new THREE.BoxGeometry(1.2, .3, .02), lampMat, spots.length), Q = new THREE.Matrix4();
  spots.forEach(([x, y], i) => lamp.setMatrixAt(i, Q.makeTranslation(x, y, H - .012))); root.add(lamp); lamps.push(lampMat);

  // ---- furniture, posters, signs ----
  for (const f of site.furniture) { const g = furniture(f, m); g.position.set(f.at[0], f.at[1], 0); g.rotation.z = f.at[2] * Math.PI / 180; root.add(g); }
  site.posters.forEach(([x, y, a, text], k) => {
    const g = new THREE.Group(); g.position.set(x, y, 1.55); g.rotation.z = a * Math.PI / 180;
    g.add(mesh(box(.02, .74, 1.04), m.dark, 0, 0, 0)); const p = sign(.68, .97, poster(text, k)); p.position.x = .012; g.add(p); root.add(g);
  });
  const exitTex = label('EXIT', { bg: '#0f7a4e', w: 384, h: 128, size: 84, icon: '🡒' });
  for (const [x, y] of Object.values(site.exit_signs)) {
    const g = new THREE.Group(); g.position.set(x, y, 2.42); g.rotation.z = x < W / 2 ? 0 : Math.PI; const s = sign(.55, .18, exitTex, 1.3); g.add(mesh(box(.04, .57, .2), m.white, -.022)); g.add(s); root.add(g);
  }

  // ---- charging bays and billboard stands ----
  const bays = site.bays.map(([x, y, a], i) => {
    const g = new THREE.Group(); g.position.set(x, y, 0); g.rotation.z = a;
    const led = std({ color: '#0b2b30', emissive: '#4aa3ff', emissiveIntensity: 1.4 });
    for (const s of [1, -1]) { g.add(mesh(cyl(.025, .42), m.teal, .06, s * .215, .21)); g.add(mesh(cyl(.0262, .02), led, .06, s * .215, .4, false)); }
    g.add(mesh(box(.04, .43, .2, .012), m.navy, 0, 0, .1), mesh(box(.008, .1, .026, .003), m.copper, .022, 0, .047, false), mesh(new THREE.BoxGeometry(.006, .3, .012), led, .022, 0, .165, false));
    g.add(mesh(box(.42, .5, .004, .002), m.navy, .22, 0, .001, false));
    const n = sign(.09, .09, label(String(i + 1), { w: 128, h: 128, size: 90 })); n.position.set(.024, 0, .115); g.add(n);
    root.add(g); return led;
  });
  for (const [name, [x, y, a]] of Object.entries(site.stands)) {
    const g = new THREE.Group(); g.position.set(x, y, 0); g.rotation.z = a;
    for (const s of [1, -1]) { g.add(mesh(cyl(.02, .42), m.teal, 0, s * .215, .21)); g.add(mesh(new THREE.SphereGeometry(.024, 20, 14), m.amber, 0, s * .215, .425)); }
    g.add(mesh(box(.024, .17, .008, .003), m.metal, 0, 0, .0075), mesh(box(.004, .17, .034, .0015), m.metal, .0095, 0, .023), mesh(box(.004, .17, .134, .0015), m.metal, -.0125, 0, .072), mesh(box(.04, .43, .016, .005), m.navy, -.05, 0, .008));
    const s = sign(.34, .07, label(name.replace('_', ' ').toUpperCase(), { w: 420, h: 88, size: 50 })); s.position.set(-.03, 0, .375); g.add(s);
    root.add(g);
  }
  mergeStatic(root, outer);
  // hidden outer walls must still keep the sun out: invisible copies that only cast shadows
  const dark = new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false }); root.updateMatrixWorld(true);
  for (const w of outer) w.g.traverse((o) => { if (o.isMesh && o.castShadow) { const q = new THREE.Mesh(o.geometry, dark); q.applyMatrix4(o.matrixWorld); q.castShadow = true; o.castShadow = false; root.attach(q); q.matrix.copy(root.matrixWorld.clone().invert().multiply(o.matrixWorld)); q.matrix.decompose(q.position, q.quaternion, q.scale); } });
  root.add(outside(W, D));
  return { root, outer, lamps, bays, lamp };
}

// Joins all still parts with the same material into one mesh: far fewer draw calls. Outer walls stay separate so they can be hidden.
function mergeStatic(root, outer) {
  root.updateMatrixWorld(true);
  const join = (top) => {
    const by = new Map(), inv = top.matrixWorld.clone().invert(), gone = [];
    top.traverse((o) => {
      if (!o.isMesh || o.isInstancedMesh || o.material.emissiveIntensity > 1.35 || o.material.colorWrite === false) return;
      if (top === root) for (let q = o; q; q = q.parent) if (outer.some((w) => w.g === q)) return;
      const k = o.material.uuid + o.castShadow; if (!by.has(k)) by.set(k, []); by.get(k).push(o); gone.push(o);
    });
    for (const list of by.values()) {
      if (list.length < 2) continue;
      const geo = list.map((o) => { let g = o.geometry.clone(); if (g.index) g = g.toNonIndexed(); for (const n of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(n)) g.deleteAttribute(n); return g.applyMatrix4(inv.clone().multiply(o.matrixWorld)); });
      const one = new THREE.Mesh(mergeGeometries(geo), list[0].material); one.castShadow = list[0].castShadow; one.receiveShadow = true;
      list.forEach((o) => o.removeFromParent()); top.add(one);
    }
  };
  outer.forEach((w) => join(w.g)); join(root);
}

function leaves(m, n, r, h, len) {
  const g = new THREE.PlaneGeometry(len * .3, len, 2, 6); const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const t = p.getY(i) / len + .5; p.setX(i, p.getX(i) * Math.sin(Math.PI * Math.min(.98, t * .93 + .06)) * 1.25); p.setZ(i, -t * t * len * .42 + Math.abs(p.getX(i)) * .35); p.setY(i, t * len); }
  g.computeVertexNormals();
  const out = new THREE.InstancedMesh(g, m.leaf, n), e = new THREE.Object3D(), c = new THREE.Color();
  for (let i = 0; i < n; i++) {
    const a = i * 2.4, k = i / n;
    e.position.set(Math.cos(a) * r * k * .5, Math.sin(a) * r * k * .5, h + k * .5); e.rotation.set(0, 0, a - Math.PI / 2); e.rotateX(Math.PI / 2 - .35 - .75 * (1 - k)); e.scale.setScalar(.75 + .4 * ((i * 7) % 5) / 5);
    e.updateMatrix(); out.setMatrixAt(i, e.matrix); out.setColorAt(i, c.setHSL(.36 + ((i * 13) % 7) * .008, .42, .26 + ((i * 5) % 9) * .018));
  }
  out.castShadow = true; out.receiveShadow = true; return out;
}

function furniture(f, m) {
  const g = new THREE.Group(), [w, d] = f.size ?? [1, 1], add = (...a) => { const q = mesh(...a); g.add(q); return q; };
  const face = (text, y, z, tw, s = 1) => { const q = sign(tw, tw * .2, label(text)); q.rotation.z = s * Math.PI / 2; q.position.set(0, y, z); g.add(q); };
  switch (f.kind) {
    case 'desk':
      add(box(w, d, .7, .015), m.white, 0, 0, .39); add(box(w + .06, d + .06, .035, .012), m.wood, 0, 0, .755); add(box(w - .04, d - .04, .06), m.navy, 0, 0, .03);
      add(box(w + .004, d + .004, .03, .004), m.amber, 0, 0, .62);
      if (f.label) for (const s of [1, -1]) face(f.label, s * (d / 2 + .004), .38, Math.min(1.4, w * .7), s);
      add(box(.42, .02, .27), m.dark, -w * .22, 0, .98); add(box(.39, .003, .235, .001), m.screen, -w * .22, -.0115, .985, false); add(cyl(.012, .12), m.metal, -w * .22, .01, .83); add(cyl(.09, .012), m.metal, -w * .22, .01, .78);
      break;
    case 'counter':
      add(box(w, d, .98, .015), m.wood, 0, 0, .49); add(box(w + .08, d + .08, .04, .012), m.dark, 0, 0, 1.02); face(f.label, -(d / 2 + .004), .62, 1.7, -1);
      add(box(1.1, .35, .3, .02), m.glass, .5, 0, 1.2, false); ['#d9843b', '#e9c46a', '#a3533a', '#7da65a'].forEach((c, i) => add(new THREE.SphereGeometry(.055, 20, 14), std({ color: c, roughness: .7 }), .15 + i * .23, 0, 1.1));
      add(box(.3, .25, .4, .02), m.metal, -.9, 0, 1.24); { const b = sign(2.2, .5, label('Chai · Samosa · Coffee · Lunch', { w: 1024, h: 232, size: 72, bg: '#20160f' }), .35); b.rotation.z = -Math.PI / 2; b.position.set(0, .28, 2.15); g.add(b); }
      break;
    case 'table':
      add(cyl(.24, .03), m.dark, 0, 0, .015); add(cyl(.035, 1.0), m.metal, 0, 0, .52); add(cyl(.36, .036, .36, 64), m.wood, 0, 0, 1.04);
      add(cyl(.035, .09, .042), m.white, .12, .08, 1.103); add(cyl(.09, .012), m.teal, -.1, -.06, 1.064); break;
    case 'column': add(cyl(.2, 3, .2, 64), m.white, 0, 0, 1.5); add(cyl(.215, .12, .205, 64), m.skirting, 0, 0, .06); add(cyl(.203, .06, .203, 64), m.amber, 0, 0, 1.4, false); break;
    case 'bench':
      for (let i = 0; i < 4; i++) add(box(w, d / 4 - .015, .035, .008), m.wood, 0, -d / 2 + (i + .5) * d / 4, .44);
      for (const s of [1, -1]) { add(box(.05, d - .04, .03), m.dark, s * (w / 2 - .12), 0, .41); add(box(.05, .05, .4), m.dark, s * (w / 2 - .12), d / 2 - .06, .2); add(box(.05, .05, .4), m.dark, s * (w / 2 - .12), -d / 2 + .06, .2); } break;
    case 'plant': add(cyl(.14, .4, .19, 48), m.pot, 0, 0, .2); add(cyl(.17, .01), m.soil, 0, 0, .385, false); add(cyl(.018, .5, .01, 10), m.frame, 0, 0, .6); g.add(leaves(m, 46, .3, .5, .55)); break;
    case 'bin': add(cyl(.145, .6, .16, 48), m.teal, 0, 0, .3); add(cyl(.165, .06, .15, 48), m.dark, 0, 0, .63); break;
    case 'door': add(box(w, d, 2.05, .008), std({ color: '#b3261e', roughness: .45 }), 0, 0, 1.025); for (const [h, z] of [[.72, .5], [.84, 1.45]]) add(box(.6, d + .012, h, .012), std({ color: '#941f1a', roughness: .5 }), 0, 0, z); for (const s of [1, -1]) add(box(.07, d + .02, 2.1, .008), m.white, s * .485, 0, 1.05); add(box(1.04, d + .02, .07, .008), m.white, 0, 0, 2.085); for (const s of [1, -1]) add(box(.12, .02, .022, .006), m.metal, .35, s * (d / 2 + .03), 1.0); break;
    case 'water': add(box(.34, .4, 1.0, .025), m.white, 0, 0, .5); add(cyl(.13, .34, .12), m.glass, 0, 0, 1.17, false); add(box(.05, .24, .22, .01), m.dark, -.16, 0, .72); for (const s of [1, -1]) add(box(.05, .03, .04), s > 0 ? m.teal : m.amber, -.19, s * .06, .78); break;
    case 'printer': add(box(.6, .6, .55, .03), m.white, 0, 0, .28); add(box(.6, .56, .38, .03), m.navy, 0, 0, .75); add(box(.4, .4, .02), m.white, -.05, 0, .955); add(box(.02, .22, .12), m.screen, -.3, .12, .86); break;
    case 'shelf': {
      for (const s of [1, -1]) add(box(.03, d, 1.9), m.wood, s * (w / 2 - .015), 0, .95);
      for (let i = 0; i < 6; i++) add(box(w, d, .025), m.wood, 0, 0, .04 + i * .37); add(box(w, .015, 1.86), m.wood, 0, 0, .95);
      const n = Math.floor(w / .042), t = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), std({ roughness: .75 }), n * 10), e = new THREE.Object3D(), c = new THREE.Color(); let k = 0;
      const pal = ['#8c2f39', '#2f5d62', '#d9a441', '#314e8c', '#e8dcc2', '#4f772d', '#6d597a', '#b5651d'];
      for (let r = 0; r < 5; r++) for (const s of [1, -1]) for (let i = 0; i < n; i++) {
        const h = .2 + ((i * 31 + r * 17 + s * 5) % 11) * .009; e.position.set(-w / 2 + .05 + i * (w - .1) / n, s * (d / 4 + .005), .055 + r * .37 + h / 2); e.scale.set(.028 + ((i * 7 + r) % 5) * .0025, d * .36, h); e.updateMatrix();
        t.setMatrixAt(k, e.matrix); t.setColorAt(k++, c.set(pal[(i * 5 + r * 3 + (s > 0 ? 1 : 4) + Math.floor(i / 6)) % 8]));
      }
      t.castShadow = t.receiveShadow = true; g.add(t);
      if (f.label) for (const s of [1, -1]) { const q = sign(.42, .13, label(f.label, { w: 420, h: 130, size: 60 })); q.rotation.z = s > 0 ? 0 : Math.PI; q.position.set(s * (w / 2 + .004), 0, 1.65); g.add(q); } break;
    }
    case 'stage': add(box(w, d, .4, .015), m.wood, 0, 0, .2); add(box(w, .02, .32), m.navy, 0, -d / 2 - .005, .18); add(box(.5, .4, 1.05, .03), m.navy, -w * .3, -.2, .925); add(box(3.4, .04, 1.5), m.dark, .4, d / 2 - .1, 1.75); add(box(3.3, .01, 1.42), m.screen, .4, d / 2 - .125, 1.75, false); break;
    case 'bed': add(box(w, d, .1), m.metal, 0, 0, .4); add(box(w - .04, d - .04, .14, .05), m.cloth, 0, 0, .52); add(box(w * .7, .3, .09, .04), m.white, 0, d / 2 - .25, .63); for (const a of [1, -1]) for (const b of [1, -1]) add(cyl(.02, .4), m.metal, a * (w / 2 - .06), b * (d / 2 - .06), .2); break;
  }
  return g;
}

// grass, paths and trees outside the windows
function outside(W, D) {
  const g = new THREE.Group();
  const lawn = mesh(new THREE.CircleGeometry(75, 48), std({ color: '#7fa863', roughness: 1 }), W / 2, D / 2, -.75, false); g.add(lawn);
  g.add(mesh(new THREE.BoxGeometry(W + 3, D + 3, .7), std({ color: '#cfc8b8', roughness: .9 }), W / 2, D / 2, -1.02, false));
  g.add(mesh(new THREE.BoxGeometry(16, 3, .04), std({ color: '#cbbfa8', roughness: .95 }), -8, D * .32, -.7, false));
  const n = 46, crown = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 2), std({ color: '#ffffff', roughness: 1 }), n * 3), trunk = new THREE.InstancedMesh(cyl(.13, 2.4, .09, 8), std({ color: '#6b4a32', roughness: 1 }), n), e = new THREE.Object3D(), c = new THREE.Color();
  for (let i = 0; i < n; i++) {
    const a = i * 2.399, r = 1.25 + ((i * 29) % 17) / 17, x = W / 2 + Math.cos(a) * (W / 2 + 5) * r, y = D / 2 + Math.sin(a) * (D / 2 + 6) * r, s = 1 + ((i * 11) % 7) / 8;
    e.rotation.set(0, 0, a); e.scale.setScalar(s); e.position.set(x, y, .3 * s); e.updateMatrix(); trunk.setMatrixAt(i, e.matrix);
    for (let k = 0; k < 3; k++) { e.position.set(x + Math.cos(a + k * 2) * .5 * s, y + Math.sin(a + k * 2) * .5 * s, (1.9 + k * .55) * s); e.scale.setScalar(s * (1.15 - k * .18)); e.updateMatrix(); crown.setMatrixAt(i * 3 + k, e.matrix); crown.setColorAt(i * 3 + k, c.setHSL(.27 + ((i * 3 + k) % 6) * .012, .38, .3 + ((i + k) % 5) * .022)); }
  }
  g.add(crown, trunk); return g;
}
