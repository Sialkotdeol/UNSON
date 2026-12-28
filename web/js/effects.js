// Picture quality, in four levels. One frame goes through these steps:
// scene -> air (corners, bounced light, sun rays in the haze) -> focus -> TAA (smooth over time) -> trail of fast things -> bloom, AgX, grain
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { NOISE } from './surface.js';

// ao, fog, dof: number of samples per pixel, 0 = off
export const LEVELS = {
  low: { scale: .9, msaa: 2, ao: 0, fog: 0, taa: false, dof: 0, bloom: false, shadow: 1024, sun: 1024 },
  medium: { scale: 1, msaa: 2, ao: 6, fog: 6, taa: true, dof: 0, bloom: true, shadow: 2048, sun: 2048 },
  high: { scale: 1, msaa: 2, ao: 10, fog: 12, taa: true, dof: 32, bloom: true, shadow: 4096, sun: 4096 },
  ultra: { scale: 1.25, msaa: 4, ao: 18, fog: 20, taa: true, dof: 48, bloom: true, shadow: 8192, sun: 4096 },
};
const MOVERS = 14;            // moving things whose motion is known: the nearest robots and people
const VERT = 'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}';
const COMMON = `varying vec2 vUv;uniform sampler2D tNow,tDepth;uniform vec2 size;uniform float near,far,frame;uniform mat4 inv;uniform vec3 eye;
float Z(vec2 p){float d=textureLod(tDepth,p,0.).x;return near*far/(far-d*(far-near));}
vec3 World(vec2 p,float d){vec4 q=inv*vec4(vec3(p,d)*2.-1.,1.);return q.xyz/q.w;}
float Grain(vec2 p){return fract(52.9829189*fract(dot(p+5.588238*mod(frame,32.),vec2(.06711056,.00583715))));}`;
// where was this point of the picture one frame ago? The camera's own movement, and the movement of robots and people
const BEFORE = `uniform mat4 old;uniform mat4 moved[${MOVERS}];uniform vec4 body[${MOVERS}];uniform int movers;float alive=0.;
vec2 Before(vec2 p,float d){vec3 w=World(p,d);
 for(int i=0;i<movers;i++){vec4 b=body[i];vec2 q=w.xz-b.xz;if(dot(q,q)<b.w*b.w&&w.y>.012&&w.y<b.y){w=(moved[i]*vec4(w,1.)).xyz;alive=1.;break;}}
 vec4 c=old*vec4(w,1.);return c.xy/c.w*.5+.5;}`;

const AIR = `${COMMON}${NOISE}
uniform float proj,sunny,haze;uniform vec3 sunCol,sunDir,air,lo,hi;uniform mat4 sunM;uniform highp sampler2DShadow tSun;
vec3 P(vec2 p){float z=Z(p);vec2 n=p*2.-1.;return vec3(n.x*z*proj*size.x/size.y,n.y*z*proj,-z);}
void main(){vec4 c=textureLod(tNow,vUv,0.);float g=Grain(gl_FragCoord.xy);vec3 col=c.rgb;
 #if AO > 0
 {vec3 p=P(vUv);if(-p.z<45.){vec2 e=1./size;vec3 r=P(vUv+vec2(e.x,0.))-p,l=p-P(vUv-vec2(e.x,0.)),u=P(vUv+vec2(0.,e.y))-p,d=p-P(vUv-vec2(0.,e.y));
  vec3 n=normalize(cross(abs(r.z)<abs(l.z)?r:l,abs(u.z)<abs(d.z)?u:d)),b=vec3(0.);float a=g*6.283,o=0.;const float R=.3;
  for(int i=0;i<AO;i++){float k=(float(i)+fract(g*7.))/float(AO),t=a+float(i)*2.4;vec2 q=vUv+vec2(cos(t),sin(t))*k*R/(-p.z*proj*2.)*vec2(size.y/size.x,1.);
   vec3 v=P(q)-p;float m=length(v),h=max(0.,dot(n,v/max(m,1e-4))-.1)*smoothstep(R*1.6,0.,m);o+=h;b+=min(textureLod(tNow,q,0.).rgb,vec3(3.))*h;}
  o/=float(AO);b/=float(AO);float y=dot(col,vec3(.3,.59,.11));
  col=col*(1.-min(.72,o*1.9))+col/(y+.25)*b*.55;}}                    // light that bounces off the neighbour, with its colour
 #endif
 #if FOG > 0
 if(haze>0.){vec3 w=World(vUv,textureLod(tDepth,vUv,0.).x),v=w-eye;float L=length(v);v/=L;
  vec3 i1=(lo-eye)/v,i2=(hi-eye)/v,a=min(i1,i2),b=max(i1,i2);float t0=max(0.,max(a.x,max(a.y,a.z))),t1=min(min(L,30.),min(b.x,min(b.y,b.z)));      // only the air inside the building
  if(t1>t0){float s=(t1-t0)/float(FOG),lit=0.,k=0.;
   for(int i=0;i<FOG;i++){vec3 q=eye+v*(t0+(float(i)+g)*s);float dust=.55+.9*noise3(q*vec3(1.1,1.6,1.1)+vec3(frame*.0016,-frame*.0007,0.));vec4 m=sunM*vec4(q,1.);
    k+=dust;if(sunny>0.&&m.x>0.&&m.x<1.&&m.y>0.&&m.y<1.)lit+=dust*texture(tSun,vec3(m.xy,m.z-.0006));}
   float mu=dot(v,sunDir),phase=.2+.5/pow(1.49-1.4*mu,1.5);     // haze glows most when you look towards the sun
   col=col*exp(-haze*k*s)+haze*s*(sunCol*sunny*lit*phase+air*k);}}
 #endif
 gl_FragColor=vec4(col,1.);}`;

