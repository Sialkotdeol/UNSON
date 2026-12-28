"""Downloads the people and movements we use from Microsoft Rocketbox (MIT) and shrinks the pictures.
Usage: rocketbox.py FOLDER   (about 1.4 GB the first time, files that are there already are kept)"""
import concurrent.futures as cf, io, json, os, re, sys, urllib.parse, urllib.request
from PIL import Image
OUT, HERE = sys.argv[1], os.path.dirname(os.path.abspath(__file__))
WHO = [p["id"] for p in json.load(open(f"{HERE}/../../assets/people/cast.json"))]
CLIPS = re.findall(r'"([mf]_\w+)", \d', open(f"{HERE}/motion.py").read())
def ask(u): return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "asset-fetch/1.0"}), timeout=300).read()
def get(p):
    f = p.split("/")[-1]; who = next((w for w in WHO if f"/{w}/" in p and p.startswith("Assets/Avatars/")), None); q = re.search(r"_((?:body|head)_(?:color|normal)|opacity_color)\.tga$", f)
    if who and f == who + ".fbx": o = f"{OUT}/{who}/{f}"
    elif who and q: o = f"{OUT}/{who}/{q[1]}.png"
    elif f.split(".")[0] in CLIPS and f.endswith(".max.fbx"): o = f"{OUT}/anim/{f}"
    else: return
    if os.path.exists(o): return
    b = ask("https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/master/" + urllib.parse.quote(p)); os.makedirs(os.path.dirname(o), exist_ok=True)
    if o.endswith("png"): im = Image.open(io.BytesIO(b)); im = im.convert("RGBA" if im.mode == "RGBA" else "RGB"); im.thumbnail((1024, 1024), Image.LANCZOS); im.save(o)
    else: open(o, "wb").write(b)
    return o
tree = json.loads(ask("https://api.github.com/repos/microsoft/Microsoft-Rocketbox/git/trees/master?recursive=1"))["tree"]
with cf.ThreadPoolExecutor(6) as ex: new = [o for o in ex.map(get, [x["path"] for x in tree if x["type"] == "blob"]) if o]
print("people", len(WHO), "movements", len(set(CLIPS)), "new files", len(new))
