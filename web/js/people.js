// People: MakeHuman models with a skeleton (made by tools/blender/people.py), dressed in the simulation's colours.
// The walking maths is the same as in sim/people.py, so feet are where the robots' sensors see them.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone } from 'three/addons/utils/SkeletonUtils.js';
import { rim, skin } from './surface.js';

const CAST = ['m1', 'm2', 'm3', 'm4', 'm5', 'w1', 'w2', 'w3', 'c1', 'c2'], models = {};
const FAR = { low: 0, medium: 5, high: 9, ultra: 16 };      // metres from the camera where the simple model starts
const X = new THREE.Vector3(1, 0, 0), Y = new THREE.Vector3(0, 1, 0), Z = new THREE.Vector3(0, 0, 1);

export async function loadPeople() {
  const L = new GLTFLoader();
  await Promise.all(CAST.map(async (k) => {
    const s = (await L.loadAsync(`/assets/people/${k}.glb`)).scene; let map, normalMap;
    s.traverse((o) => { if (o.isMesh) { ({ map, normalMap } = o.material); o.geometry.setAttribute('part', o.geometry.attributes.color); o.geometry.deleteAttribute('color'); } });
    map.anisotropy = 8; const near = s.getObjectByName('near');
    models[k] = { scene: s, map, normalMap, mean: means(near.geometry, map.image) };
  }));
}
// the average colour of shirt, trousers, skin and hair in the picture: tinting starts from it
function means(geo, image) {
  const n = 256, c = document.createElement('canvas'); c.width = c.height = n; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(image, 0, 0, n, n);
  const d = g.getImageData(0, 0, n, n).data, sum = [0, 1, 2, 3].map(() => [0, 0, 0, 0]), uv = geo.attributes.uv, part = geo.attributes.part, lin = (v) => (v / 255) ** 2.2;
  for (let i = 0; i < uv.count; i++) {
    const p = Math.round(part.getX(i) * 4) - 1; if (p < 0) continue;
    const at = 4 * (Math.min(n - 1, Math.floor(uv.getY(i) * n)) * n + Math.min(n - 1, Math.floor(uv.getX(i) * n))); if (d[at + 3] < 200) continue;
    for (let k = 0; k < 3; k++) sum[p][k] += lin(d[at + k]); sum[p][3]++;
  }
  return sum.map((s) => new THREE.Vector3(...s.slice(0, 3)).divideScalar(Math.max(s[3], 1)).max(new THREE.Vector3(.004, .004, .004)));
}
function material(m, look) {
  const mat = new THREE.MeshStandardMaterial({ map: m.map, normalMap: m.normalMap, alphaTest: .42, roughness: .85, envMapIntensity: .7 });
  const v = (hex) => { const c = new THREE.Color(hex); return new THREE.Vector3(c.r, c.g, c.b); };
  const tint = { value: [v(look.shirt), v(look.trousers), v(look.skin), v(look.hair)] }, mean = { value: m.mean };
  mat.userData = { tint, mean };
  mat.onBeforeCompile = (s) => {
    s.uniforms.tint = tint; s.uniforms.mean = mean;
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 part; varying float vPart;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvPart = part.x * 4.;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vPart; uniform vec3 tint[4], mean[4];')
      .replace('#include <map_fragment>', `#include <map_fragment>
        { vec3 w = vec3(.3, .59, .11), c = diffuseColor.rgb; float l = dot(c, w); int p = int(vPart + .5);
          if (p == 1) diffuseColor.rgb = tint[0] * clamp(l / dot(mean[0], w), .25, 1.9);
          else if (p == 2) diffuseColor.rgb = tint[1] * clamp(l / dot(mean[1], w), .25, 2.2);
          else if (p == 3) diffuseColor.rgb = c * mix(vec3(1.), tint[2] / mean[2], .7);
          else if (p == 4) diffuseColor.rgb = mix(c, tint[3] * clamp(l / dot(mean[3], w), .3, 2.5), .85); }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n{ int p = int(vPart + .5); roughnessFactor = p == 3 ? .52 : p == 4 ? .48 : p == 0 ? .5 : .9; skinny = p == 3 ? 1. : 0.; }');
    skin(s); rim(s, .7);
  };
  mat.customProgramCacheKey = () => 'person'; return mat;
}

const dark = (hex) => { const c = new THREE.Color(hex); return c.r + c.g + c.b < .32; };
function choose(look, i) {
  const long = look.style === 'long';
  if (look.size === 'child') return long ? 'c2' : 'c1';
  if (dark(look.skin)) return long ? 'w3' : 'm3';
  if (long) return i % 2 ? 'w1' : 'w2';
  return look.hair.toUpperCase() === '#8A8A8A' ? 'm4' : ['m1', 'm2', 'm5'][i % 3];
}

class Person {
  constructor(look, i) {
    const m = models[choose(look, i)], mat = material(m, look); this.look = look; this.k = i * 1.7; this.root = new THREE.Group(); this.body = clone(m.scene); this.root.add(this.body);
    this.root.scale.setScalar(look.h / 1.75); this.body.updateMatrixWorld(true);
    this.body.traverse((o) => { if (o.isMesh) { o.material = mat; o.castShadow = o.receiveShadow = true; o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0, .9), 1.25); this[o.name] = o; } });
    // every bone that moves, parents first, with its resting turn in the person's own frame
    this.bones = []; const inv = this.root.getWorldQuaternion(new THREE.Quaternion()).invert(), at = {};
    this.near.skeleton.bones.forEach((b) => { at[b.name] = b.getWorldPosition(new THREE.Vector3()).divideScalar(look.h / 1.75); });
    this.body.traverse((b) => { if (b.isBone && !/thumb|index|middle|ring|pinky/.test(b.name)) this.bones.push({ b, rest: inv.clone().multiply(b.getWorldQuaternion(new THREE.Quaternion())), local: b.quaternion.clone(), now: new THREE.Quaternion(), turn: null }); });
    this.by = Object.fromEntries(this.bones.map((q) => [q.b.name, q])); for (const q of this.bones) q.up = this.by[q.b.parent?.name] ?? null;
    this.base = this.bones[0].up ? null : inv.clone().multiply(this.bones[0].b.parent.getWorldQuaternion(new THREE.Quaternion()));
    this.L1 = at.thigh_l.z - at.calf_l.z; this.L2 = at.calf_l.z - at.foot_l.z; this.hand = 0;
  }
  turn(name, axis, a) { const q = this.by[name]; if (q) (q.turn ??= new THREE.Quaternion()).setFromAxisAngle(axis, a); }
  pose(x, y, yaw, phase, speed, hand, now) {
    const A = speed > .05 ? Math.min(.48, .12 + .27 * speed) : 0, t = now + this.k, still = 1 - Math.min(1, speed * 3), sway = Math.sin(phase); let drop = 0;
    this.hand += ((hand ? 1 : 0) - this.hand) * .12; let low = -9;
    for (const [s, sg, ph] of [['l', 1, phase], ['r', -1, phase + Math.PI]]) {
      const th = -A * Math.sin(ph), kn = A * 1.5 * Math.max(0, Math.cos(ph)) ** 1.5, a = .75 * A * Math.sin(ph);
      this.turn('thigh_' + s, Y, th); this.turn('calf_' + s, Y, th + kn); this.turn('foot_' + s, Y, th > 0 ? (th + kn) * .75 : (th + kn) * .5);      // toes push off behind, heel lands in front
      low = Math.max(low, this.L1 * Math.cos(th) + this.L2 * Math.cos(th + kn));
      if (sg < 0 && this.hand > .02) { this.turn('upperarm_r', X, -2.72 * this.hand); this.turn('lowerarm_r', X, -(2.95 + .12 * Math.sin(t * 5)) * this.hand); this.turn('hand_r', X, -(3 + .2 * Math.sin(t * 5)) * this.hand); this.turn('clavicle_r', X, -.35 * this.hand); } else {
        const e = a - .15 - .5 * A; this.turn('upperarm_' + s, Y, a + .02 * Math.sin(t * .7 + sg)); this.turn('lowerarm_' + s, Y, e); this.turn('hand_' + s, Y, e * .8); this.turn('clavicle_' + s, X, 0); }
    }
    drop = low - this.L1 - this.L2;
    // hips and shoulders turn against each other; a standing person breathes, shifts and looks around
    this.turn('pelvis', Z, -.10 * sway * A * 2); this.turn('spine_02', Y, .04 * speed + .012 * Math.sin(t * 1.6) * still); this.turn('spine_03', Z, .12 * sway * A * 2 + .05 * Math.sin(t * .31) * still);
    this.turn('neck_01', Z, .10 * Math.sin(t * .27) * still); this.turn('head', Z, .28 * Math.sin(t * .23) * Math.sin(t * .11) * still);
    for (const q of this.bones) {
      const up = q.up ? q.up.now : this.base;
      if (q.turn) { q.now.copy(q.turn).multiply(q.rest); q.b.quaternion.copy(I.copy(up).invert().multiply(q.now)); } else q.now.copy(up).multiply(q.local);
    }
    this.root.position.set(x, y, drop * this.root.scale.x); this.root.rotation.z = yaw;
  }
}
const I = new THREE.Quaternion();

export class People {
  constructor(looks, camera) { this.root = new THREE.Group(); this.camera = camera; this.level = 'high'; this.list = looks.map((l, i) => { const p = new Person(l, i); this.root.add(p.root); return p; }); }
  update(list) {
    const now = performance.now() / 1000, c = this.camera.position, far = FAR[this.level] ?? 9;
    this.now = [];
    this.list.forEach((p, i) => {
      const q = list[i]; p.root.visible = !!q; if (!q) return; this.now.push([q[0], q[1], q[4]]);
      p.pose(...q, now); const d = Math.hypot(q[0] - c.x, q[1] + c.z, c.y - 1); p.near.visible = d < far; p.far.visible = !p.near.visible;
      if (this.clear && Math.hypot(q[0] - c.x, q[1] + c.z) < 1.5 && c.y < 2.3) p.root.visible = false;      // nobody stands right in front of the lens
    });
  }
}
