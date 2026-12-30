"""Comic lines: none, inner or all, with the real Blender. Skipped where there is none."""
import os, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
import test_levels_real as L
import limits, store, work
CODE = '''import bpy, kit
def build(a):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.5, location=(0, 0, .5)); o = bpy.context.object; o.name = "Ball"; o.data.materials.append(kit.paint("Red", "#c04030"))
    kit.draw(o, [(-.3, -.5, .6), (.3, -.5, .6)], .02, kit.paint("Ink", "#14161c")); kit.draw(o, [(-.3, -.5, .4), (.3, -.5, .4)], .02, kit.paint("Gold", "#d39a3a"), name="Seam")
    around, = kit.outline(o, .01); print(kit.LINES)
'''


@unittest.skipUnless(L.EXE, "no Blender")
class Lines(unittest.TestCase):
    def test_three_ways(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, photo=[640, 360], far=[.4]); work.approve_list(p, "T", [dict(name=n, desc="d", size=[1, 1, 1], group="G", lines=n.lower()) for n in store.INK]); os.makedirs(p.path("scripts"))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write(CODE)
            with ThreadPoolExecutor(3) as pool: r = dict(zip(store.INK, pool.map(lambda n: work.build(store.Project(d), n), store.INK)))
            for k, v in r.items(): self.assertNotIn("failed", v, v); self.assertEqual(v["printed"], k); self.assertEqual(v["problems"], [], v)
            g = {k: L.glb(os.path.join(p.folder(k, 1), "model.glb")) for k in r}; names = {k: sorted(m["name"] for m in x["materials"]) for k, x in g.items()}
            self.assertEqual(names, {"none": ["Gold", "Red"], "inner": ["Gold", "Ink", "Red"], "all": ["Gold", "Ink", "Outline", "Red"]}); self.assertEqual([len(g[k]["meshes"]) for k in store.INK], [1, 1, 2]); self.assertEqual(sorted(n["name"] for n in g["all"]["nodes"]), ["all", "all_lines"])
            self.assertTrue(r["none"]["tris"] < r["inner"]["tris"] < r["all"]["tris"]); self.assertGreater(r["all"]["outline"], 0); b = p.state()[0]["all"]["clips"][0]; self.assertEqual((b["ink"], b["outline"]), ("all", r["all"]["outline"])); self.assertNotIn("outline", r["inner"]); self.assertEqual(len(L.glb(os.path.join(p.folder("all", 1), "model-1.glb"))["meshes"]), 2)
            p.add("submit", "all"); p.add("checked", "all", ok=True, text="Good"); self.assertIn("without lines", limits.set_lines(p, "none", "all")); self.assertEqual(limits.set_lines(p, "all", "all"), "")


if __name__ == "__main__": unittest.main()
