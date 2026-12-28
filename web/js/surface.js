// Small shader parts shared by several materials: noise, uneven roughness, soft skin and light at the edges.
import * as THREE from 'three';

// smooth random pattern in space (procedural noise), 0..1
export const NOISE = `
float hash31( vec3 p ) { p = fract( p * vec3( .1031, .1030, .0973 ) ); p += dot( p, p.yxz + 33.33 ); return fract( ( p.x + p.y ) * p.z ); }
float noise3( vec3 p ) { vec3 i = floor( p ), f = fract( p ); f = f * f * ( 3. - 2. * f );
  return mix( mix( mix( hash31( i ), hash31( i + vec3( 1, 0, 0 ) ), f.x ), mix( hash31( i + vec3( 0, 1, 0 ) ), hash31( i + vec3( 1, 1, 0 ) ), f.x ), f.y ),
    mix( mix( hash31( i + vec3( 0, 0, 1 ) ), hash31( i + vec3( 1, 0, 1 ) ), f.x ), mix( hash31( i + vec3( 0, 1, 1 ) ), hash31( i + vec3( 1, 1, 1 ) ), f.x ), f.y ), f.z ); }
float fbm3( vec3 p ) { return .5 * noise3( p ) + .3 * noise3( p * 2.1 + 7. ) + .2 * noise3( p * 4.3 + 19. ); }`;

// light that catches the edge of cloth, skin and plastic (Fresnel). It uses the light of the place, so it is dark at night.
export const rim = (s, k) => { s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', `outgoingLight += pow( 1. - min( 1., abs( dot( normal, normalize( vViewPosition ) ) ) ), 3.5 ) * irradiance * RECIPROCAL_PI * mix( diffuseColor.rgb, vec3( 1. ), .35 ) * ${k.toFixed(2)};\n#include <opaque_fragment>`); };

// skin: light goes in, spreads and comes out redder, so the edge of a shadow is soft and warm (subsurface scattering)
export function skin(s) {
  s.fragmentShader = s.fragmentShader.replace('#include <lights_physical_pars_fragment>', 'float skinny = 0.;\nvec3 soft( float d ) { vec3 w = vec3( .42, .2, .13 ) * skinny; return saturate( ( d + w ) / ( 1. + w ) ) * mix( vec3( 1. ), vec3( 1., .95, .92 ), skinny ); }\n'
    + THREE.ShaderChunk.lights_physical_pars_fragment.replace('vec3 irradiance = dotNL * directLight.color;', 'vec3 irradiance = dotNL * directLight.color;').replace('irradiance * diffuseBRDF', 'soft( dot( geometryNormal, directLight.direction ) ) * directLight.color * diffuseBRDF'))
    .replace('#include <lights_fragment_end>', 'irradiance *= mix( vec3( 1. ), vec3( 1.03, .99, .97 ), skinny );\n#include <lights_fragment_end>');
}

// used plastic, paint and rubber: smudges, fine waves in the surface and a little dust near the floor
export function worn(mat, k = 1) {
  if (mat.userData.worn) return mat; mat.userData.worn = true;
  mat.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vHere; varying float vHigh;').replace('#include <project_vertex>', '#include <project_vertex>\nvHere = transformed; vHigh = ( modelMatrix * vec4( transformed, 1. ) ).y;');
    if (mat.vertexColors) {                                    // joined parts of a robot: each corner knows its own finish
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 finish; varying vec2 vFinish;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvFinish = finish;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 vFinish;').replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = vFinish.x;').replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vFinish.y;');
    }
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vHere; varying float vHigh;${NOISE}`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        { float smudge = fbm3( vHere * 28. ), fine = noise3( vHere * vec3( 900., 140., 300. ) ), dust = smoothstep( .09, .0, vHigh ) * fbm3( vHere * 60. );
          roughnessFactor = clamp( roughnessFactor * mix( 1., .55 + 1.05 * smudge + .12 * fine, ${k.toFixed(2)} ) + dust * .4, .03, 1. );
          diffuseColor.rgb = mix( diffuseColor.rgb, vec3( .42, .39, .34 ), dust * .22 * ${k.toFixed(2)} ); }`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec3 q = vHere * 170.; float a = noise3( q ), far = smoothstep( 4., .6, length( vViewPosition ) ); normal = normalize( normal + ( vec3( noise3( q + vec3( .6, 0, 0 ) ), noise3( q + vec3( 0, .6, 0 ) ), noise3( q + vec3( 0, 0, .6 ) ) ) - a ) * .035 * far * ${k.toFixed(2)} ); }`);
    rim(s, .8);
  };
  mat.customProgramCacheKey = () => 'worn' + k + !!mat.vertexColors; return mat;
}
