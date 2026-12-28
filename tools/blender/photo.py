"""One ray-traced photo (Cycles) of the moment that the browser sent. Usage: blender -b --python photo.py -- scene.glb info.json out.png SAMPLES GPU|CPU sky.webp
The scale of light is the same as in light.py, so the photo has the brightness of the live view."""
import json, math, sys, time
import bpy
from mathutils import Matrix, Vector
GLB, INFO, OUT, RAYS, CHIP, SKY = sys.argv[sys.argv.index("--") + 1:]; d = json.load(open(INFO)); t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = sc.collection
bpy.ops.import_scene.gltf(filepath=GLB)
print("PHOTO loaded", len(bpy.data.objects), "objects", round(time.time() - t0, 1), "s")

for q in bpy.data.objects:
    if q.name.startswith("cut"): q.visible_camera = False
for m in bpy.data.materials:
    if not m.node_tree or "Principled BSDF" not in m.node_tree.nodes: continue
    t, b = m.node_tree, m.node_tree.nodes["Principled BSDF"]; new, link = t.nodes.new, t.links.new
    if m.name.startswith("floor"): b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value = .8, .09      # polish
    look = d["people"].get(m.name.split(".")[0])
    if look:                                             # the colours of this person's shirt, trousers, skin and hair, like web/js/people.js
        tex = b.inputs["Base Color"].links[0].from_socket; at = new("ShaderNodeAttribute"); at.attribute_name = "_PART"; now = tex; W = (.3, .59, .11)
        lum = new("ShaderNodeVectorMath"); lum.operation = "DOT_PRODUCT"; link(tex, lum.inputs[0]); lum.inputs[1].default_value = W
        for i, (tint, mean) in enumerate(zip(*look)):
            v = new("ShaderNodeVectorMath")
            if i == 2: v.operation = "MULTIPLY"; link(tex, v.inputs[0]); v.inputs[1].default_value = [1 + .7 * (a / c - 1) for a, c in zip(tint, mean)]
            else:
                k = new("ShaderNodeMath"); k.operation = "MULTIPLY"; link(lum.outputs["Value"], k.inputs[0]); k.inputs[1].default_value = 1 / sum(a * w for a, w in zip(mean, W))
                c = new("ShaderNodeClamp"); link(k.outputs[0], c.inputs[0]); c.inputs[1].default_value, c.inputs[2].default_value = .3, 2.2; v.operation = "SCALE"; v.inputs[0].default_value = tint; link(c.outputs[0], v.inputs["Scale"])
            on = new("ShaderNodeMath"); on.operation = "COMPARE"; link(at.outputs["Fac"], on.inputs[0]); on.inputs[1].default_value, on.inputs[2].default_value = i + 1, .5
            mix = new("ShaderNodeMix"); mix.data_type = "RGBA"; link(on.outputs[0], mix.inputs[0]); link(now, mix.inputs[6]); link(v.outputs[0], mix.inputs[7]); now = mix.outputs[2]
            if i == 2: b.inputs["Subsurface Radius"].default_value = (1, .35, .2); b.inputs["Subsurface Scale"].default_value = .004; half = new("ShaderNodeMath"); half.operation = "MULTIPLY"; link(on.outputs[0], half.inputs[0]); half.inputs[1].default_value = .5; link(half.outputs[0], b.inputs["Subsurface Weight"])
        link(now, b.inputs["Base Color"])
    elif not b.inputs["Roughness"].links and b.inputs["Transmission Weight"].default_value == 0 and b.inputs["Alpha"].default_value == 1 and b.inputs["Roughness"].default_value < .7:      # smudges
        g = new("ShaderNodeTexCoord"); n = new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 18; n.inputs["Detail"].default_value = 5; r = new("ShaderNodeMapRange"); q = b.inputs["Roughness"].default_value
        link(g.outputs["Object"], n.inputs["Vector"]); link(n.outputs[0], r.inputs[0]); r.inputs[1].default_value, r.inputs[2].default_value, r.inputs[3].default_value, r.inputs[4].default_value = .3, .7, q * .7, min(1, q * 1.4); link(r.outputs[0], b.inputs["Roughness"])

