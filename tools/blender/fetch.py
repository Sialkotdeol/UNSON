"""Downloads the CC0 materials, objects and panorama from polyhaven.com and packs the textures for the browser."""
import concurrent.futures as cf, json, os, sys, urllib.request
import cv2, numpy as np
from PIL import Image
RAW, OUT = sys.argv[1], os.path.join(os.path.dirname(__file__), "../../web/textures")
TEX = {"laminate_floor_02": "floor_wood", "oak_veneer_01": "wood", "painted_plaster_wall": "plaster"}
THINGS = ["pachira_aquatica_01", "korean_fire_extinguisher_01", "wall_clock", "security_camera_01", "tea_set_01"]
H = {"User-Agent": "asset-fetch/1.0"}
def ask(u): return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=120).read()
def get(u, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if not os.path.exists(p): open(p, "wb").write(ask(u))
def texture(n):
    d = json.loads(ask("https://api.polyhaven.com/files/" + n))
    for m, k in (("Diffuse", "diff"), ("Rough", "rough"), ("nor_gl", "nor")): get(d[m]["2k"]["jpg"]["url"], f"{RAW}/{n}/{k}.jpg")
def thing(n):
    g = json.loads(ask("https://api.polyhaven.com/files/" + n))["gltf"]["1k"]["gltf"]; get(g["url"], f"{RAW}/{n}/{n}.gltf")
    for f, v in g["include"].items(): get(v["url"], f"{RAW}/{n}/{f}")
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(texture, TEX)); list(ex.map(thing, THINGS))
get(json.loads(ask("https://api.polyhaven.com/files/suburban_garden"))["hdri"]["4k"]["hdr"]["url"], f"{RAW}/suburban_garden.hdr")
os.makedirs(OUT, exist_ok=True)
for n, name in TEX.items():
    for k, q in (("diff", 85), ("rough", 75), ("nor", 88)):
        Image.open(f"{RAW}/{n}/{k}.jpg").convert("L" if k == "rough" else "RGB").resize((1024, 1024), Image.LANCZOS).convert("RGB").save(f"{OUT}/{name}_{k}.webp", quality=q)
a = cv2.imread(f"{RAW}/suburban_garden.hdr", cv2.IMREAD_UNCHANGED)[..., ::-1]; a = a / np.percentile(a, 97)          # the sun itself is cut off: the view adds its own
a = np.clip(a * .95, 0, 1) ** (1 / 2.2); Image.fromarray((a * 255).astype("uint8")).save(f"{OUT}/outside.webp", quality=86)
