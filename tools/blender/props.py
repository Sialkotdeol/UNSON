"""Turns the downloaded objects into light GLB files: right size, z up, small textures."""
import math, os, sys
import bpy
from mathutils import Matrix, Vector
RAW, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
#        file, which objects (part of the name), height in metres, triangles, turn about z (degrees)
MAKE = {"plant": ("pachira_aquatica_01", "", 1.05, 9000, 0), "extinguisher": ("korean_fire_extinguisher_01", "", .5, 2500, 0), "clock": ("wall_clock", "", .32, 2500, 0),
        "camera": ("security_camera_01", "", .2, 2000, 0), "cup": ("tea_set_01", "", .09, 1500, 0)}
for name, (src, part, height, tris, turn) in MAKE.items():
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f"{RAW}/{src}/{src}.gltf")
    obs = [o for o in bpy.data.objects if o.type == "MESH"]; print("PARTS", name, [(o.name, [round(x, 2) for x in o.dimensions], len(o.data.polygons)) for o in obs])
    if name == "plant": obs = [o for o in obs if o.name.endswith("_d")]
    if name == "cup": obs = [o for o in obs if "cup" in o.name.lower()][:1] or obs[:1]
    if name == "extinguisher": obs = [o for o in obs if not any(x in o.name.lower() for x in ("base", "stand", "holder"))] or obs
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM"); bpy.ops.object.transform_apply()
    if len(obs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = o.data.name = name; n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if n > tris: d = o.modifiers.new("d", "DECIMATE"); d.ratio = tris / n; bpy.ops.object.modifier_apply(modifier="d")
    b = [Vector(v.co) for v in o.data.vertices]; lo, hi = [Vector(f(v[k] for v in b) for k in range(3)) for f in (min, max)]; mid = (lo + hi) / 2
    o.data.transform(Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(height / (hi.z - lo.z), 4) @ Matrix.Translation((-mid.x, -mid.y, -lo.z)))
    for i in bpy.data.images:
        if i.size[0] > 512: i.scale(512, 512)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=f"{OUT}/{name}.glb", export_format="GLB", use_selection=True, export_yup=False, export_animations=False, export_image_format="WEBP", export_image_quality=80)
    print("MADE", name, len(o.data.polygons), [round(x, 2) for x in o.dimensions])
