"""Runs inside Blender: photos of a model the user had before, and what pieces it is made of."""
import json
import os
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402
import run_build as rb  # noqa: E402

job = json.load(open(sys.argv[-1], encoding="utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
kit.ORIGINAL = job["model"]
parts = kit.original()
rows = []
for o in parts:
    lo, hi = rb.bounds([o])
    rows.append({"name": o.name, "tris": sum(len(f.vertices) - 2 for f in o.data.polygons), "from": [round(x, 3) for x in lo], "to": [round(x, 3) for x in hi], "materials": rb.named([o])[:3]})
rb.photos(parts, job["out"], *job["photo"])
with open(os.path.join(job["out"], "pieces.json"), "w", encoding="utf-8") as f:
    json.dump(rows, f)
