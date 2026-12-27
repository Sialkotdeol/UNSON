// People: one instanced mesh per body part, so 40 people cost only a few draw calls.
// The walking maths is the same as in sim/people.py.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

let parts = null;
export async function loadPeople() {
  const s = (await new GLTFLoader().loadAsync('/assets/people.glb')).scene; parts = {};
  s.traverse((o) => { if (o.isMesh) parts[o.name || o.parent.name] = o.geometry; });
}
const SEG = { torso: ['torso', 'skin', 'eyes', 'hair_short', 'hair_long'], uarm: ['upper_arm'], farm: ['forearm'], thigh: ['thigh'], shin: ['shin', 'shoe'] };

function pose(h, phase, speed, hand) {
  const s = h / 1.75, A = speed > .05 ? Math.min(.48, .12 + .27 * speed) : 0, hip = (.90 - .10 * A * Math.sin(phase) ** 2) * s, out = [['torso', 0, 0, hip, .04 * speed]];
  for (const [sg, ph] of [[1, phase], [-1, phase + Math.PI]]) {
    const th = -A * Math.sin(ph), kn = A * 1.5 * Math.max(0, Math.cos(ph)) ** 1.5;
    out.push(['thigh', 0, sg * .088 * s, hip, th], ['shin', -.44 * s * Math.sin(th), sg * .088 * s, hip - .44 * s * Math.cos(th), th + kn]);
    const up = hand && sg < 0, a = up ? Math.PI * .95 : .75 * A * Math.sin(ph), z = hip + .43 * s, y = sg * .205 * s;
    out.push(['uarm', 0, y, z, a], ['farm', -.28 * s * Math.sin(a), y, z - .28 * s * Math.cos(a), up ? a : a - .15 - .5 * A]);
  }
  return out;
}

export class People {
  constructor(looks) {
    this.looks = looks; this.root = new THREE.Group(); this.mesh = {}; this.n = {};
    const N = looks.length, rough = { skin: .55, eyes: .2, hair_short: .7, hair_long: .7, shoe: .5 };
    for (const [seg, list] of Object.entries(SEG)) for (const p of list) {
      const m = new THREE.InstancedMesh(parts[p], new THREE.MeshStandardMaterial({ roughness: rough[p] ?? .88 }), seg === 'torso' ? N : 2 * N);
      m.castShadow = p !== 'eyes'; m.receiveShadow = true; m.frustumCulled = false; m.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(m.count * 3), 3); this.mesh[p] = m; this.root.add(m);
    }
    this.col = looks.map((k, i) => { const c = (x) => new THREE.Color(x), shirt = c(k.shirt), skin = c(k.skin), tr = c(k.trousers); return { torso: shirt, upper_arm: shirt, skin, forearm: skin, eyes: c('#1a1a1a'), hair_short: c(k.hair), hair_long: c(k.hair), thigh: tr, shin: tr, shoe: c(i % 3 ? '#efefef' : '#2a2a2a') }; });
  }
  update(list) {
    for (const p in this.mesh) this.n[p] = 0;
    list.forEach((q, i) => {
      if (!q) return;
      const [x, y, yaw, ph, sp, hand] = q, k = this.looks[i], s = k.h / 1.75, c = Math.cos(yaw), t = Math.sin(yaw);
      for (const [seg, px, py, pz, pitch] of pose(k.h, ph, sp, hand)) {
        const a = Math.cos(pitch) * s, b = Math.sin(pitch) * s;
        M.set(c * a, -t * s, c * b, x + c * px - t * py, t * a, c * s, t * b, y + t * px + c * py, -b, 0, a, pz, 0, 0, 0, 1);
        for (const p of SEG[seg]) { if (p.startsWith('hair') && p !== 'hair_' + k.style) continue; const j = this.n[p]++; this.mesh[p].setMatrixAt(j, M); this.mesh[p].setColorAt(j, this.col[i][p]); }
      }
    });
    for (const p in this.mesh) { const m = this.mesh[p]; m.count = this.n[p]; m.instanceMatrix.needsUpdate = true; m.instanceColor.needsUpdate = true; }
  }
}
const M = new THREE.Matrix4();
