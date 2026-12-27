"""Works out the light of the building with real light rays (Cycles) and stores it in pictures for the browser.
Input: scene.json from dump.py (triangles and colours of everything that never moves)."""
import json, math, os, sys, time
import bpy, numpy as np
from mathutils import Matrix, Vector
SRC, OUT, SIZE, RAYS = (sys.argv[sys.argv.index("--") + 1:] + ["2048", "256"])[:4]; SIZE, RAYS = int(SIZE), int(RAYS)
d = json.load(open(SRC)); name = d["site"]; H = d["height"]
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = sc.collection
pos = np.fromfile(SRC.replace(".json", ".bin"), np.float32).reshape(-1, 3)
# one mesh out of all triangles, equal corners welded, order kept
key = np.round(pos * 20000).astype(np.int64); part = np.repeat(np.arange(len(d["counts"])), d["counts"])
_, first, back = np.unique(np.c_[key, part], axis=0, return_index=True, return_inverse=True); back = back.ravel()
me = bpy.data.meshes.new("building"); tri = back.reshape(-1, 3); me.from_pydata(pos[first].tolist(), [], tri.tolist()); o = bpy.data.objects.new("building", me); col.objects.link(o)
assert len(me.loops) == len(pos)
colors = {}
for c in d["colors"]: colors.setdefault(tuple(round(x, 3) for x in c), len(colors))
image = bpy.data.images.new("bake", SIZE, SIZE, float_buffer=True, alpha=False, is_data=True)
for c in colors:
    m = bpy.data.materials.new("m"); m.use_nodes = True; t = m.node_tree; t.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*[min(x, .85) for x in c], 1); t.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
    n = t.nodes.new("ShaderNodeTexImage"); n.image = image; t.nodes.active = n; me.materials.append(m)
