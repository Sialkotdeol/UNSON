// Light. The building's light is worked out in Blender (tools/blender/light.py) and stored in pictures: lamps, sky and
// bounced sun. The sun itself and all shadows of people and robots are live. A grid of probes gives moving things the light of the place where they are.
import * as THREE from 'three';
import { GroundedSkybox } from 'three/addons/objects/GroundedSkybox.js';
import { NOISE } from './surface.js';
import { LightProbeGridWebGL } from 'three/addons/lighting/LightProbeGridWebGL.js';

// sun: strength and direction; sky and lamp: how much of the baked light is used; out: brightness of the view outside
export const LOOKS = {
  day: { sun: 5, col: '#ffeacd', dir: [-.38, .72, .78], sky: ['#dcebff', 2.3], lamp: ['#fbf6f0', .84], out: ['#ffffff', 1.8], exp: 1.02, top: .7 },
  evening: { sun: 3.6, col: '#ffb073', dir: [-1.0, .42, .62], sky: ['#c4aeb4', .9], lamp: ['#fff0dc', .85], out: ['#ffc79c', .8], exp: 1.05, top: .8 },
  night: { sun: .12, col: '#8fb0ff', dir: [.5, 1, .6], sky: ['#4a5672', .04], lamp: ['#ffeacf', .27], out: ['#2a3a60', .12], exp: 1.35, top: .3 },
};
const lin = (c, k) => { const q = new THREE.Color(c).multiplyScalar(k); return new THREE.Vector3(q.r, q.g, q.b); };

// moving things take their soft light from the probes, not from the reflection picture as well
THREE.ShaderChunk.lights_fragment_maps = THREE.ShaderChunk.lights_fragment_maps.replace('defined( ENVMAP_TYPE_PMREM )', 'defined( ENVMAP_TYPE_PMREM ) && NUM_LIGHT_PROBE_GRIDS == 0');

// a softer version of the probe maths: strong light from one window must not make the other side black
THREE.ShaderChunk.lightprobes_pars_fragment = THREE.ShaderChunk.lightprobes_pars_fragment.replaceAll('0.511664', '0.42').replaceAll('0.429043', '0.2').replaceAll('0.743125', '0.35').replaceAll('0.247708', '0.117').replace('max( result, vec3( 0.0 ) )', 'max( result, c0 * 0.3 )')
  .replace(/bool isInsideLightProbeGrid\([^)]*\) \{/, '$&\n\treturn all( greaterThan( worldPos, probesMin - 1. ) ) && all( lessThan( worldPos, probesMax + 1. ) );');

const PIC = { tLamp: { value: null }, tSky: { value: null }, tSun: { value: null }, range: { value: new THREE.Vector3(1, 1, 1) }, cLamp: { value: new THREE.Vector3() }, cSky: { value: new THREE.Vector3() }, cSun: { value: new THREE.Vector3() } };
const MIRROR = { tMirror: { value: null }, mirror: { value: new THREE.Matrix4() }, shine: { value: 0 } };

