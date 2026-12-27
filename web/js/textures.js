// Textures drawn by our own code, so nothing has to be downloaded.
import * as THREE from 'three';

export const C = { navy: '#0E3B43', teal: '#1F7A7A', amber: '#F6A821', green: '#34D3A6', white: '#FFFDF7', red: '#C8232C' };
export const FONT = '"Noto Sans",sans-serif';

let seed = 7;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

export function canvas(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  return c;
}
export function texture(c, { srgb = true, repeat = 0, aniso = 8 } = {}) {
  const t = new THREE.CanvasTexture(c);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.setScalar(repeat); }
  t.anisotropy = aniso;
  return t;
}
function noise(g, w, h, amount) {
  const d = g.getImageData(0, 0, w, h);
  for (let i = 0; i < d.data.length; i += 4) {
    const n = (rnd() - .5) * amount;
    d.data[i] += n; d.data[i + 1] += n; d.data[i + 2] += n;
  }
  g.putImageData(d, 0, 0);
}

// floor: colour and roughness pictures; uv = metres, so repeat = 1 / size in metres
export function floorMaps(kind) {
  const S = 1024;
  const make = {
    terrazzo: () => {
      const cols = ['#b9b2a2', '#8f8a7e', '#d9b98c', '#6f8f8b', '#f6f1e6', '#a5614b'];
      const chips = [];
      for (let i = 0; i < 6500; i++) chips.push([rnd() * S, rnd() * S, 1 + rnd() * rnd() * rnd() * 9, rnd() * 6.3, cols[Math.floor(rnd() * cols.length)], rnd()]);
      const draw = (rough) => canvas(S, S, (g) => {
        g.fillStyle = rough ? '#5a5a5a' : '#e4dfd2'; g.fillRect(0, 0, S, S);
        for (const [x, y, r, a, col, k] of chips) for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) {
          if (x + ox < -20 || x + ox > S + 20 || y + oy < -20 || y + oy > S + 20) continue;
          g.fillStyle = rough ? `rgb(${70 + k * 25},${70 + k * 25},${70 + k * 25})` : col;
          g.globalAlpha = rough ? 1 : .4 + k * .4;
          g.beginPath();
          for (let j = 0; j < 6; j++) { const t = a + j * 1.047, q = r * (.65 + ((j * 37 + r * 13) % 10) / 22); g.lineTo(x + ox + q * Math.cos(t), y + oy + q * Math.sin(t)); }
          g.fill();
        }
        g.globalAlpha = 1;
        g.strokeStyle = rough ? '#8a8a8a' : '#b8a67c'; g.lineWidth = 3; g.strokeRect(0, 0, S, S);
        if (!rough) noise(g, S, S, 8);
      });
      return { map: draw(false), rough: draw(true), size: 2 };
    },
    wood: () => {
      const planks = [];
      for (let r = 0; r < 8; r++) { let x = -rnd() * 300; while (x < S) { const L = 300 + rnd() * 260; planks.push([x, r * S / 8, L, S / 8, rnd()]); x += L; } }
      const draw = (rough) => canvas(S, S, (g) => {
        for (const [x, y, w, h, k] of planks) {
          g.fillStyle = rough ? `rgb(${110 + k * 30},${110 + k * 30},${110 + k * 30})` : `hsl(${27 + k * 6},${38 + k * 10}%,${46 + k * 11}%)`;
          g.fillRect(x, y, w, h);
          if (!rough) for (let i = 0; i < 26; i++) {
            g.strokeStyle = `rgba(70,38,14,${.05 + rnd() * .11})`; g.lineWidth = .6 + rnd() * 1.6; g.beginPath();
            const yy = y + rnd() * h; g.moveTo(x, yy); g.bezierCurveTo(x + w * .3, yy + (rnd() - .5) * 9, x + w * .7, yy + (rnd() - .5) * 9, x + w, yy); g.stroke();
          }
          g.strokeStyle = rough ? '#ddd' : 'rgba(45,24,10,.75)'; g.lineWidth = 2; g.strokeRect(x, y, w, h);
        }
      });
      return { map: draw(false), rough: draw(true), size: 1.6 };
    },
    tile: () => {
      const n = 4, q = S / n, shade = Array.from({ length: n * n }, rnd);
      const draw = (rough) => canvas(S, S, (g) => {
        g.fillStyle = rough ? '#cfcfcf' : '#aeb4b2'; g.fillRect(0, 0, S, S);
        shade.forEach((k, i) => { g.fillStyle = rough ? `rgb(${50 + k * 18},${50 + k * 18},${50 + k * 18})` : `hsl(175,9%,${84 + k * 5}%)`; g.fillRect((i % n) * q + 3, Math.floor(i / n) * q + 3, q - 6, q - 6); });
        if (!rough) noise(g, S, S, 7);
      });
      return { map: draw(false), rough: draw(true), size: 2.4 };
    },
    carpet: () => {
      const draw = (rough) => canvas(S, S, (g) => {
        g.fillStyle = rough ? '#f4f4f4' : '#31585f'; g.fillRect(0, 0, S, S);
        if (rough) return;
        for (let i = 0; i < 26000; i++) { g.fillStyle = `rgba(${rnd() > .5 ? '255,255,255' : '0,20,25'},${rnd() * .12})`; g.fillRect(rnd() * S, rnd() * S, 2, 5); }
        g.fillStyle = 'rgba(246,168,33,.16)';
        for (let y = 0; y < 4; y++) for (let x = 0; x < 4; x++) { g.save(); g.translate((x + .5) * S / 4, (y + .5) * S / 4); g.rotate(.785); g.fillRect(-16, -16, 32, 32); g.restore(); }
      });
      return { map: draw(false), rough: draw(true), size: 2 };
    },
  }[kind]();
  return { map: texture(make.map, { repeat: 1 / make.size }), roughnessMap: texture(make.rough, { srgb: false, repeat: 1 / make.size }) };
}
// scanned materials (see CREDITS.md). size: metres that one picture covers
const loader = new THREE.TextureLoader();
export function photo(name, size, { map = true } = {}) {
  const get = (k, srgb) => { const t = loader.load(`/textures/${name}_${k}.webp`); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.setScalar(1 / size); t.anisotropy = 12; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
  return { ...(map ? { map: get('diff', true) } : {}), roughnessMap: get('rough'), normalMap: get('nor') };
}
export const ceilingTile = () => texture(canvas(512, 512, (g) => {
  g.fillStyle = '#f1efe9'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 1500; i++) { g.fillStyle = 'rgba(80,80,80,.18)'; g.fillRect(rnd() * 512, rnd() * 512, 2, 2); }
  g.strokeStyle = '#cfcac0'; g.lineWidth = 8; g.strokeRect(0, 0, 512, 512);
}), { repeat: 1 / .6 });

