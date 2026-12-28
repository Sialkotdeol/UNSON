"""Prepares the people of the 3D view from Microsoft's Rocketbox avatars (MIT). Run by tools/blender/build.sh.
Every person becomes one mesh with one picture and 22 bones, facing +x, z up, 1.75 tall, with a simple copy for far away.
Vertex colour, red: what a corner belongs to (0 other, .25 shirt, .5 trousers, .75 skin, 1 hair).
Usage: blender -b --python people.py -- FOLDER_WITH_AVATARS OUT_FOLDER CAST_JSON [NAME ...]"""
import json, math, os, sys
import bpy, numpy as np
from mathutils import Matrix, Quaternion
SRC, OUT, LIST, *ONLY = sys.argv[sys.argv.index("--") + 1:]
CAST = {f"Male_Adult_{k}": ("tall", "m") for k in ("02", "03", "04", "06", "08", "09", "10", "12", "14", "17")} | {"Business_Male_02": ("tall", "m"), "Business_Female_01": ("small", "f")} \
    | {f"Female_Adult_{k}": ("small", "f") for k in ("01", "03", "05", "07", "08", "09", "14", "17")} | {"Female_Child_01": ("child", "f"), "Male_Child_01": ("child", "m")}
KEEP = ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [f"{s} {b}" for s in "LR" for b in ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot", "Toe0")]
SIZE = 2560, 1024                                   # the shared picture: body, head, then hair and eyelashes
TILE = {"body": (0, 1024), "head": (1024, 1024), "opacity": (2048, 512)}      # x, width


def picture(path, w, h, alpha):
    im = bpy.data.images.load(path); im.colorspace_settings.name = "Non-Color"; im.scale(w, h)                 # plain numbers: they are only copied
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im); a = a.reshape(h, w, 4)
    if not alpha: a[..., 3] = 1
    else:                                            # colour the empty pixels like the hair, so that its edges do not get a white line
        solid = a[..., 3] > .5; a[..., :3][~solid & (a[..., 3] < .1)] = a[..., :3][solid].mean(0) if solid.any() else .2
    return a


