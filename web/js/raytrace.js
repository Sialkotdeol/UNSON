// Ray-traced photo: sends this exact moment (building, robots, people, light, camera) to Blender on this laptop.
// Blender follows real light rays (Cycles) and sends back a picture. See tools/blender/photo.py
import * as THREE from 'three';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { LOOKS } from './light.js';

// a person in the pose of this moment, as a plain shape without bones
function freeze(o) {
  const g = o.geometry, n = g.attributes.position.count, P = new Float32Array(n * 3), N = new Float32Array(n * 3), part = new Float32Array(n), a = new THREE.Vector3(), b = new THREE.Vector3(), k = 1e-3; o.skeleton.update();
  for (let i = 0; i < n; i++) { a.fromBufferAttribute(g.attributes.position, i); b.fromBufferAttribute(g.attributes.normal, i).multiplyScalar(k).add(a); o.applyBoneTransform(i, a); o.applyBoneTransform(i, b); a.toArray(P, i * 3); b.sub(a).normalize().toArray(N, i * 3); part[i] = Math.round(g.attributes.part.getX(i) * 4); }
  const q = new THREE.BufferGeometry(); q.setAttribute('position', new THREE.BufferAttribute(P, 3)); q.setAttribute('normal', new THREE.BufferAttribute(N, 3)); q.setAttribute('uv', g.attributes.uv); q.setAttribute('_PART', new THREE.BufferAttribute(part, 1)); if (g.index) q.setIndex(g.index); return q;
}
export async function raytrace({ site, built, robots, people, others, camera, focus, stop, light, size }) {
  const out = new THREE.Scene(), inv = built.root.parent.matrixWorld.clone().invert(), up = new THREE.Matrix4().makeRotationX(-Math.PI / 2), looks = {}, keep = new Map(); let cut = false;
  const put = (o, geo, mat) => { const m = o.isInstancedMesh ? new THREE.InstancedMesh(geo, mat, o.count) : new THREE.Mesh(geo, mat); if (o.isInstancedMesh) { m.instanceMatrix = o.instanceMatrix; m.instanceColor = o.instanceColor; } m.applyMatrix4(up.clone().multiply(inv).multiply(o.matrixWorld)); m.name = cut ? 'cut' : 'thing'; out.add(m); };
  const plain = (m) => { if (!keep.has(m)) { const q = m.clone(); q.onBeforeCompile = () => {}; q.lightMap = null; q.userData = {}; q.name = (m.userData.floor ? 'floor' : 'm') + keep.size; keep.set(m, q); } return keep.get(m); };
  const seen = (root) => root.traverseVisible((o) => {
    if (!o.isMesh || !o.material.isMeshStandardMaterial) return;                 // no name tags, painted glow or overlays: the rays make the real thing
    if (o.userData.parts) return o.userData.parts.forEach(([g, m]) => put(o, g, plain(m)));      // joined parts of a robot, each with its own material
    if (o.material.side === THREE.BackSide) { const g = o.geometry.clone(), p = g.attributes.position, n = g.attributes.normal; for (let i = 0; i < p.count; i++) p.setXYZ(i, p.getX(i) - n.getX(i) * .002, p.getY(i) - n.getY(i) * .002, p.getZ(i) - n.getZ(i) * .002); return put(o, g, plain(o.material)); }      // the back of a banner, just behind its front
    if (!o.isInstancedMesh || !o.instanceColor) return put(o, o.geometry, plain(o.material));
    const by = {}, c = new THREE.Color(), M = new THREE.Matrix4(); for (let i = 0; i < o.count; i++) { o.getColorAt(i, c); (by[c.getHexString()] ??= []).push(i); }
    for (const [h, l] of Object.entries(by)) { const m = plain(o.material).clone(), q = new THREE.InstancedMesh(o.geometry, m, l.length); m.name = 'm' + keep.size; keep.set(m, m); m.color.multiply(new THREE.Color('#' + h)); l.forEach((i, j) => { o.getMatrixAt(i, M); q.setMatrixAt(j, M); }); q.matrixWorld.copy(o.matrixWorld); put(q, o.geometry, m); }
  });
  // walls that the view leaves out so that we can look in: they still stop the light, but the camera looks through them
  const open = built.outer.filter((w) => !w.g.visible); seen(built.root); cut = true; open.forEach((w) => { w.g.visible = true; w.g.updateWorldMatrix(true, true); seen(w.g); w.g.visible = false; }); if (!built.lamp.visible) { built.lamp.visible = true; seen(built.lamp); built.lamp.visible = false; } cut = false;
  robots.forEach((r) => seen(r.root)); others.forEach((o) => seen(o));
  people.list.forEach((p, i) => { if (!p.root.visible) return; const near = p.near.visible, m = p.near.material; p.near.visible = true; p.near.updateWorldMatrix(true, true); const q = plain(m); q.name = 'person' + i; q.alphaTest = .42; looks[q.name] = m.userData.tint.value.toArray(); put(p.near, freeze(p.near), q); p.near.visible = near; });
  const glb = await new GLTFExporter().parseAsync(out, { binary: true, onlyVisible: false, maxTextureSize: 2048 }), L = LOOKS[light.name], c = (q, k) => new THREE.Color(q).multiplyScalar(k).toArray();
  const e = built.lamp.instanceMatrix.array, lamps = []; for (let i = 0; i < built.lamp.count; i++) lamps.push([e[i * 16 + 12], e[i * 16 + 13]]);
  const info = { height: site.height, lamps, people: looks, size, camera: camera.matrixWorld.elements, fov: camera.fov, focus, stop, sun: [L.dir, c(L.col, L.sun)], sky: c(...L.sky), lamp: c(...L.lamp), out: c(...L.out), exposure: L.exp };
  const text = new TextEncoder().encode(JSON.stringify(info)), r = await fetch('/raytrace', { method: 'POST', body: new Blob([new Uint32Array([text.length]), text, glb]) });
  if (!r.ok) throw new Error(await r.text()); return r.blob();
}