// a building material that uses the stored light
function stored(mat, floor) {
  if (mat.userData.stored) return; mat.userData.stored = true;
  mat.lightMap = PIC.tLamp.value; mat.lightMap.channel = 1; mat.needsUpdate = true;
  mat.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, PIC, MIRROR);
    let begin = THREE.ShaderChunk.lights_fragment_begin, maps = THREE.ShaderChunk.lights_fragment_maps;
    // light number 1 is the lamp light: its shadow only dims the stored light under people and robots
    const mark = 'getDirectionalLightInfo( directionalLight, directLight );', at = begin.indexOf('RE_Direct( directLight', begin.indexOf(mark));
    begin = begin.slice(0, at) + '#if UNROLLED_LOOP_INDEX == 1\nshade = directLight.color.g / max( directionalLight.color.g, 1e-4 ); directLight.color = vec3( 0. );\n#endif\n' + begin.slice(at);
    begin = begin.replace(/#if NUM_LIGHT_PROBE_GRIDS > 0/, '#if 0').replace(/irradiance \+= getHemisphereLightIrradiance\([^;]*;/, '');
    maps = maps.replace(/vec4 lightMapTexel[\s\S]*?irradiance \+= lightMapIrradiance;/, `
      vec3 a = texture2D( tLamp, vLightMapUv ).rgb, b = texture2D( tSky, vLightMapUv ).rgb, c = texture2D( tSun, vLightMapUv ).rgb;
      stored = a * a * range.x * cLamp * mix( .5, 1., shade ) + b * b * range.y * cSky * mix( .8, 1., shade ) + c * c * range.z * cSun;
      irradiance += stored;`);
    const wet = floor ? `{ vec4 q = mirror * vec4( vWorld, 1. ); vec2 uv = q.xy / q.w; float l = material.roughness * 7.; vec2 e = normal.xy * 0.; vec3 m = vec3( 0. );
      float d = .0011 * exp2( l ); for ( int i = 0; i < 4; i ++ ) { float t = float( i ) * 1.571 + 6.283 * fract( 52.98 * fract( dot( gl_FragCoord.xy, vec2( .0671, .00584 ) ) ) ); m += textureLod( tMirror, uv + vec2( cos( t ), sin( t ) ) * d, max( l - .6, 0. ) ).rgb * .25; }
      radiance = mix( radiance, m, shine ); }` : 'radiance *= clamp( dot( stored, vec3( .333 ) ) * .6, .12, 1. );';
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWorld;').replace('#include <project_vertex>', '#include <project_vertex>\nvWorld = ( modelMatrix * vec4( transformed, 1. ) ).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vWorld; uniform sampler2D tLamp, tSky, tSun, tMirror; uniform vec3 range, cLamp, cSky, cSun; uniform mat4 mirror; uniform float shine;' + (floor ? NOISE : ''))
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>' + (floor ? '\nroughnessFactor *= mix( .7, 1.45, smoothstep( .3, .7, fbm3( vWorld * vec3( .7, 1., .7 ) ) ) ) * mix( .92, 1.1, noise3( vWorld * 9. ) );      // where many people walk, the polish is dull' : ''))
      .replace('#include <lights_fragment_begin>', 'float shade = 1.; vec3 stored = vec3( 0. );\n' + begin).replace('#include <lights_fragment_maps>', maps + '\n' + wet);
  };
  mat.customProgramCacheKey = () => (floor ? 'stored-floor' : 'stored');
}

