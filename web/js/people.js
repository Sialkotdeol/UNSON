// People: detailed models (Microsoft Rocketbox, prepared by tools/blender/people.py) that move with recorded human movements.
// The step size follows the same maths as sim/people.py, so feet are where the robots' sensors see them.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone } from 'three/addons/utils/SkeletonUtils.js';
import { rim, skin } from './surface.js';

const FAR = { low: 3, medium: 7, high: 12, ultra: 20 };      // metres from the camera where the simple model starts
const SHADES = [null, [.62, .78, 1.12], [1.15, .82, .66], [.72, 1.02, .8]];      // clothes of a second and third copy of the same person
const SHADOW = {}, models = {}, loader = new GLTFLoader(); let move = null, turns = null, steps = null;

export async function loadPeople() {
  const [m, b, w] = await Promise.all([fetch('/assets/people/motion.json').then((r) => r.json()), fetch('/assets/people/motion.bin').then((r) => r.arrayBuffer()), fetch('/assets/people/walk.json').then((r) => r.json())]);
  move = m; turns = new Int16Array(b); steps = w;
}
// only the people of this crowd are loaded
export const needPeople = (looks) => Promise.all([...new Set(looks.map((l) => l.id))].map(async (k) => {
  if (models[k]) return; const s = (await loader.loadAsync(`/assets/people/${k}.glb`)).scene, q = { scene: s };
  s.traverse((o) => { if (o.isMesh) { q.map = o.material.map; q.normalMap = o.material.normalMap; o.geometry.setAttribute('part', o.geometry.attributes.color); o.geometry.deleteAttribute('color'); roundHair(o.geometry); } }); q.map.anisotropy = 8; models[k] = q;
}));

// hair is made of thin sheets. It is lit like one round shape, or every sheet would shine differently
function roundHair(g) {
  const p = g.attributes.position, n = g.attributes.normal, k = g.attributes.part, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) if (k.getX(i) > .9) { v.set(p.getX(i) - .02, p.getY(i), p.getZ(i) - 1.6).normalize(); n.setXYZ(i, v.x, v.y, v.z); }
}

function material(m, look) {
  // hair and eyelashes are thin sheets: their soft edges use the samples inside a pixel (alpha to coverage)
  const mat = new THREE.MeshStandardMaterial({ map: m.map, normalMap: m.normalMap, alphaTest: .35, alphaToCoverage: true, side: THREE.DoubleSide, shadowSide: THREE.DoubleSide, roughness: .85, envMapIntensity: .8 });
  const tint = { value: new THREE.Vector3(...SHADES[look.shade % SHADES.length] ?? [1, 1, 1]) }; mat.userData = { tint };
  mat.onBeforeCompile = (s) => {
    s.uniforms.tint = tint;
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 part; varying float vPart;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvPart = part.x * 4.;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vPart; uniform vec3 tint;')
      .replace('#include <map_fragment>', '#include <map_fragment>\nif (vPart < 2.5) diffuseColor.rgb *= tint;')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n{ int p = int(vPart + .5); roughnessFactor = p == 3 ? .5 : p == 4 ? .75 : p == 0 ? .5 : .88; skinny = p == 3 ? 1. : 0.; }');
    s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>', THREE.ShaderChunk.normal_fragment_begin.replace('gl_FrontFacing ? 1.0 : - 1.0', '(gl_FrontFacing || vPart > 3.5) ? 1.0 : - 1.0')).replace('#include <normal_fragment_maps>', 'if (vPart < 3.5) {\n#include <normal_fragment_maps>\n}');
    skin(s); rim(s, .3);
  };
  mat.customProgramCacheKey = () => 'person'; return mat;
}

const stride = (v, g) => { if (v <= 0) return 0; const k = Math.min(1, v / .25); return Math.min(1, (v / steps[g].speed) ** .55) * k * k * (3 - 2 * k); };
const A = new THREE.Quaternion(), B = new THREE.Quaternion(), D = new THREE.Vector3(), ARM = ['R Clavicle', 'R UpperArm', 'R Forearm', 'R Hand'];
// the turn of bone k in a clip at frame f (may be 3.4), into q
function sample(clip, f, k, q) {
  const n = move.bones.length, i = Math.floor(f) % clip.frames, j = (i + 1) % clip.frames, a = (clip.at + i * n + k) * 4, b = (clip.at + j * n + k) * 4, t = f - Math.floor(f), s = turns[a] * turns[b] + turns[a + 1] * turns[b + 1] + turns[a + 2] * turns[b + 2] + turns[a + 3] * turns[b + 3] < 0 ? -t : t;
  return q.set(turns[a + 1] * (1 - t) + turns[b + 1] * s, turns[a + 2] * (1 - t) + turns[b + 2] * s, turns[a + 3] * (1 - t) + turns[b + 3] * s, turns[a] * (1 - t) + turns[b] * s).normalize();
}