# ---- light ----
for x, y in d["lamps"]:
    l = bpy.data.lights.new("lamp", "AREA"); l.shape = "RECTANGLE"; l.size, l.size_y = 1.2, .3; l.energy = 11 * math.pi * 1.2 * .3; l.color = d["lamp"]
    q = bpy.data.objects.new("lamp", l); q.location = (x, y, d["height"] - .03); q.visible_camera = q.visible_glossy = False; col.objects.link(q)
(x, y, z), c = d["sun"]; k = max(c); s = bpy.data.lights.new("sun", "SUN"); s.angle = .01; s.color = [v / k for v in c]; s.energy = k; q = bpy.data.objects.new("sun", s); q.rotation_euler = Vector((x, -z, y)).to_track_quat("Z", "Y").to_euler(); col.objects.link(q)
w = sc.world = bpy.data.worlds.new("w"); w.use_nodes = True; t = w.node_tree; link, new = t.links.new, t.nodes.new; b = t.nodes["Background"]; b.inputs[0].default_value = (*d["sky"], 1)
pic = new("ShaderNodeTexEnvironment"); pic.image = bpy.data.images.load(SKY); g, mp = new("ShaderNodeTexCoord"), new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value[2] = -2.2; link(g.outputs["Generated"], mp.inputs[0]); link(mp.outputs[0], pic.inputs[0])
m = new("ShaderNodeVectorMath"); m.operation = "MULTIPLY"; link(pic.outputs[0], m.inputs[0]); m.inputs[1].default_value = d["out"]; b2 = new("ShaderNodeBackground"); link(m.outputs[0], b2.inputs[0])
ray, mix = new("ShaderNodeLightPath"), new("ShaderNodeMixShader"); link(ray.outputs["Is Diffuse Ray"], mix.inputs[0]); link(b2.outputs[0], mix.inputs[1]); link(b.outputs[0], mix.inputs[2]); link(mix.outputs[0], t.nodes["World Output"].inputs[0])

# ---- camera ----
e = d["camera"]; M = Matrix([[e[r + 4 * c] for c in range(4)] for r in range(4)]); cam = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", cam); col.objects.link(o); sc.camera = o
o.matrix_world = Matrix.Rotation(math.pi / 2, 4, "X") @ M; cam.sensor_fit = "VERTICAL"; cam.sensor_height = 24; cam.angle = math.radians(d["fov"]); cam.clip_start = .02
if d["stop"]: cam.dof.use_dof = True; cam.dof.focus_distance = d["focus"]; cam.dof.aperture_fstop = d["stop"]

sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try: pr.compute_device_type = kind; pr.get_devices(); break
    except TypeError: pass
for q in pr.devices: q.use = q.type != "CPU"
y = sc.cycles; y.device = "GPU" if CHIP == "GPU" and any(q.use for q in pr.devices) else "CPU"; y.samples = int(RAYS); y.use_adaptive_sampling = True; y.adaptive_threshold = .02; y.use_denoising = True; y.denoising_use_gpu = False; y.denoiser = "OPENIMAGEDENOISE"; y.max_bounces = 10; y.diffuse_bounces = 6; y.transparent_max_bounces = 24; y.sample_clamp_indirect = 6; y.caustics_reflective = y.caustics_refractive = False
r = sc.render; r.resolution_x, r.resolution_y = d["size"]; r.resolution_percentage = 100; r.image_settings.file_format = "PNG"; r.filepath = OUT
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = math.log2(d["exposure"])
t1 = time.time(); bpy.ops.render.render(write_still=True); print("PHOTO light", round(time.time() - t1, 1), "s, everything", round(time.time() - t0, 1), "s")
