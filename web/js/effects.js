// Picture quality: ambient occlusion, bloom, tone mapping and smooth edges, in four levels.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const LEVELS = {
  low: { scale: .8, msaa: 0, ao: 0, bloom: false, shadow: 1024, sun: 1024 },
  medium: { scale: 1, msaa: 2, ao: 0, bloom: true, shadow: 2048, sun: 2048 },
  high: { scale: 1, msaa: 4, ao: 12, bloom: true, shadow: 4096, sun: 4096 },
  ultra: { scale: 1.5, msaa: 4, ao: 20, bloom: true, shadow: 8192, sun: 4096 },
};
// Darkens corners and the space under things. Uses the depth picture only.
const AO = {
  uniforms: { tDiffuse: { value: null }, tDepth: { value: null }, near: { value: .1 }, far: { value: 100 }, size: { value: new THREE.Vector2() }, proj: { value: 1 } },
  vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader: `varying vec2 vUv;uniform sampler2D tDiffuse,tDepth;uniform float near,far,proj;uniform vec2 size;
  float Z(vec2 p){float d=texture2D(tDepth,p).x;return near*far/(far-d*(far-near));}
  vec3 P(vec2 p){float z=Z(p);vec2 n=p*2.-1.;return vec3(n.x*z*proj*size.x/size.y,n.y*z*proj,-z);}
  void main(){vec4 c=texture2D(tDiffuse,vUv);vec3 p=P(vUv);if(-p.z>45.){gl_FragColor=c;return;}
   vec2 e=1./size;vec3 r=P(vUv+vec2(e.x,0.))-p,l=p-P(vUv-vec2(e.x,0.)),u=P(vUv+vec2(0.,e.y))-p,d=p-P(vUv-vec2(0.,e.y));
   vec3 n=normalize(cross(abs(r.z)<abs(l.z)?r:l,abs(u.z)<abs(d.z)?u:d));
   float a=fract(52.98*fract(dot(gl_FragCoord.xy,vec2(.0671,.00584))))*6.283,o=0.;float R=.26;
   for(int i=0;i<N;i++){float k=(float(i)+.5)/float(N),t=a+float(i)*2.4;vec2 q=vUv+vec2(cos(t),sin(t))*k*R/(-p.z*proj*2.)*vec2(size.y/size.x,1.);
    vec3 v=P(q)-p;float m=length(v);o+=max(0.,dot(n,v/max(m,1e-4))-.12)*smoothstep(R*1.6,0.,m);}
   gl_FragColor=vec4(c.rgb*(1.-min(.72,o/float(N)*1.9)),c.a);}`,
};

// the last touch, like in a photo: a little more contrast and colour, slightly darker corners
const GRADE = { uniforms: { tDiffuse: { value: null } }, vertexShader: AO.vertexShader, fragmentShader: `varying vec2 vUv;uniform sampler2D tDiffuse;void main(){vec3 c=texture2D(tDiffuse,vUv).rgb;
  c=mix(c,c*c*(3.-2.*c),.55);float l=dot(c,vec3(.3,.59,.11));c=mix(vec3(l),c,1.18);vec2 d=vUv-.5;c*=1.-dot(d,d)*.28;c+=(fract(52.98*fract(dot(gl_FragCoord.xy,vec2(.0671,.00584))))-.5)/255.;gl_FragColor=vec4(c,1.);}` };

export class Effects {
  constructor(renderer, scene, camera) { Object.assign(this, { renderer, scene, camera }); this.level = null; }
  set(name, w, h) {
    this.level = name; const L = LEVELS[name], ratio = Math.min(devicePixelRatio, 2) * L.scale;
    this.renderer.setPixelRatio(ratio); this.renderer.setSize(w, h);
    this.composer?.dispose(); this.target?.dispose();
    const W = Math.round(w * ratio), H = Math.round(h * ratio);
    this.target = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: L.msaa, depthTexture: L.ao ? new THREE.DepthTexture(W, H) : null });
    this.composer = null; this.ao = null;
    const c = this.composer = new EffectComposer(this.renderer, new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType })); c.setPixelRatio(1); c.setSize(W, H);
    this.first = new ShaderPass({ uniforms: { tDiffuse: { value: null }, src: { value: null } }, vertexShader: AO.vertexShader, fragmentShader: 'varying vec2 vUv;uniform sampler2D src;void main(){gl_FragColor=texture2D(src,vUv);}' });
    if (L.ao) { this.first = new ShaderPass({ ...AO, defines: { N: L.ao } }, 'none'); this.first.uniforms.tDiffuse.value = this.target.texture; this.first.uniforms.tDepth.value = this.target.depthTexture; this.first.uniforms.size.value.set(W, H); this.ao = this.first; }
    if (!L.ao) this.first.uniforms.src.value = this.target.texture;
    c.addPass(this.first);
    if (L.bloom) c.addPass(this.bloom = new UnrealBloomPass(new THREE.Vector2(W / 2, H / 2), .12, .45, 1.8));
    c.addPass(new OutputPass()); c.addPass(new ShaderPass(GRADE));
    return L;
  }
  render() {
    this.renderer.setRenderTarget(this.target); this.renderer.render(this.scene, this.camera); this.renderer.setRenderTarget(null);
    if (this.ao) { const u = this.ao.uniforms; u.near.value = this.camera.near; u.far.value = this.camera.far; u.proj.value = Math.tan(this.camera.fov * Math.PI / 360); }
    this.composer.readBuffer.texture && this.composer.render();
  }
}