me.polygons.foreach_set("material_index", np.repeat([colors[tuple(round(x, 3) for x in c)] for c in d["colors"]], [n // 3 for n in d["counts"]]).astype(np.int32))
me.polygons.foreach_set("use_smooth", np.ones(len(tri), bool)); me.set_sharp_from_angle(angle=math.radians(35))
bpy.context.view_layer.objects.active = o; o.select_set(True); me.uv_layers.new(name="uv"); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
t0 = time.time(); bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=2.5 / SIZE, margin_method="FRACTION", area_weight=0, correct_aspect=False, scale_to_bounds=False)
bpy.ops.object.mode_set(mode="OBJECT"); uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
a, b, c = uv[0::3], uv[1::3], uv[2::3]; e1, e2 = b - a, c - a; used = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum() / 2; print(f"UNWRAP {len(tri)} triangles, {used:.0%} of the picture used, {time.time() - t0:.0f} s")
pp = pos.reshape(-1, 3, 3); area = np.linalg.norm(np.cross(pp[:, 1] - pp[:, 0], pp[:, 2] - pp[:, 0]), axis=1).sum() / 2; print(f"DENSITY {SIZE * math.sqrt(used / area):.0f} pixels per metre")

sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try: pr.compute_device_type = kind; pr.get_devices(); break
    except TypeError: pass
for q in pr.devices: q.use = q.type != "CPU"
sc.cycles.device = "GPU"; sc.cycles.samples = RAYS; sc.cycles.max_bounces = 10; sc.cycles.diffuse_bounces = 8; sc.cycles.sample_clamp_indirect = 8; sc.render.bake.margin = 12; sc.render.bake.use_clear = True
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True; back_ = world.node_tree.nodes["Background"]
lamps = []
for x, y in d["lamps"]:
    l = bpy.data.lights.new("l", "AREA"); l.shape = "RECTANGLE"; l.size, l.size_y = 1.2, .3; q = bpy.data.objects.new("l", l); q.location = (x, y, H - .03); col.objects.link(q); l.energy = 11 * math.pi * 1.2 * .3; lamps.append(q)
s = bpy.data.lights.new("sun", "SUN"); s.angle = .01; sun = bpy.data.objects.new("sun", s); col.objects.link(sun)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); col.objects.link(cam); sc.camera = cam
def light(lamp=0, sky=0, to=None):
    for q in lamps: q.hide_render = not lamp
    back_.inputs[0].default_value = (1, 1, 1, 1); back_.inputs[1].default_value = sky; sun.hide_render = to is None; s.energy = 1
    if to: x, y, z = to; sun.rotation_euler = Vector((x, -z, y)).to_track_quat("Z", "Y").to_euler()
ranges = {}
def clean(a):
    """Removes the grain with Blender's own noise remover (Open Image Denoise)."""
    im = bpy.data.images.new("grain", SIZE, SIZE, float_buffer=True, is_data=True); q = np.ones((SIZE, SIZE, 4), np.float32); q[..., :3] = a; im.pixels.foreach_set(q.ravel()); im.filepath_raw = f"{bpy.app.tempdir}g.exr"; im.file_format = "OPEN_EXR"; im.save()
    g = bpy.data.node_groups.new("clean", "CompositorNodeTree"); g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    i, n, o_ = g.nodes.new("CompositorNodeImage"), g.nodes.new("CompositorNodeDenoise"), g.nodes.new("NodeGroupOutput"); i.image = bpy.data.images.load(im.filepath_raw); i.image.colorspace_settings.name = "Non-Color"; g.links.new(i.outputs[0], n.inputs[0]); g.links.new(n.outputs[0], o_.inputs[0])
    old = sc.cycles.samples; sc.cycles.samples = 1; sc.compositing_node_group = g; sc.render.use_compositing = True; sc.render.resolution_x = sc.render.resolution_y = SIZE; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "OPEN_EXR"; sc.render.image_settings.color_depth = "32"; sc.render.filepath = f"{bpy.app.tempdir}c.exr"; bpy.ops.render.render(write_still=True); sc.cycles.samples = old
    r = bpy.data.images.load(sc.render.filepath); r.colorspace_settings.name = "Non-Color"; p = np.empty(SIZE * SIZE * 4, np.float32); r.pixels.foreach_get(p); p = p.reshape(SIZE, SIZE, 4)[..., :3]
    print(f"CLEAN mean before {a.mean():.4f} after {p.mean():.4f}")
    for q in (im, i.image, r): bpy.data.images.remove(q)
    return np.where(a.sum(2, keepdims=True) > 0, p, 0)
def bake(k, only_bounced):
    t = time.time(); sc.render.bake.use_pass_direct, sc.render.bake.use_pass_indirect, sc.render.bake.use_pass_color = not only_bounced, True, False
    bpy.ops.object.bake(type="DIFFUSE"); a = np.empty(SIZE * SIZE * 4, np.float32); image.pixels.foreach_get(a); a = a.reshape(SIZE, SIZE, 4)[..., :3] * math.pi      # light that arrives per square metre
    g = np.sqrt(np.maximum(clean(a), 0))
    top = float(np.percentile(g[g > 0], 99.9)); ranges[k] = top * top
    im = bpy.data.images.new(k, SIZE, SIZE, alpha=False); im.colorspace_settings.name = "Non-Color"; q = np.ones((SIZE, SIZE, 4), np.float32); q[..., :3] = np.clip(g / top, 0, 1); im.pixels.foreach_set(q.ravel()); im.file_format = "WEBP"
    im.save(filepath=f"{OUT}/{name}_{k}.webp", quality=94); print(f"BAKED {k} brightest {top * top:.2f} middle {np.median(g[g > 0]) ** 2:.3f}, {time.time() - t:.0f} s")
light(lamp=1); bake("lamp", False)
light(sky=1); bake("sky", False)
for k, v in d["suns"].items(): light(to=v); bake("sun_" + k, True)
np.clip(np.round(uv * 65535), 0, 65535).astype(np.uint16).tofile(f"{OUT}/{name}.bin"); json.dump(dict(counts=d["counts"], range=ranges), open(f"{OUT}/{name}.json", "w"))
