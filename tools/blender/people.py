"""Makes the people of the 3D view with MakeHuman's CC0 parts. Run by tools/blender/build.sh.
Every person becomes one mesh with one texture and a small skeleton, facing +x, z up, arms hanging down.
The red vertex colour says what a corner belongs to (0 other, .25 shirt, .5 trousers, .75 skin, 1 hair), so the view can use the simulation's colours."""
import math, os, sys
import bpy, numpy as np
from mathutils import Matrix, Vector, Quaternion
from bl_ext.user_default.mpfb.services import HumanService, LocationService, TargetService

OUT = sys.argv[sys.argv.index("--") + 1]; ONLY = sys.argv[sys.argv.index("--") + 2:]
DATA = LocationService.get_user_data()
CAST = {   # gender (1 = man), age (.5 = 25 years), weight, race mix (asian, caucasian, african), skin, clothes, shoes, hair
    "m1": (1, .50, .50, (.4, .5, .1), "young_asian_male", ["namuhekam_male_polo_shirt", "cortu_cargo_pants"], "shoes04", "short04"),
    "m2": (1, .55, .55, (.3, .6, .1), "young_caucasian_male", ["male_casualsuit03"], "shoes05", "short01"),
    "m3": (1, .50, .45, (.2, .1, .7), "young_african_male", ["male_casualsuit06"], "shoes06", "afro01"),
    "m4": (1, .78, .60, (.3, .6, .1), "old_caucasian_male", ["male_casualsuit05"], "shoes01", "short02"),
    "m5": (1, .62, .55, (.4, .5, .1), "middleage_asian_male", ["male_elegantsuit01"], "shoes03", "short03"),
    "w1": (0, .50, .48, (.4, .5, .1), "young_asian_female", ["female_casualsuit01"], "shoes05", "ponytail01"),
    "w2": (0, .55, .50, (.4, .5, .1), "cutoff3d_indian_female_skin", ["toigo_fisherman_sweater", "toigo_wool_pants"], "toigo_ballet_flats", "braid01"),
    "w3": (0, .50, .52, (.2, .1, .7), "young_african_female", ["female_casualsuit01"], "toigo_ballet_flats", "bob01"),
    "c1": (1, .20, .50, (.4, .5, .1), "young_asian_male", ["male_casualsuit04"], "shoes06", "short01"),
    "c2": (0, .20, .50, (.4, .5, .1), "young_asian_female", ["female_casualsuit01"], "shoes05", "braid01"),
}
# places in the 2048 texture: x, y, size
TILE = {"body": (0, 1024, 1024), "cloth0": (1024, 1024, 1024), "cloth1": (0, 0, 1024), "hair": (1024, 512, 512), "shoes": (1536, 512, 512), "eyes": (1024, 256, 256), "brows": (1280, 256, 256), "lashes": (1536, 256, 256)}
TRIS = {"body": 4200, "cloth0": 5200, "cloth1": 3000, "hair": 3600, "shoes": 1400, "eyes": 300, "brows": 200, "lashes": 200}


def find(kind, name, ext):
    d = os.path.join(DATA, kind, name)
    return next(os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(ext))


def picture(mhmat, key):
    """The texture that a MakeHuman material names."""
    for line in open(mhmat, errors="ignore"):
        w = line.split()
        if len(w) > 1 and w[0] == key:
            p = os.path.join(os.path.dirname(mhmat), " ".join(w[1:]))
            if os.path.exists(p):
                im = bpy.data.images.load(p); im.colorspace_settings.name = "Non-Color"      # plain numbers: they are only copied
                a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
                a = a.reshape(im.size[1], im.size[0], 4)
                bpy.data.images.remove(im); return a


def resized(a, x0, y0, x1, y1, n):
    """Cuts a part (in uv) out of a picture and averages it down to n x n."""
    h, w = a.shape[:2]; k = 3
    u = (np.arange(n * k) + .5) / (n * k)
    xs, ys = np.clip(((x0 + u * (x1 - x0)) * w).astype(int), 0, w - 1), np.clip(((y0 + u * (y1 - y0)) * h).astype(int), 0, h - 1)
    return a[ys][:, xs].reshape(n, k, n, k, 4).mean((1, 3))


