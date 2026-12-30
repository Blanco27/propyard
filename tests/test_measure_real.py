"""Measuring models and finding their painted side, with the real Blender. Skipped where there is none."""
import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, known, store
from store import Refused
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
MAKE = """import bpy,sys
out=sys.argv[-1]
def mat(n,c):
    m=bpy.data.materials.new(n);m.use_nodes=True;s=next(x for x in m.node_tree.nodes if x.type=="BSDF_PRINCIPLED");s.inputs["Base Color"].default_value=(*c,1);s.inputs["Roughness"].default_value=1;return m
def save(n): bpy.ops.export_scene.gltf(filepath=out+"/"+n+".glb",export_apply=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,.05));o=bpy.context.object;o.scale=(.8,.4,.1);bpy.ops.object.transform_apply(scale=True);o.data.materials.append(mat("Red",(1,0,0)));b=o.modifiers.new("B","BEVEL");b.width=.02;b.segments=1
bpy.ops.mesh.primitive_cylinder_add(vertices=12,radius=.1,depth=.3,location=(0,0,.3));bpy.context.object.data.materials.append(mat("Blue",(0,0,1)));save("table")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=1);o=bpy.context.object;o.scale=(2,2,.1);bpy.ops.object.transform_apply(scale=True);o.data.materials.append(mat("Black",(0,0,0)));o.data.materials.append(mat("Wood",(.5,.25,.1)))
for f in o.data.polygons: f.material_index=int(f.normal.z<-.5)
save("ceiling")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=1);bpy.context.object.data.materials.append(mat("Coal",(.01,.01,.01)));save("coal")
"""


@unittest.skipUnless(EXE, "no Blender here")
class Measure(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            m = os.path.join(d, "models"); os.makedirs(m); s = os.path.join(d, "make.py"); open(s, "w").write(MAKE); self.assertEqual(blender.run(EXE, s, [m])[0], 0)
            p = store.Project(d); out = {o["id"]: o for o in known.read(p, "models")[0]}; self.assertIn("from below", out["ceiling"]["note"]); self.assertEqual((out["table"]["note"], out["coal"]["note"]), ("", ""))
            r = known.measure(p, ["known:Table", "models/ceiling.glb"]); t = r["table"]; self.assertEqual(t["pieces"], 2); self.assertEqual(t["size_m"], [.8, .4, .45]); self.assertEqual(t["largest_pieces_cm"][0], "80 x 40 x 10"); self.assertEqual(t["round_pieces"], ["20 cm across, 12 sides"])
            self.assertAlmostEqual(t["cut_edges_cm"]["width"][1], 2.83, 1); self.assertEqual({c.split()[0] for c in t["colours"]}, {"#ff0000", "#0000ff"}); self.assertEqual(len(r["models/ceiling.glb"]["colours"]), 2)
            with self.assertRaisesRegex(Refused, "no model called nothing"): known.measure(p, ["nothing"])
            self.assertFalse([f for f in os.listdir(known.folder(p)) if f.startswith("measure-")])


if __name__ == "__main__": unittest.main()
