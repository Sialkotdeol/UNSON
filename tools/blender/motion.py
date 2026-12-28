"""Reads recorded human movements (Microsoft Rocketbox, MIT) and stores them small: tools/blender/build.sh runs it.
Usage: blender -b --python motion.py -- FBX_FOLDER OUT_FOLDER
motion.bin  every bone's turn against its parent, for the browser view.   walk.json  hip, knee and arm angles of one step cycle, for sim/people.py"""
import json, math, os, sys
import bpy, numpy as np
from mathutils import Matrix, Quaternion
SRC, OUT = sys.argv[sys.argv.index("--") + 1:]
BONES = ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [f"{s} {b}" for s in "LR" for b in ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot", "Toe0")]
CLIPS = {"walk_m": ("m_walk_neutral", 1), "walk_f": ("f_walk_neutral", 1), "idle_m": ("m_idle_neutral_02", 3), "idle_f": ("f_idle_neutral_02", 3), "talk_m": ("m_gestic_talk_neutral_01", 3), "talk_f": ("f_gestic_talk_neutral_01", 3), "wave_m": ("m_wave_01", 2), "wave_f": ("f_wave_01", 2)}
head, data, walk = {"bones": BONES, "clips": {}}, [], {}
for name, (f, skip) in CLIPS.items():
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath=f"{SRC}/{f}.max.fbx")
    a = next(o for o in bpy.data.objects if o.type == "ARMATURE"); sc = bpy.context.scene; P = lambda b: a.pose.bones["Bip01 " + b]
    act = next(x for x in bpy.data.actions if x.name.startswith("Bip01|")); n = int(act.frame_range[1] - act.frame_range[0]); quats, pos = [], []
    for k in range(0, n, skip):
        sc.frame_set(int(act.frame_range[0]) + k); M = {b: a.matrix_world @ P(b).matrix for b in BONES}; pos.append({b: np.array(M[b].translation) for b in BONES})
        if k == 0:                                     # turn so that the person looks along +x
            toe = sum(pos[0][s + " Toe0"] - pos[0][s + " Foot"] for s in "LR"); turn = Matrix.Rotation(-math.atan2(toe[1], toe[0]), 4, "Z"); up = {b: next((q.name[6:] for q in P(b).parent_recursive if q.name[6:] in BONES), None) for b in BONES}
            start = pos[0]["Pelvis"].copy()
        G = {b: (turn @ M[b]).to_quaternion() for b in BONES}; quats.append([(G[up[b]].inverted() @ G[b] if up[b] else G[b]) for b in BONES])
    T = np.array(turn.to_3x3()); pos = [{b: T @ (p[b] - [start[0], start[1], 0]) for b in BONES} for p in pos]
    q = np.array([[tuple(v) for v in r] for r in quats], np.float32)
    for k in range(1, len(q)): q[k][(q[k] * q[k - 1]).sum(-1) < 0] *= -1
    hip = np.array([p["Pelvis"] for p in pos]); leg = np.linalg.norm(pos[0]["L Thigh"] - pos[0]["L Calf"]) + np.linalg.norm(pos[0]["L Calf"] - pos[0]["L Foot"])
    head["parents"] = [BONES.index(up[b]) if up[b] else -1 for b in BONES]
    head["clips"][name] = dict(at=sum(map(len, data)) // 4, frames=len(q), fps=30 / skip, sway=[round(float(v), 4) for v in hip[:, 1] - hip[:, 1].mean()] if "walk" in name else 0)
    data.append(np.round(q.reshape(-1) * 32767).astype(np.int16))
    rx = np.array([[p["R Hand"][2] - p["Head"][2], p["L Hand"][2] - p["Head"][2]] for p in pos]); print("CLIP", name, len(q), "start pelvis", hip[0].round(2), "end", hip[-1].round(2), "leg", round(leg, 3), "hand above head R/L", rx.max(0).round(2), rx.argmax(0))
    if name.startswith("walk"):
        def pitch(u, v): return [round(math.atan2(-(p[v][0] - p[u][0]), -(p[v][2] - p[u][2])), 4) for p in pos]
        step = hip[-1][0] * len(pos) / (len(pos) - 1); walk[name[-1]] = dict(frames=len(pos), cycle=round(step / leg, 4), speed=round(step / len(pos) * 30, 3), leg=round(float(leg), 4), **{k: pitch(u, v) for k, u, v in (("thigh", "L Thigh", "L Calf"), ("shin", "L Calf", "L Foot"), ("uarm", "L UpperArm", "L Forearm"), ("farm", "L Forearm", "L Hand"), ("thigh_r", "R Thigh", "R Calf"))})
os.makedirs(OUT, exist_ok=True); np.concatenate(data).tofile(f"{OUT}/motion.bin"); json.dump(head, open(f"{OUT}/motion.json", "w"), separators=(",", ":")); json.dump(walk, open(f"{OUT}/walk.json", "w"), separators=(",", ":"))
print("PARENTS", dict(zip(BONES, head["parents"])))