const TAA = `${COMMON}${BEFORE}uniform sampler2D tOld;uniform float keep;
vec3 T(vec3 c){return c/(1.+dot(c,vec3(.3,.59,.11)));}vec3 U(vec3 c){return c/max(1.-dot(c,vec3(.3,.59,.11)),1e-3);}
void main(){vec2 e=1./size;vec3 c=T(textureLod(tNow,vUv,0.).rgb),m=c,s=c*c;float d=textureLod(tDepth,vUv,0.).x;vec2 at=vUv;
 for(int i=0;i<8;i++){float a=float(i)*.7853982;vec2 q=vUv+sign(vec2(cos(a),sin(a))+vec2(1e-3))*step(.3,abs(vec2(cos(a),sin(a))))*e;vec3 k=T(textureLod(tNow,q,0.).rgb);m+=k;s+=k*k;float z=textureLod(tDepth,q,0.).x;if(z<d){d=z;at=q;}}
 m/=9.;s=sqrt(max(s/9.-m*m,0.));vec2 p=vUv+Before(at,d)-at;
 vec3 o=T(textureLod(tOld,p,0.).rgb);vec3 lo=min(m-1.1*s,c),hi=max(m+1.1*s,c);o=clamp(o,lo,hi);
 float k=p.x<0.||p.y<0.||p.x>1.||p.y>1.?0.:keep*(1.-.35*smoothstep(1.,14.,length((p-vUv)*size)))*(1.-.22*alive);
 gl_FragColor=vec4(U(mix(c,o,k)),1.);}`;

// a real lens: things nearer or farther than the focus are soft (depth of field).
// The blur is worked out on a picture of half the size (soft things need no detail), then mixed with the sharp one.
const RING = `${COMMON}uniform float focus,blur;
float C(float z){return min(blur*abs(1./focus-1./z)*size.y,size.y*.013);}`;
const FOCUS = `${RING}
void main(){float z=Z(vUv),own=C(z),g=Grain(gl_FragCoord.xy),n=1.,big=size.y*.013,soft=0.;vec3 c=min(textureLod(tNow,vUv,0.).rgb,vec3(12.));
 for(int i=0;i<N;i++){float r=sqrt((float(i)+.5)/float(N))*big,t=(float(i)+g)*2.39996;vec2 q=vUv+vec2(cos(t),sin(t))*r/size;float y=Z(q),k=C(y);if(y>z)k=min(k,own);float w=smoothstep(r-1.5,r+1.5,k);c+=min(textureLod(tNow,q,0.).rgb,vec3(12.))*w;n+=w;if(y<z)soft+=w*k;}
 gl_FragColor=vec4(c/n,max(own,soft/n));}`;
const MIX = `${RING}uniform sampler2D tSoft;
void main(){vec4 s=textureLod(tSoft,vUv,0.);gl_FragColor=vec4(mix(textureLod(tNow,vUv,0.).rgb,s.rgb,smoothstep(.6,2.4,max(s.a*step(1.5,s.a),C(Z(vUv))))),1.);}`;
// fast things leave a short trail, as long as the shutter of a film camera is open (motion blur)
const TRAIL = `${COMMON}${BEFORE}uniform float shutter;
void main(){vec2 v=(vUv-Before(vUv,textureLod(tDepth,vUv,0.).x))*shutter;float s=length(v*size),g=Grain(gl_FragCoord.xy);if(s>size.y*.03)v*=size.y*.03/s;
 vec3 c=textureLod(tNow,vUv,0.).rgb;if(s>.8){vec3 b=vec3(0.);for(int i=0;i<8;i++)b+=textureLod(tNow,vUv+v*((float(i)+g)/8.-.5),0.).rgb;c=mix(c,b/8.,smoothstep(.8,2.5,s));}gl_FragColor=vec4(c,1.);}`;