export function label(text, { bg = C.navy, fg = C.white, w = 512, h = 128, size = 64, sub = '', icon = '' } = {}) {
  return texture(canvas(w, h, (g) => {
    g.fillStyle = bg; g.fillRect(0, 0, w, h);
    g.fillStyle = C.amber; g.fillRect(0, h - 8, w, 8);
    g.fillStyle = fg; g.textAlign = 'center'; g.textBaseline = 'middle';
    let s = size; const t = (icon ? icon + '  ' : '') + text;
    do { g.font = `700 ${s}px ${FONT}`; s -= 2; } while (g.measureText(t).width > w * .9 && s > 10);
    g.fillText(t, w / 2, h * (sub ? .38 : .47));
    if (sub) { g.font = `400 ${s * .55}px ${FONT}`; g.fillText(sub, w / 2, h * .74); }
  }));
}
export function poster(text, k) {
  const pal = [[C.navy, C.amber, C.green], ['#7a2e3a', '#f3c567', '#f4ead7'], [C.teal, '#fffdf7', C.amber], ['#2b3a67', '#e7a977', '#f6e7cb']][k % 4];
  return texture(canvas(512, 730, (g, w, h) => {
    g.fillStyle = pal[0]; g.fillRect(0, 0, w, h);
    g.save(); g.beginPath(); g.rect(0, 0, w, h * .68); g.clip();
    for (let i = 0; i < 9; i++) { g.strokeStyle = i % 2 ? pal[1] : pal[2]; g.globalAlpha = .85 - i * .07; g.lineWidth = 15; g.beginPath(); g.arc(w * (.22 + .6 * ((k * .37) % 1)), h * .4, 32 + i * 40, 0, 6.3); g.stroke(); }
    g.restore(); g.globalAlpha = 1; g.fillStyle = pal[0]; g.fillRect(0, h * .68, w, h * .32);
    g.fillStyle = '#fffdf7'; g.textAlign = 'center';
    const words = text.split(' '), lines = ['']; let s = 60; g.font = `800 ${s}px ${FONT}`;
    for (const q of words) { const j = lines.length - 1; if (g.measureText((lines[j] + ' ' + q).trim()).width > w * .86) lines.push(q); else lines[j] = (lines[j] + ' ' + q).trim(); }
    lines.forEach((q, i) => g.fillText(q, w / 2, h * .78 + i * 64));
    g.font = `400 24px ${FONT}`; g.fillStyle = pal[1]; g.fillText('Chandigarh University', w / 2, h * .965);
  }));
}