def person(name):
    size, gait = CAST[name]; d = f"{SRC}/{name}/"
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath=d + name + ".fbx")
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE"); one = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.polygons)); rig.animation_data_clear()
    pre = next(b.name for b in rig.data.bones if b.name.endswith("Pelvis"))[:-6]                         # the children's bones have another first name
    for g in one.vertex_groups: g.name = g.name.replace(pre, "Bip01 ")
    for b in rig.data.bones: b.name = b.name.replace(pre, "Bip01 ")
    for b in rig.pose.bones: b.matrix_basis = Matrix()
    bpy.context.view_layer.update(); bone = lambda b: rig.matrix_world @ rig.data.bones["Bip01 " + b].head_local
    toe = sum(((bone(s + " Toe0") - bone(s + " Foot")) for s in "LR"), start=bone("Pelvis") * 0); T = Matrix.Rotation(-math.atan2(toe.y, toe.x), 4, "Z")
    M = T @ one.matrix_world; R = T @ rig.matrix_world; low, top = (f((M @ v.co).z for v in one.data.vertices) for f in (min, max)); mid = T @ bone("Pelvis")
    S = Matrix.Scale(1.75 / (top - low), 4) @ Matrix.Translation((-mid.x, -mid.y, -low))
    one.parent = None; one.data.transform(S @ M); one.matrix_world = Matrix(); rig.data.transform(S @ R); rig.matrix_world = Matrix()
    for o in list(bpy.data.objects):
        if o not in (rig, one): bpy.data.objects.remove(o)
    # relaxed fingers: a small bend for all, then they become part of the hand
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE")
    for b in rig.pose.bones:
        if "Finger" in b.name:
            f = b.name.split("Finger")[1]; b.rotation_mode = "QUATERNION"; b.rotation_quaternion = Quaternion((0, 0, 1), (-.12 if f[0] == "0" else .22 + .04 * int(f[0])))
    bpy.context.view_layer.update(); mod = next(m for m in one.modifiers if m.type == "ARMATURE"); mod.object = rig
    bpy.ops.object.mode_set(mode="OBJECT"); bpy.context.view_layer.objects.active = one; one.select_set(True); bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE"); bpy.ops.pose.armature_apply(selected=False); bpy.ops.object.mode_set(mode="OBJECT")
    # 22 bones are enough: fingers move with the hand, the face with the head
    me = one.data; names = [g.name for g in one.vertex_groups]; to = {}
    for n in names:
        b = rig.data.bones.get(n)
        while b and b.name[6:] not in KEEP: b = b.parent
        to[n] = b.name if b else "Bip01 Pelvis"
    W = np.zeros((len(me.vertices), len(KEEP)), np.float32)
    for v in me.vertices:
        for g in v.groups: W[v.index, KEEP.index(to[names[g.group]][6:])] += g.weight
    one.vertex_groups.clear()
    for k, n in enumerate(KEEP):
        g = one.vertex_groups.new(name=n)
        for i in np.flatnonzero(W[:, k] > .004): g.add([int(i)], float(W[i, k]), "REPLACE")
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    for b in list(rig.data.edit_bones):
        if b.name[6:] not in KEEP: rig.data.edit_bones.remove(b)
        else: b.name = b.name[6:]
    bpy.ops.object.mode_set(mode="OBJECT")
    # three pictures become one
    color, normal = np.zeros((SIZE[1], SIZE[0], 4), np.float32), np.full((SIZE[1] // 2, SIZE[0] // 2, 4), (.5, .5, 1, 1), np.float32); color[..., 3] = 1
    slot = [next((k for k in TILE if k in m.name), "body") for m in me.materials]; uv = np.empty(len(me.loops) * 2, np.float32); layer = me.uv_layers[0]; layer.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2) % 1.0
    of = np.empty(len(me.loops), int); vert = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", vert)
    for p in me.polygons: of[p.loop_start:p.loop_start + p.loop_total] = p.material_index
    for k, (x, w) in TILE.items():
        if not os.path.exists(d + k + "_color.png"): continue                     # some have no loose hair
        color[:, x:x + w] = picture(d + k + "_color.png", w, SIZE[1], k == "opacity")
        if k != "opacity": normal[:, x // 2:(x + w) // 2] = picture(d + k + "_normal.png", w // 2, SIZE[1] // 2, False)
    kind = np.array(slot)[of]; art = np.empty((len(uv), 4), np.float32)
    for k, (x, w) in TILE.items():
        q = kind == k; uv[q, 0] = (uv[q, 0] * (w - 4) + x + 2) / SIZE[0]
    at = np.clip((uv * SIZE).astype(int), 0, np.array(SIZE) - 1); art = color[at[:, 1], at[:, 0]]; layer.data.foreach_set("uv", uv.ravel()); layer.name = "uv"
    share = lambda *b: sum(W[:, KEEP.index(k)] for k in b); both = lambda *b: [f"{s} {k}" for s in "LR" for k in b]
    hand, legs, feet = share(*both("Hand")), share("Pelvis", *both("Thigh", "Calf")), share(*both("Foot", "Toe0")); vk = np.full(len(me.vertices), "body", object); vk[vert] = kind
    part = np.where(vk == "head", .75, np.where(vk == "opacity", 1, np.where(hand > .5, .75, np.where(feet > .5, 0, np.where(legs > .5, .5, .25)))))
    while me.uv_layers[1:]: me.uv_layers.remove(me.uv_layers[-1])
    for a in list(me.color_attributes): me.color_attributes.remove(a)
    ca = me.color_attributes.new("part", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", np.c_[part, part * 0, part * 0, part * 0 + 1].astype(np.float32).ravel())
    # the simulation dresses its simple people (robot cameras) in the average colours of these clothes
    z = np.array([v.co for v in me.vertices]); lp = part[vert]; nx = np.array([v.normal.x for v in me.vertices])[vert]
    def mean(q): return "#%02X%02X%02X" % tuple(int(v * 255) for v in np.median(art[q, :3], 0)) if q.sum() > 5 else None
    face = (lp == .75) & (kind == "head") & (nx > .3) & (z[vert, 2] < 1.66) & (z[vert, 2] > 1.55); hair = (kind == "opacity") & (art[:, 3] > .5) & (z[vert, 2] > 1.6); scalp = (kind == "head") & (z[vert, 2] > 1.71)
    look = dict(id=name, size=size, gait=gait, shirt=mean((lp == .25) & (hand[vert] < .05)), trousers=mean(lp == .5), skin=mean(face) or mean(lp == .75), hair=mean(hair if hair.sum() > 150 else scalp) or "#2A1C14", style="long" if gait == "f" else "short")

    def image(n, a):
        im = bpy.data.images.new(n, a.shape[1], a.shape[0], alpha=True); im.colorspace_settings.name = "sRGB" if n == "color" else "Non-Color"; im.pixels.foreach_set(a.ravel()); im.pack(); return im
    mat = bpy.data.materials.new(name); mat.use_nodes = True; t = mat.node_tree; b = t.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .8
    c = t.nodes.new("ShaderNodeTexImage"); c.image = image("color", color); t.links.new(c.outputs["Color"], b.inputs["Base Color"]); t.links.new(c.outputs["Alpha"], b.inputs["Alpha"])
    g = t.nodes.new("ShaderNodeTexImage"); g.image = image("normal", normal); nm = t.nodes.new("ShaderNodeNormalMap"); t.links.new(g.outputs["Color"], nm.inputs["Color"]); t.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    me.materials.clear(); me.materials.append(mat); one.name = me.name = "near"
    for p in me.polygons: p.material_index = 0; p.use_smooth = True
    far = one.copy(); far.data = me.copy(); far.name = far.data.name = "far"; bpy.context.scene.collection.objects.link(far)
    bpy.ops.object.select_all(action="DESELECT"); far.select_set(True); bpy.context.view_layer.objects.active = far; m = far.modifiers.new("d", "DECIMATE"); m.ratio = .28; bpy.ops.object.modifier_apply(modifier="d")
    for q in (one, far): q.parent = rig; a = q.modifiers.new("Armature", "ARMATURE"); a.object = rig
    for q in (rig, one, far): q.select_set(True)
    bpy.ops.export_scene.gltf(filepath=f"{OUT}/{name}.glb", export_format="GLB", use_selection=True, export_yup=False, export_animations=False, export_image_format="WEBP", export_image_quality=85, export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_active_vertex_color_when_no_material=True, export_influence_nb=4)
    print("MADE", name, [len(q.data.polygons) for q in (one, far)], "height", round(top - low, 2), look); return look


looks = [person(n) for n in ONLY or CAST]
if not ONLY: json.dump(looks, open(LIST, "w"), indent=0)
