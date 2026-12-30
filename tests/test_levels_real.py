"""Simpler versions for the distance and texture size, with the real Blender. Skipped where there is none."""
import json, os, struct, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, store, work
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
CODE = '''import bpy, kit
def build(a):
    m = kit.cel("Clay", "#c9785a", "#8a4a38"); kit.lathe("Pot", [(0, 0), (.1, 0), (.16, .1), (.14, .2), (.1, .28), (.12, .3), (.11, .3), (0, .28)], m, 48)
    if a["id"] == "own": kit.level(kit.lathe("Rough", [(0, 0), (.16, .1), (0, .3)], kit.paint("P", "#c9785a"), 8), 1)
'''
def glb(f):
    d = open(f, "rb").read(); n = struct.unpack("<I", d[12:16])[0]; return json.loads(d[20:20 + n])


@unittest.skipUnless(EXE, "no Blender")
class Levels(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, far=[.45, .2], texture=1024, photo=[640, 360]); work.approve_list(p, "T", [dict(name=n, desc="d", size=[.32, .32, .3], group="G") for n in ("Pot", "Own")]); os.makedirs(p.path("scripts"))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write(CODE)
            with ThreadPoolExecutor(2) as pool: a, b = pool.map(lambda n: work.build(store.Project(d), n), ("pot", "own"))
            for r in (a, b): self.assertNotIn("failed", r, r); self.assertEqual(len(r["far"]), 2); self.assertTrue(os.path.exists(r["look_at_levels"]))
            self.assertLess(abs(a["far"][0] / a["tris"] - .45), .05); self.assertLess(a["far"][1], a["far"][0]); self.assertEqual(a["tris"], b["tris"]); self.assertLess(b["far"][0], 60)
            for i in ("", "-1", "-2"): g = glb(os.path.join(p.folder("pot", 1), "model%s.glb" % i)); self.assertEqual((len(g["meshes"]), len(g["images"])), (1, 1))
            self.assertEqual(p.state()[0]["pot"]["clips"][0]["far"], a["far"])

    def test_nothing_gets_lost_quietly(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, photo=[640, 360]); work.approve_list(p, "T", [dict(name="Box", desc="d", size=[1, 1, 1], group="G")]); os.makedirs(p.path("scripts"))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write("""import bpy, kit
def build(a):
    m = kit.paint("S", "#888888")
    for x, s in ((0, 1), (.25, .5)):
        bpy.ops.mesh.primitive_cube_add(size=s, location=(x, 0, .5)); bpy.context.object.data.materials.append(m)
    bpy.ops.mesh.primitive_cube_add(size=1); kit.level(bpy.context.object, 1); kit.problem("The lid is open.")
""")
            t = work.trial(p, "box"); self.assertIn("The lid is open.", t["problems"]); self.assertTrue(any("1 simpler version for the distance" in x for x in t["hints"]), t["hints"]); self.assertRegex(str(t["problems"] + t["hints"]), r"z-fighting.* near \(0\.50, ")

    def test_place_print_look_and_gap(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, photo=[640, 360]); work.approve_list(p, "T", [dict(name="Wall", desc="d", size=[1, .5, 1], group="G")]); os.makedirs(p.path("scripts"))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write("""import bpy, kit
def build(a):
    kit.keep_place(); print("seam ok"); m = kit.paint("S", "#888888")
    for x, y, z, s in ((.5, .25, .4, (1, .5, 1)), (.5, .25, .95, (.1, .1, .08))):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z)); o = bpy.context.object; o.scale = s; o.data.materials.append(m)
""")
            t = work.trial(p, "wall", views=[[[0, -2, 2], [.5, .25, .5]]]); self.assertEqual(t["printed"], "seam ok"); self.assertTrue(any("10.0 mm from Cube" in x for x in t["problems"]), t["problems"])
            work.build(p, "wall"); g = glb(os.path.join(p.folder("wall", 1), "model.glb")); a = [x for x in g["accessors"] if x["type"] == "VEC3" and "min" in x][0]; self.assertEqual([round(x, 3) for x in a["min"]], [0, -.1, -.5])


if __name__ == "__main__": unittest.main()