class Person {
  constructor(look, i) {
    const m = models[look.id], mat = material(m, look); this.look = look; this.k = i * 3.7; this.root = new THREE.Group(); this.body = clone(m.scene); this.root.add(this.body); this.root.scale.setScalar(look.h / 1.75);
    this.body.traverse((o) => { if (o.isMesh) { o.material = mat; o.receiveShadow = true; o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0, .9), 1.25); this[o.name] = o; } });
    // the simple model throws the shadow, also when the detailed one is drawn
    const s = this.shade = new THREE.SkinnedMesh(this.far.geometry, SHADOW[look.id] ??= new THREE.MeshBasicMaterial({ map: m.map, alphaTest: .35, colorWrite: false, depthWrite: false, shadowSide: THREE.DoubleSide })); s.bind(this.far.skeleton, this.far.bindMatrix); s.castShadow = true; s.boundingSphere = this.far.boundingSphere; this.far.parent.add(s);
    const by = {}; this.body.traverse((b) => { if (b.isBone) by[b.name.replace(/_/g, ' ')] = b; }); this.bones = move.bones.map((n) => by[n]); this.loose = move.bones.map((n, k) => n.endsWith('Hand') && this.bones[k].quaternion.clone()); this.arm = move.bones.map((n) => ARM.includes(n));
    // the farthest bones of the feet and how high they are when the soles touch the floor
    this.body.updateMatrixWorld(true); const inv = this.body.matrixWorld.clone().invert(); this.soles = ['L Foot', 'R Foot', 'L Toe0', 'R Toe0'].map((n) => [by[n], D.setFromMatrixPosition(by[n].matrixWorld).applyMatrix4(inv).z]); this.hand = this.talk = this.size = 0;
  }
  pose(x, y, yaw, phase, speed, act, now, dt) {
    const g = this.look.gait, C = move.clips, w = stride(speed, g), t = now + this.k, ease = 1 - Math.exp(-dt * 6);
    this.hand += ((act === 1 ? 1 : 0) - this.hand) * ease; this.talk += ((act === 2 ? 1 : 0) - this.talk) * ease * .5; this.size += (w - this.size) * Math.min(1, dt * 12);
    const walk = C['walk_' + g], idle = C['idle_' + g], talk = C['talk_' + g], wave = C['wave_' + g], step = ((phase / 6.2831853) % 1 + 1) % 1 * walk.frames, up = wave.frames * (g === 'm' ? .42 : .32) + 3 * Math.sin(t * 3.2);
    this.bones.forEach((b, k) => {
      const q = b.quaternion; if (this.size < .999) { sample(idle, t * idle.fps % idle.frames, k, q); if (this.talk > .01) q.slerp(sample(talk, t * talk.fps % talk.frames, k, A), this.talk); }
      if (this.size > .001) { sample(walk, step, k, B); if (this.size < .999) q.slerp(B, this.size); else q.copy(B); }
      if (this.loose[k]) q.slerp(this.loose[k], .75);      // hands hang loose, almost in line with the arm
      if (this.hand > .01 && this.arm[k]) q.slerp(sample(wave, up, k, A), this.hand);
    });
    this.root.position.set(x, y, 0); this.root.rotation.z = yaw; this.root.updateMatrixWorld(true);
    // the lower foot stands on the floor
    const s = this.root.scale.x; let low = 9; for (const [b, rest] of this.soles) low = Math.min(low, b.matrixWorld.elements[13] - rest * s); this.root.position.z = -low;
  }
}

export class People {
  constructor(looks, camera) { this.root = new THREE.Group(); this.camera = camera; this.level = 'high'; this.list = looks.map((l, i) => { const p = new Person(l, i); this.root.add(p.root); return p; }); }
  update(list, dt) {
    const now = performance.now() / 1000, c = this.camera.position, far = FAR[this.level] ?? 12;
    this.now = [];
    this.list.forEach((p, i) => {
      const q = list[i]; p.root.visible = !!q; if (!q) return; this.now.push([q[0], q[1], q[4]]);
      p.pose(...q, now, dt); const d = Math.hypot(q[0] - c.x, q[1] + c.z, c.y - 1); p.near.visible = d < (p.near.visible ? far + 1 : far); p.far.visible = !p.near.visible;
      if (this.clear && Math.hypot(q[0] - c.x, q[1] + c.z) < 1.2 && c.y < 2.3) p.root.visible = false;      // nobody stands right in front of the lens
    });
  }
}
