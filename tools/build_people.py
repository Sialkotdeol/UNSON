"""Makes simple friendly people (our own shapes, not real persons), for MuJoCo (OBJ) and the browser (GLB).

Every part is drawn at its joint for a 1.75 m person; it is scaled for other heights.
Run: .venv/bin/python tools/build_people.py
"""
import sys
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.build_robot import loft, place, slab


def tube(profile, seg=28):
    """profile rows: z, centre x, half x, half y"""
    return loft([(z, cx, hx, hy, 2.3) for z, cx, hx, hy in profile], seg)


def parts():
    ico = trimesh.creation.icosphere
    head = ico(3, 1.0)
    head.apply_scale([.095, .078, .118])
    head.vertices[:, 0] += np.where(head.vertices[:, 2] < 0, .006, 0)
    nose = ico(1, .014)
    skin = [place(head, (.012, 0, .72)), place(nose, (.108, 0, .715)),
            tube([(.50, 0, .05, .05), (.56, 0, .047, .047), (.64, .005, .047, .047)])]
    skin += [place(ico(1, .017), (.01, s * .078, .72)) for s in (1, -1)]
    cap = ico(3, 1.0)
    cap.apply_scale([.105, .088, .125])
    v = cap.vertices
    short = trimesh.Trimesh(v, cap.faces[(v[cap.faces].mean(1) @ [-.75, 0, 1] > .025)], process=False)
    long_ = trimesh.util.concatenate([short.copy(), place(slab(.03, .075, .22, .02, 2.6, 28), (-.075, 0, -.06))])
    return {
        "torso": tube([(-.06, 0, .085, .145), (-.02, 0, .108, .165), (.08, 0, .10, .150), (.2, 0, .098, .145), (.34, .005, .112, .172),
                       (.42, 0, .105, .182), (.48, -.005, .08, .150), (.515, -.005, .055, .07), (.52, -.005, .03, .04)], 36),
        "skin": trimesh.util.concatenate([trimesh.Trimesh(m.vertices, m.faces, process=False) for m in skin]),
        "eyes": trimesh.util.concatenate([place(ico(1, .0105), (.098, s * .032, .737)) for s in (1, -1)] +
                                         [place(slab(.004, .02, .004, .001, 2.5, 16), (.103, 0, .672))]),
        "hair_short": place(short, (.004, 0, .728)),
        "hair_long": place(long_, (.004, 0, .728)),
        "upper_arm": tube([(-.29, 0, .035, .035), (-.15, 0, .044, .042), (-.02, 0, .052, .05), (.03, 0, .035, .035)]),
        "forearm": tube([(-.335, .008, .014, .008), (-.30, .006, .036, .016), (-.25, .003, .034, .018), (-.22, 0, .023, .02),
                         (-.08, 0, .036, .034), (.01, 0, .034, .034), (.02, 0, .02, .02)]),
        "thigh": tube([(-.44, 0, .05, .05), (-.25, 0, .065, .062), (-.05, 0, .08, .075), (.02, 0, .07, .07)]),
        "shin": tube([(-.40, 0, .042, .04), (-.2, -.004, .052, .048), (-.05, 0, .054, .05), (.02, 0, .045, .045)]),
        "shoe": place(slab(.13, .045, .075, .025, 2.8, 32), (.045, 0, -.405)),
    }


def main():
    out = ROOT / "assets/people"
    out.mkdir(exist_ok=True)
    scene = trimesh.Scene()
    for n, m in parts().items():
        m = trimesh.Trimesh(m.vertices, m.faces, process=False)
        (out / f"{n}.obj").write_text(trimesh.exchange.obj.export_obj(m, include_normals=True, header=None))
        m.vertex_normals
        scene.add_geometry(m, node_name=n, geom_name=n)
    # Note: this GLB stays z up on purpose, the browser places each part itself
    (ROOT / "assets/glb/people.glb").write_bytes(scene.export(file_type="glb", include_normals=True))


if __name__ == "__main__":
    main()
