"""Writes everything that never moves in the 3D view to scene.json and scene.bin, for light.py. Usage: dump.py URL FILE.json"""
import base64, json, sys
from playwright.sync_api import sync_playwright
JS = """async () => { const { LOOKS } = await import('/js/light.js'), b = unison.built(), s = unison.app.site, inv = b.root.parent.matrixWorld.clone().invert(), out = [], counts = [], colors = [];
  const mean = (m) => { const c = m.color.clone(); if (m.map?.image) { const q = document.createElement('canvas'); q.width = q.height = 16; const g = q.getContext('2d'); g.drawImage(m.map.image, 0, 0, 16, 16); const d = g.getImageData(0, 0, 16, 16).data, a = [0, 0, 0]; for (let i = 0; i < d.length; i++) if (i % 4 < 3) a[i % 4] += (d[i] / 255) ** 2.2 / 256; c.r *= a[0]; c.g *= a[1]; c.b *= a[2]; } return [c.r, c.g, c.b]; };
  for (const o of b.fixed) { const g = o.geometry.clone().applyMatrix4(inv.clone().multiply(o.matrixWorld)), p = g.attributes.position; counts.push(p.count); colors.push(mean(o.material)); for (let i = 0; i < p.count; i++) out.push(p.getX(i), p.getY(i), p.getZ(i)); }
  const lamps = [], e = b.lamp.instanceMatrix.array; for (let i = 0; i < b.lamp.count; i++) lamps.push([e[i * 16 + 12], e[i * 16 + 13]]);
  const u = new Uint8Array(new Float32Array(out).buffer); let t = ''; for (let i = 0; i < u.length; i += 32768) t += String.fromCharCode(...u.subarray(i, i + 32768));
  return { site: s.site, height: s.height, counts, colors, lamps, suns: { day: LOOKS.day.dir, evening: LOOKS.evening.dir }, bin: btoa(t) }; }"""


def dump(page, file):
    page.wait_for_function("() => window.unison && unison.built()", timeout=60000); page.wait_for_timeout(1500)
    d = page.evaluate(JS); open(file.replace(".json", ".bin"), "wb").write(base64.b64decode(d.pop("bin"))); json.dump(d, open(file, "w")); print("DUMP", d["site"], len(d["counts"]), "meshes", sum(d["counts"]) // 3, "triangles")


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=vulkan", "--enable-gpu", "--ignore-gpu-blocklist"]); g = b.new_page(); g.goto(sys.argv[1]); dump(g, sys.argv[2]); b.close()
