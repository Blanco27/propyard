"""Runs inside Blender: calls every part of the project's kit once and takes its picture."""
import importlib
import json
import math
import os
import sys
import traceback

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare  # noqa: E402
import run_build as rb  # noqa: E402

W, H = 480, 360


def load(names):
    """Fresh modules in an empty scene. Materials kept in a module would point into the last scene."""
    for m in [n for n, m in sys.modules.items() if n in names or n == "kit" or any((getattr(m, "__file__", "") or "").startswith(d) for d in JOB["kit"])]:
        del sys.modules[m]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for n in names:
        importlib.import_module(n)
    return sys.modules["kit"].PARTS if "kit" in sys.modules else {}


def sample(mat):
    """A block and a ball: shows edges, flat and round surfaces."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-.3, 0, .3))
    a = bpy.context.object
    a.data.transform(Matrix.Diagonal((.5, .4, .6, 1)))
    b = a.modifiers.new("Edge", "BEVEL")
    b.width, b.segments = .03, 3
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=.27, location=(.3, 0, .27))
    for o in (a, bpy.context.object):
        o.data.materials.append(mat)
    bpy.context.object.data.polygons.foreach_set("use_smooth", [True] * len(bpy.context.object.data.polygons))


def picture(name, part, out):
    if part["picture"]:
        if not os.path.isfile(part["picture"]):
            raise rb.Wrong("There is no picture %s." % part["picture"])
        s = bpy.context.scene
        page = compare.cell(part["picture"], W, H, cover=True)
        img = bpy.data.images.new("Photo", W, H)
        img.pixels.foreach_set(page.ravel())
        s.render.image_settings.file_format, s.render.image_settings.quality = "WEBP", 88
        s.view_settings.view_transform = "Standard"
        return img.save_render(os.path.join(out, name), scene=s)
    x = 0
    for k in part["show"]:
        before = set(bpy.context.scene.objects)
        r = part["make"](**k)
        for m in [r] if isinstance(r, bpy.types.Material) else [m for m in r if isinstance(m, bpy.types.Material)] if isinstance(r, (list, tuple)) else []:
            sample(m)
        new = [o for o in bpy.context.scene.objects if o not in before]
        if not new:
            raise rb.Wrong("%s returned neither a material nor an object." % part["call"])
        bpy.context.view_layer.update()
        c = [o.matrix_world @ Vector(v) for o in new for v in o.bound_box]
        lo, hi = min(v.x for v in c), max(v.x for v in c)
        for o in new:
            if o.parent is None:
                o.matrix_world = Matrix.Translation((x - lo, 0, 0)) @ o.matrix_world
        x += (hi - lo) * 1.15
    bpy.context.view_layer.update()
    rb.flatten()
    shoot, _ = rb.studio(rb.meshes(), out)
    shoot(name, (.35, -.85, .4), W, H, .86)


def pixels(path):
    import numpy as np
    img = bpy.data.images.load(path)
    img.scale(120, 90)  # noise doesn't count
    px = np.empty(120 * 90 * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px


def main():
    import numpy as np
    sys.path += [d for d in JOB["kit"] if d not in sys.path]
    out, cells = [], []
    names = list(load(JOB["modules"]))
    if not names:
        raise rb.Wrong("The kit has no parts yet. Mark functions with @kit.part(\"Wood\", \"boards and beams\").")
    for i, n in enumerate(names):
        part = load(JOB["modules"])[n]
        file = "part-%d.webp" % i
        try:
            picture(file, part, JOB["out"])
        except Exception as e:
            raise rb.Wrong("%s: %s: %s" % (n, type(e).__name__, e) if not isinstance(e, rb.Wrong) else str(e))
        old, diff = JOB["old"].get(n), 1
        if old and os.path.exists(old):
            diff = float(np.abs(pixels(old) - pixels(os.path.join(JOB["out"], file))).mean())
        out.append({"name": n, "use": part["use"], "call": part["call"], "file": file, "diff": round(diff, 4)})
    cells = [compare.cell(os.path.join(JOB["out"], x["file"]), W, H) for x in out]
    cols = min(4, math.ceil(math.sqrt(len(cells))))
    compare.save(compare.grid(cells, cols), os.path.join(JOB["out"], "all.png"))
    rb.say("KIT", parts=out)


with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
    JOB = json.load(f)
try:
    main()
except rb.Wrong as e:
    rb.say("WRONG", text=str(e))
    sys.exit(1)
except Exception as e:
    rb.say("WRONG", text="%s: %s\n%s" % (type(e).__name__, e, "\n".join(traceback.format_exc().splitlines()[-6:])))
    sys.exit(1)
