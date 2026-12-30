"""Patterns are baked into one picture, with the real Blender. Skipped where there is none."""
import os, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, store, work
from test_levels_real import EXE, glb
# A lamp with a flat 128 x 4 picture for its light, like the one that ruined a bake, next to a patterned box
CODE = '''import bpy, kit
def build(a):
    noise = bpy.data.materials.new("Noise"); noise.use_nodes = True; t = noise.node_tree; n = t.nodes.new("ShaderNodeTexNoise"); s = next(x for x in t.nodes if x.type == "BSDF_PRINCIPLED"); t.links.new(n.outputs["Color"], s.inputs["Base Color"])
    glow = bpy.data.materials.new("Glow"); glow.use_nodes = True; t = glow.node_tree; i = t.nodes.new("ShaderNodeTexImage"); i.image = bpy.data.images.new("Fall", 128, 4); s = next(x for x in t.nodes if x.type == "BSDF_PRINCIPLED"); t.links.new(i.outputs[0], s.inputs["Emission Color"]); t.nodes.active = i; i.select = True
    for x, m in ((.25, glow), (-.25, noise)):
        bpy.ops.mesh.primitive_cube_add(size=.5, location=(x, 0, .25)); o = bpy.context.object; o.data.materials.append(m)
'''
SIZE = '''import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=sys.argv[-1])
o = next(o for o in bpy.data.objects if o.type == "MESH"); a = 0; u = o.data.uv_layers["Baked"].data if "Baked" in o.data.uv_layers else o.data.uv_layers[0].data
xs = [d.uv.x for d in u]; ys = [d.uv.y for d in u]; 
r = []
for f in o.data.polygons:
    c = [u[i].uv for i in f.loop_indices]; w, h = max(v.x for v in c) - min(v.x for v in c), max(v.y for v in c) - min(v.y for v in c)
    if len(c) == 4: r.append(min(w, h) / max(w, h))
print("@@UV", round(max(xs) - min(xs), 2), round(min(r or [1]), 2))
'''


@unittest.skipUnless(EXE, "no Blender")
class Bake(unittest.TestCase):
    def test_flat_picture_and_try(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, texture=512, photo=[640, 360]); work.approve_list(p, "T", [dict(name="Lamp", desc="d", size=[1, .5, .5], group="G")])
            work.begin(p, "lamp"); self.assertTrue(os.path.isdir(p.path("scripts")))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write(CODE)
            with ThreadPoolExecutor(2) as pool: t, r = pool.submit(work.trial, p, "lamp", views=[[[0, -.6, -1], [0, 0, .2]]], baked=True), pool.submit(work.build, store.Project(d), "lamp"); t, r = t.result(), r.result()
            self.assertNotIn("failed", t, t); self.assertTrue(t["baked"]); self.assertTrue(os.path.exists(t["look_at"])); self.assertNotIn("failed", r, r); self.assertIn("heaviest", r)
            s = os.path.join(d, "s.py"); open(s, "w").write(SIZE); _, lines = blender.run(EXE, s, [os.path.join(p.folder("lamp", 1), "model.glb")], timeout=100)
            x, y = map(float, next(l for l in lines if l.startswith("@@UV")).split()[1:]); self.assertGreater(x, .6, "the picture is hardly used: %s" % x); self.assertGreater(y, .9, "square faces are squashed: %s" % y)


if __name__ == "__main__": unittest.main()