def shells(me, waist):
    """True for the corners of a suit that belong to its upper garment. Shirt and trousers are separate shells."""
    top = list(range(len(me.vertices)))
    def root(i):
        while top[i] != i: top[i] = top[top[i]]; i = top[i]
        return i
    seen = {}
    for v in me.vertices: seen.setdefault(tuple(round(c, 4) for c in v.co), v.index); top[root(v.index)] = root(seen[tuple(round(c, 4) for c in v.co)])
    for e in me.edges: top[root(e.vertices[0])] = root(e.vertices[1])
    z = {}
    for v in me.vertices: z.setdefault(root(v.index), []).append(v.co.z)
    print("shells", [(len(q), round(sum(q) / len(q) - waist, 2)) for q in z.values() if len(q) > 60])
    return [sum(z[root(i)]) / len(z[root(i)]) > waist for i in range(len(me.vertices))]


def person(name):
    gender, age, weight, race, skin, clothes, shoes, hair = CAST[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mpfb")
    m = TargetService.get_default_macro_info_dict()
    m.update(gender=gender, age=age, weight=weight, race=dict(zip(("asian", "caucasian", "african"), race)), proportions=.65, muscle=.5)
    body = HumanService.create_human(macro_detail_dict=m)
    rig = HumanService.add_builtin_rig(body, "game_engine")
    parts, mats = {"body": body}, {"body": find("skins", skin, ".mhmat")}
    def add(key, kind, what, ext=".mhclo", mat=None):
        parts[key] = HumanService.add_mhclo_asset(find(kind, what, ext), body, asset_type=kind.capitalize(), subdiv_levels=0, material_type="NONE")
        mats[key] = mat or find(kind, what, ".mhmat")
    for i, c in enumerate(clothes): add(f"cloth{i}", "clothes", c)
    add("shoes", "clothes", shoes); add("hair", "hair", hair)
    add("eyes", "eyes", "low-poly", mat=os.path.join(DATA, "eyes/materials/brown.mhmat")); add("brows", "eyebrows", "eyebrow001"); add("lashes", "eyelashes", "eyelashes01")

    # arms down and a little relaxed; then this becomes the resting pose
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE")
    def point(bone, direction):
        b = rig.pose.bones[bone]; bpy.context.view_layer.update()
        now = (b.tail - b.head).normalized(); q = now.rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()
        b.matrix = Matrix.Translation(b.head) @ q @ Matrix.Translation(-b.head) @ b.matrix; bpy.context.view_layer.update()
    for s, k in (("l", 1), ("r", -1)):
        point("thigh_" + s, (k * .015, 0, -1)); point("calf_" + s, (k * .01, .03, -1)); point("foot_" + s, (k * .12, -1, -.62))
        point("upperarm_" + s, (k * .16, .03, -1)); point("lowerarm_" + s, (k * .06, -.16, -1)); point("hand_" + s, (0, -.08, -1))
        for f in ("index", "middle", "ring", "pinky"):
            for j, bend in (("01", .25), ("02", .55), ("03", .7)):
                if f"{f}_{j}_{s}" in rig.pose.bones: point(f"{f}_{j}_{s}", (-k * bend * .9, -.1, -1))
    bpy.ops.object.mode_set(mode="OBJECT")

    dep = bpy.context.evaluated_depsgraph_get(); made = []
    waist = (rig.matrix_world @ rig.pose.bones["pelvis"].head).z + .075
    color, normal = np.zeros((2048, 2048, 4), np.float32), np.zeros((2048, 2048, 4), np.float32); normal[:] = (.5, .5, 1, 1); color[..., 3] = 1
    for key, o in parts.items():
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dep), preserve_all_data_layers=True, depsgraph=dep); me.transform(o.matrix_world)
        q = bpy.data.objects.new(key, me); bpy.context.scene.collection.objects.link(q)
        if not q.vertex_groups: [q.vertex_groups.new(name=g.name) for g in o.vertex_groups]
        bpy.ops.object.select_all(action="DESELECT"); q.select_set(True); bpy.context.view_layer.objects.active = q
        me.calc_loop_triangles(); n = len(me.loop_triangles)
        if n > TRIS[key]:
            d = q.modifiers.new("d", "DECIMATE"); d.ratio = TRIS[key] / n; bpy.ops.object.modifier_apply(modifier="d"); me = q.data
        if key == "cloth0" and len(clothes) == 2:                 # the shirt hangs a little outside the trousers
            for v in me.vertices: v.co += v.normal * (.008 if v.co.z < waist + .12 else .004)
        if key == "shoes":                                        # socks stay inside the trousers
            low = min(v.co.z for v in me.vertices)
            for side in (-1, 1):
                leg = [v for v in me.vertices if v.co.x * side > 0 and v.co.z > low + .085]
                if leg: mx, my = [sum(v.co[k] for v in leg) / len(leg) for k in (0, 1)]
                for v in leg: v.co.x, v.co.y = mx + (v.co.x - mx) * .7, my + (v.co.y - my) * .7
        # colours into the shared texture, only the part that is used
        uv = np.empty(len(me.loops) * 2, np.float32); layer = me.uv_layers.active or me.uv_layers[0]; layer.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
        lo, hi = np.clip(uv.min(0) - .004, 0, 1), np.clip(uv.max(0) + .004, 0, 1); x, y, size = TILE[key]
        art = picture(mats[key], "diffuseTexture"); bump = picture(mats[key], "normalmapTexture")
        color[y:y + size, x:x + size] = resized(art, *lo, *hi, size) if art is not None else (.5, .5, .5, 1)
        if key not in ("hair", "brows", "lashes"): color[y:y + size, x:x + size, 3] = 1
        if bump is not None: normal[y:y + size, x:x + size] = resized(bump, *lo, *hi, size)
        uv = (np.clip(uv, lo, hi) - lo) / (hi - lo) * (size - 4) / 2048 + (np.array([x, y]) + 2) / 2048
        for l in list(me.uv_layers):
            if l != layer: me.uv_layers.remove(l)
        me.uv_layers[0].name = "uv"; me.uv_layers[0].data.foreach_set("uv", uv.astype(np.float32).ravel())
        for a in list(me.color_attributes): me.color_attributes.remove(a)
        ca = me.color_attributes.new("part", "FLOAT_COLOR", "POINT"); two = len(clothes) == 2
        up = shells(me, waist) if key == "cloth0" and not two else None
        for v, c in zip(me.vertices, ca.data):
            r = .75 if key == "body" else 1 if key in ("hair", "brows") else 0
            if key.startswith("cloth"): r = (.25 if key == "cloth0" else .5) if two else (.25 if up[v.index] else .5)
            c.color = (r, 0, 0, 1)
        me.materials.clear(); made.append(q)
    for o in parts.values(): bpy.data.objects.remove(o)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE"); bpy.ops.pose.armature_apply(selected=False); bpy.ops.object.mode_set(mode="OBJECT")

    def image(n, a):
        im = bpy.data.images.new(n, 2048, 2048, alpha=True); im.colorspace_settings.name = "sRGB" if n == "color" else "Non-Color"
        im.pixels.foreach_set(a.ravel()); im.pack(); return im
    mat = bpy.data.materials.new(name); mat.use_nodes = True; t = mat.node_tree; b = t.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .8
    c = t.nodes.new("ShaderNodeTexImage"); c.image = image("color", color); t.links.new(c.outputs["Color"], b.inputs["Base Color"]); t.links.new(c.outputs["Alpha"], b.inputs["Alpha"])
    g = t.nodes.new("ShaderNodeTexImage"); g.image = image("normal", normal); nm = t.nodes.new("ShaderNodeNormalMap"); t.links.new(g.outputs["Color"], nm.inputs["Color"]); t.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    bpy.ops.object.select_all(action="DESELECT")
    for q in made: q.select_set(True)
    bpy.context.view_layer.objects.active = made[0]; bpy.ops.object.join(); one = made[0]; one.name = one.data.name = "near"; one.data.materials.append(mat)
    for p in one.data.polygons: p.use_smooth = True; p.material_index = 0
    # faces +x like the simulation, 1.75 units tall
    top = max(v.co.z for v in one.data.vertices); T = Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Scale(1.75 / top, 4)
    one.data.transform(T); rig.data.transform(T)
    far = one.copy(); far.data = one.data.copy(); far.name = far.data.name = "far"; bpy.context.scene.collection.objects.link(far)
    bpy.ops.object.select_all(action="DESELECT"); far.select_set(True); bpy.context.view_layer.objects.active = far
    d = far.modifiers.new("d", "DECIMATE"); d.ratio = .22; bpy.ops.object.modifier_apply(modifier="d")
    for q in (one, far): q.parent = rig; a = q.modifiers.new("Armature", "ARMATURE"); a.object = rig
    for q in (rig, one, far): q.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format="GLB", use_selection=True, export_yup=False, export_animations=False, export_image_format="WEBP", export_image_quality=82,
                              export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_active_vertex_color_when_no_material=True, export_influence_nb=4)
    print("MADE", name, [len(q.data.polygons) for q in (one, far)], round(top, 2))


for n in ONLY or CAST: person(n)