export class Light {
  constructor(renderer, scene, camera) {
    Object.assign(this, { renderer, scene, camera, level: 'high', name: '', site: null, baked: false });
    this.sun = new THREE.DirectionalLight('#fff', 3); this.top = new THREE.DirectionalLight('#fff3df', 1); this.sky = new THREE.HemisphereLight('#dfeaf0', '#b9a58a', .8);
    this.sun.castShadow = this.top.castShadow = true; this.sun.shadow.autoUpdate = this.top.shadow.autoUpdate = false; scene.add(this.sun, this.sun.target, this.top, this.top.target, this.sky);
    this.pmrem = new THREE.PMREMGenerator(renderer); this.pics = new THREE.TextureLoader();
    const t = this.pics.load('/textures/outside.webp'); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    this.out = new GroundedSkybox(t, 7, 95, 64); this.out.position.y = 7 - .8; this.out.rotation.y = 2.2; this.out.renderOrder = -10; scene.add(this.out);
    this.mirrorCam = new THREE.PerspectiveCamera(); this.rt = null; this.probe = null; this.todo = -1; this.air = new THREE.Color();
  }
  async setSite(d, built, moving) {
    this.site = d; this.built = built; this.moving = moving; this.name = ''; this.baked = false; this.todo = -1;
    if (this.probe) { this.scene.remove(this.probe); this.probe.dispose(); this.probe = null; }
    MIRROR.shine.value = 0; const me = this.serial = (this.serial ?? 0) + 1;
    const r = await fetch(`/textures/light/${d.site}.json`).catch(() => null); if (!r?.ok || me !== this.serial) return;
    const j = await r.json(), n = built.fixed.map((o) => o.geometry.attributes.position.count);
    if (j.counts.length !== n.length || j.counts.some((c, i) => c !== n[i])) return console.warn('The stored light belongs to an older floor plan. Run tools/blender/build.sh');
    const uv = new Uint16Array(await (await fetch(`/textures/light/${d.site}.bin`)).arrayBuffer()), get = async (k) => { const t = await this.pics.loadAsync(`/textures/light/${d.site}_${k}.webp`); t.flipY = true; t.channel = 1; t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; return t; };
    this.maps = Object.fromEntries(await Promise.all(['lamp', 'sky', 'sun_day', 'sun_evening'].map(async (k) => [k, await get(k)]))); this.range = j.range; if (me !== this.serial) return;
    PIC.tLamp.value = this.maps.lamp; PIC.tSky.value = this.maps.sky; let at = 0;
    built.fixed.forEach((o, i) => { o.geometry.setAttribute('uv1', new THREE.BufferAttribute(uv.subarray(at * 2, (at + n[i]) * 2), 2, true)); at += n[i]; stored(o.material, !!o.material.userData.floor); });
    this.baked = true; const now = this.wanted ?? 'day'; this.name = ''; this.look(now);
  }
  look(name) {
    this.wanted = name; if (name === this.name || !this.site) return; this.name = name;
    const L = LOOKS[name], [W, D] = this.site.size, H = this.site.height, c = new THREE.Vector3(W / 2, 0, -D / 2), { sun, top, sky } = this;
    this.out.material.color.set(L.out[0]).multiplyScalar(L.out[1]); this.renderer.toneMappingExposure = L.exp;
    sun.color.set(L.col); sun.intensity = L.sun; sun.position.copy(c).addScaledVector(new THREE.Vector3(...L.dir).normalize(), 30); sun.target.position.copy(c);
    const R = Math.hypot(W, D) / 2 + 1; Object.assign(sun.shadow.camera, { left: -R, right: R, top: R, bottom: -R, near: 1, far: 70 }); sun.shadow.camera.updateProjectionMatrix(); sun.shadow.bias = -.0004; sun.shadow.normalBias = .03; sun.shadow.radius = 3;
    // the lamp light starts just under the ceiling, so the ceiling does not block it
    top.position.copy(c).add(new THREE.Vector3(0, H - .06, 0)); top.target.position.copy(c); Object.assign(top.shadow.camera, { left: -W / 2 - .3, right: W / 2 + .3, top: D / 2 + .3, bottom: -D / 2 - .3, near: .01, far: H + 1 }); top.shadow.camera.up.set(0, 0, -1); top.shadow.camera.updateProjectionMatrix(); top.shadow.bias = -.0006; top.shadow.normalBias = .03; top.shadow.radius = 9;
    top.color.set(L.lamp[0]); top.intensity = this.baked ? L.top : L.top * 2.6; sky.intensity = this.baked ? 0 : L.lamp[1] * 1.4 + .15;
    this.built.lamps.forEach((m) => { m.emissive.set(L.lamp[0]); m.emissiveIntensity = Math.max(.35, 7 * L.lamp[1]); });
    PIC.cLamp.value.copy(lin(...L.lamp)); PIC.cSky.value.copy(lin(...L.sky)); PIC.cSun.value.copy(lin(L.col, L.sun));
    this.air.set(L.lamp[0]).multiplyScalar(L.lamp[1] * .07).add(new THREE.Color(L.sky[0]).multiplyScalar(L.sky[1] * .02));      // how bright haze is without sun
    if (this.baked) { const k = name === 'evening' ? 'sun_evening' : 'sun_day'; PIC.tSun.value = this.maps[k]; PIC.range.value.set(this.range.lamp, this.range.sky, this.range[k]); }
    sun.shadow.needsUpdate = true; this.todo = 0;
  }
  hide(f) { const v = this.moving.map((o) => o.visible); this.moving.forEach((o) => { o.visible = false; }); f(); this.moving.forEach((o, i) => { o.visible = v[i]; }); }
  // after a change of light: a new reflection picture, then the probes, a few in every frame
  refresh() {
    const { renderer, scene } = this, [W, D] = this.site.size, tone = renderer.toneMapping; renderer.toneMapping = THREE.NoToneMapping;
    if (this.todo === 0) this.hide(() => {
      this.top.shadow.needsUpdate = true; const rt = new THREE.WebGLCubeRenderTarget(256, { type: THREE.HalfFloatType }), cam = new THREE.CubeCamera(.1, 150, rt); cam.position.set(Math.min(W * .3, 8), 1.5, -D * .42); scene.add(cam); cam.update(renderer, scene); scene.remove(cam);
      this.env?.dispose(); this.env = this.pmrem.fromCubemap(rt.texture); scene.environment = this.env.texture; scene.environmentIntensity = 1; rt.dispose();
      if (this.baked && !this.probe) { this.probe = new LightProbeGridWebGL(W, 2.6, D, Math.round(W / 1.6), 2, Math.round(D / 1.6)); this.probe.position.set(W / 2, 1.3, -D / 2); this.probe.updateBoundingBox(); scene.add(this.probe); }
    });
    if (!this.probe) { this.todo = -1; renderer.toneMapping = tone; return; }
    const { x, y, z } = this.probe.resolution, all = x * y * z, n = Math.min(this.fast ? all : 10, all - this.todo);
    this.hide(() => this.probe.bake(renderer, scene, { start: this.todo, count: n, cubemapSize: 16, near: .05, far: 120 })); this.todo += n; if (this.todo >= all) this.todo = -1;
    renderer.toneMapping = tone;
  }
  before() {
    if (!this.site) return; const now = performance.now();       // shadows move about 30 times a second, and never both in the same frame
    if (now - (this.drawn ?? 0) > 28) { this.drawn = now; this.top.shadow.needsUpdate = true; } else if (now - (this.sunny ?? 0) > 45) { this.sunny = now; this.sun.shadow.needsUpdate = true; }
    if (this.todo >= 0) this.refresh();
    if (this.baked && (this.level === 'high' || this.level === 'ultra') && this.camera.position.y > .02) this.reflect(); else MIRROR.shine.value = 0;
  }
  // the floor as a mirror: the room is drawn once more from below the floor
  reflect() {
    const { camera, renderer, scene, mirrorCam: m } = this, s = renderer.getDrawingBufferSize(new THREE.Vector2()).multiplyScalar(this.level === 'ultra' ? .75 : .5).round();
    if (!this.rt || this.rt.width !== s.x || this.rt.height !== s.y) { this.rt?.dispose(); this.rt = new THREE.WebGLRenderTarget(s.x, s.y, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter }); }
    camera.updateMatrixWorld(); const flip = new THREE.Matrix4().makeScale(1, -1, 1);
    // looking from the mirrored place; the picture is upside down, which the lookup matrix undoes
    const p = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld), f = new THREE.Vector3(0, 0, -1).transformDirection(camera.matrixWorld).add(p), u = new THREE.Vector3(0, 1, 0).transformDirection(camera.matrixWorld);
    m.position.copy(p).applyMatrix4(flip); m.up.copy(u).applyMatrix4(flip).negate(); m.lookAt(f.applyMatrix4(flip)); m.updateMatrixWorld(); m.projectionMatrix.copy(camera.projectionMatrix);
    MIRROR.mirror.value.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1).multiply(m.projectionMatrix).multiply(m.matrixWorldInverse);
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -.002).applyMatrix4(m.matrixWorldInverse), c = new THREE.Vector4(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant), e = m.projectionMatrix.elements;
    const q = new THREE.Vector4((Math.sign(c.x) + e[8]) / e[0], (Math.sign(c.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]); c.multiplyScalar(2 / c.dot(q)); e[2] = c.x; e[6] = c.y; e[10] = c.z + 1; e[14] = c.w; m.projectionMatrixInverse.copy(m.projectionMatrix).invert();
    const off = [this.moving[1], ...this.built.floors], v = off.map((o) => o.visible); off.forEach((o) => { o.visible = false; });
    const tone = renderer.toneMapping; renderer.toneMapping = THREE.NoToneMapping; MIRROR.tMirror.value = null; renderer.setRenderTarget(this.rt); renderer.render(scene, m); renderer.setRenderTarget(null); renderer.toneMapping = tone;
    off.forEach((o, i) => { o.visible = v[i]; }); MIRROR.tMirror.value = this.rt.texture; MIRROR.shine.value = 1;
  }
}