// the last touch, like in a photo: a little more contrast and colour, slightly darker corners, film grain
const GRADE = { uniforms: { tDiffuse: { value: null }, grain: { value: 0 }, frame: { value: 0 }, sharp: { value: 0 }, size: { value: new THREE.Vector2(1, 1) } }, vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader: `varying vec2 vUv;uniform sampler2D tDiffuse;uniform float grain,frame,sharp;uniform vec2 size;
  float H(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
  void main(){vec2 e=1./size;vec3 c=texture2D(tDiffuse,vUv).rgb;
   if(sharp>0.)c=clamp(c+(c*4.-texture2D(tDiffuse,vUv+vec2(e.x,0.)).rgb-texture2D(tDiffuse,vUv-vec2(e.x,0.)).rgb-texture2D(tDiffuse,vUv+vec2(0.,e.y)).rgb-texture2D(tDiffuse,vUv-vec2(0.,e.y)).rgb)*sharp,0.,1.);
   c=mix(c,c*c*(3.-2.*c),.75);float l=dot(c,vec3(.3,.59,.11));c=mix(vec3(l),c,1.24);vec2 d=vUv-.5;c*=1.-dot(d,d)*.28;
   vec2 p=gl_FragCoord.xy+vec2(mod(frame,61.)*17.,mod(frame,53.)*29.);float a=H(p)+H(p+71.)-1.;
   c+=a*(grain*(.35+1.3*sqrt(max(l,0.))*(1.-l))+1./255.);gl_FragColor=vec4(c,1.);}` };

const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };

export class Effects {
  constructor(renderer, scene, camera) {
    Object.assign(this, { renderer, scene, camera }); this.level = null; this.film = true; this.ease = 1;       // ease: below 1 the picture is drawn a little smaller, to stay smooth
    this.frame = 0; this.quad = new FullScreenQuad(); this.movers = []; this.sun = null;
    this.look = { focus: 3, blur: 0 };       // set by the camera: is a lens wanted, and where is it focused
    const v = (x) => ({ value: x }); this.none = new THREE.Texture();
    this.u = { tNow: v(null), tDepth: v(null), tOld: v(null), tSoft: v(null), size: v(new THREE.Vector2()), near: v(.05), far: v(160), frame: v(0), inv: v(new THREE.Matrix4()), eye: v(new THREE.Vector3()), old: v(new THREE.Matrix4()), keep: v(0), proj: v(1),
      moved: v(Array.from({ length: MOVERS }, () => new THREE.Matrix4())), body: v(Array.from({ length: MOVERS }, () => new THREE.Vector4())), movers: v(0), sunny: v(0), haze: v(0), sunCol: v(new THREE.Color()), sunDir: v(new THREE.Vector3(0, 1, 0)), air: v(new THREE.Color()), lo: v(new THREE.Vector3()), hi: v(new THREE.Vector3(1, 1, 1)), sunM: v(new THREE.Matrix4()), tSun: v(null), focus: v(3), blur: v(0), shutter: v(0) };
  }
  shader(fragmentShader, defines = {}) { return new THREE.ShaderMaterial({ uniforms: this.u, defines, vertexShader: VERT, fragmentShader, depthTest: false, depthWrite: false, toneMapped: false }); }
  set(name, w, h, exact = 0) {
    this.level = name; const L = this.L = LEVELS[name], ratio = exact || Math.min(devicePixelRatio, 2) * L.scale * this.ease;
    this.renderer.setPixelRatio(ratio); this.renderer.setSize(w, h);
    for (const q of [this.composer, this.target, ...(this.rts ?? []), this.air, this.taa, this.lens, this.mix, this.trail]) if (q) q.dispose();
    const W = Math.round(w * ratio), H = Math.round(h * ratio), rt = (o) => new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, depthBuffer: false, ...o }), deep = L.ao || L.taa;
    this.target = rt({ depthBuffer: true, samples: L.msaa, depthTexture: deep ? new THREE.DepthTexture(W, H) : null }); this.rts = deep ? [rt(), rt(), rt(), rt()] : []; this.u.size.value.set(W, H); this.fresh = true;
    this.air = deep && this.shader(AIR, { AO: L.ao, FOG: L.fog }); this.taa = L.taa && this.shader(TAA); this.lens = L.dof && this.shader(FOCUS, { N: L.dof }); this.mix = L.dof && this.shader(MIX); this.half?.dispose(); this.half = L.dof ? new THREE.WebGLRenderTarget(W >> 1, H >> 1, { type: THREE.HalfFloatType, depthBuffer: false }) : null; this.trail = L.dof && this.shader(TRAIL);
    const c = this.composer = new EffectComposer(this.renderer, rt()); c.setPixelRatio(1); c.setSize(W, H);
    this.first = new ShaderPass({ uniforms: { tDiffuse: { value: null }, src: { value: null } }, vertexShader: GRADE.vertexShader, fragmentShader: 'varying vec2 vUv;uniform sampler2D src;void main(){gl_FragColor=texture2D(src,vUv);}' }); c.addPass(this.first);
    if (L.bloom) c.addPass(this.bloom = new UnrealBloomPass(new THREE.Vector2(W / 2, H / 2), .12, .45, 1.8));
    c.addPass(new OutputPass()); c.addPass(this.grade = new ShaderPass(GRADE)); this.grade.uniforms.size.value = new THREE.Vector2(W, H);
    return L;
  }
  pass(mat, from, to) { this.u.tNow.value = from.texture; this.quad.material = mat; this.renderer.setRenderTarget(to); this.quad.render(this.renderer); return to; }
  render(dt) {
    const { u, L, camera: c, renderer: r } = this; this.frame++; u.frame.value = this.frame; c.updateMatrixWorld();
    const steady = new THREE.Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse), e = c.projectionMatrix.elements, a = e[8], b = e[9];
    if (L.taa) { const k = this.frame % 8 + 1; e[8] += (halton(k, 2) - .5) * 2 / u.size.value.x; e[9] += (halton(k, 3) - .5) * 2 / u.size.value.y; }      // look past a slightly different part of each pixel
    r.setRenderTarget(this.target); r.render(this.scene, c); e[8] = a; e[9] = b; let now = this.target;
    if (L.taa || L.ao) {
      u.tDepth.value = this.target.depthTexture; u.near.value = c.near; u.far.value = c.far; u.proj.value = Math.tan(c.fov * Math.PI / 360); u.inv.value.copy(steady).invert(); u.eye.value.setFromMatrixPosition(c.matrixWorld);
      this.track(); const map = this.sun?.shadow.map; u.tSun.value = map?.depthTexture ?? null; if (map) u.sunM.value.copy(this.sun.shadow.matrix); if (!map) u.haze.value = 0;
      if (this.fresh) { u.old.value.copy(steady); u.keep.value = 0; } else u.keep.value = .9;
      now = this.pass(this.air, now, this.rts[0]);
      if (L.dof && this.film && this.look.blur > 0) { u.focus.value = this.look.focus; u.blur.value = this.look.blur; u.tSoft.value = this.pass(this.lens, now, this.half).texture; now = this.pass(this.mix, now, this.rts[3]); }
      if (L.taa) { u.tOld.value = this.rts[1].texture; now = this.pass(this.taa, now, this.rts[2]); [this.rts[1], this.rts[2]] = [this.rts[2], this.rts[1]]; }
      if (L.dof && this.film && !this.fresh) { u.shutter.value = Math.min(1.5, .0208 / Math.max(dt, .004)); now = this.pass(this.trail, now, this.rts[0]); }
      u.old.value.copy(steady); this.fresh = false;
    }
    r.setRenderTarget(null); this.first.uniforms.src.value = now.texture; const g = this.grade.uniforms; g.grain.value = this.film && L.taa ? .022 : 0; g.frame.value = this.frame; g.sharp.value = L.taa ? .16 : 0; this.composer.render();
  }
  // things: [object, radius, height]. Remembers each place, so the next frame knows how far it moved
  track() {
    const { u } = this, eye = u.eye.value, near = [];
    for (const [o, r, h] of this.movers) { if (!o.visible) { o.userData.was = null; continue; } const m = o.matrixWorld, was = o.userData.was; o.userData.was = m.clone(); if (!was) continue; const x = m.elements[12], z = m.elements[14]; if (Math.hypot(x - was.elements[12], z - was.elements[14]) > .5) continue; near.push([(x - eye.x) ** 2 + (z - eye.z) ** 2, m, was, x, z, r, h]); }
    near.sort((p, q) => p[0] - q[0]); u.movers.value = Math.min(MOVERS, near.length);
    near.slice(0, MOVERS).forEach(([, m, was, x, z, r, h], i) => { u.moved.value[i].copy(m).invert().premultiply(was); u.body.value[i].set(x, h, z, r); });
  }
}
