"""With the real Blender. Skipped where there is none."""
import json, os, struct, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, store, work
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None


def glb(path):
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; return json.loads(b[20:20 + n])


@unittest.skipUnless(EXE, "no Blender here")
class Real(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(photo=[640, 360], kit=False); names = ["Stool", "Wrong size", "Pattern", "Crash", "Nothing"]; work.approve_list(p, "T", [dict(name=n, desc="d", size=[.5, .4, .6], group="G") for n in names]); os.makedirs(p.path("scripts"))
            with open(os.path.join(HERE, "scripts", "stool.py")) as a, open(p.path("scripts", "g.py"), "w") as b: b.write(a.read())
            with ThreadPoolExecutor(3) as pool: r = dict(zip(names, pool.map(lambda n: work.build(store.Project(d), store.slug(n)), names)))
            self.assertEqual(r["Stool"]["problems"], []); self.assertEqual(r["Stool"]["count"], 8); g = glb(os.path.join(p.folder("stool", 1), "model.glb")); acc = [g["accessors"][q["attributes"]["POSITION"]] for m in g["meshes"] for q in m["primitives"]]
            lo = [min(a["min"][i] for a in acc) for i in range(3)]; hi = [max(a["max"][i] for a in acc) for i in range(3)]
            for have, want in zip(lo + hi, [-.25, 0, -.2, .25, .6, .2]): self.assertAlmostEqual(have, want, 2)
            self.assertIn("1.20 m instead of 0.60", r["Wrong size"]["problems"][0]); self.assertTrue(r["Pattern"]["baked"]); self.assertEqual(len(glb(os.path.join(p.folder("pattern", 1), "model.glb"))["images"]), 1); self.assertIn("legs are missing", r["Crash"]["failed"]); self.assertIn("line 25", r["Crash"]["log"]); self.assertIn("no objects", r["Nothing"]["failed"])
            f = os.listdir(p.folder("stool", 1)); self.assertEqual(sorted(f), sorted(["check.json", "model.blend", "model.glb", "sheet.png", "thumb.webp", *["photo-%d.webp" % i for i in range(8)]]))


if __name__ == "__main__": unittest.main()
