"""The helpers for build scripts, with the real Blender. Skipped where there is none."""
import json, os, struct, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, store, work
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
CODE = '''import bpy, kit
def build(a):
    x, y = (kit.cel("Same", c, "#111111") for c in ("#ff0000", "#00ff00")); assert x != y and kit.cel("Same", "#ff0000", "#111111") == x and kit.cel("Same", "#0000ff", "#111111") not in (x, y)
    me = bpy.data.meshes.new("Bare"); me.from_pydata([(0, 0, 0), (.1, 0, 0), (0, .1, 0)], [], [(0, 1, 2)]); bare = bpy.data.objects.new("Bare", me); me.materials.append(kit.paint("Red", "#992020")); assert not me.uv_layers and kit.recolor([bare], "#992020", "#203399") == 1; bpy.data.objects.remove(bare)
    h = kit.limb("Horn", [(.2, 0, 0), (.2, 0, .1)], [.02, .01], kit.paint("Horn", "#ffffff"), 12, blunt=True); zs = [v.co.z for v in h.data.vertices]; assert .105 < max(zs) < .111 and -.021 < min(zs) < -.015, (min(zs), max(zs)); bpy.data.objects.remove(h)
    import math; q = kit.limb("Hoop", [(.05 * math.cos(t * .5236), 0, .1 + .05 * math.sin(t * .5236)) for t in range(12)], .005, kit.paint("Hoop", "#ffffff"), 8, close=True); assert len(q.data.polygons) == 96 and all(len(p.vertices) == 4 for p in q.data.polygons); zs = [v.co.z for v in q.data.vertices]; assert abs(max(zs) - .155) < .001, max(zs); bpy.data.objects.remove(q)
    g = kit.lathe("Bottle", [(.06, 0), (.1, .1), (.04, .2), (.04, .27)]); kit.glass(g, line=.004); kit.lathe("Potion", [(.05, .01), (.09, .1), (.08, .12)], kit.paint("Potion", "#a02fd0", glow=.5)); c = kit.lathe("Cork", [(.03, .24), (.045, .3)], kit.cel("Cork", "#c98a4e", "#9a5f33")); kit.outline(c)
    b = kit.fuse("Body", [kit.ball("s", (0, 0, .06), .02, stretch=(1, 1, 2)), kit.ball("a", (0, 0, .05), .04), kit.limb("t", [(0, 0, .05), (.05, 0, .05)], [.03, .01])], kit.cel("Clay", "#909090", "#606060", marks=[("#8040a0", (0, -.03, .06), .02)]), voxel=.006, tris=800); at, n = kit.touch(b, (0, -.2, .05), (0, 1, 0)); assert n.y < -.5 and at.y < 0, (at, n); l = kit.draw(b, [(-.02, -.05, .05), (.02, -.05, .06)], .004, kit.paint("Ink", "#101010")); assert max(v.co.y for v in l.data.vertices) < 0
'''


@unittest.skipUnless(EXE, "no Blender here")
class Kit(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory() as d:
            p = store.Project(d); p.configure(lines="all", photo=[640, 360]); work.approve_list(p, "T", [dict(name="Flask", desc="d", size=[.2, .2, .3], group="G")]); os.makedirs(p.path("scripts")); open(p.path("scripts", "g.py"), "w").write(CODE)
            t = work.trial(p, "flask"); self.assertTrue(os.path.getsize(t["look_at"]) > 20000, t); self.assertNotIn("no_picture", t); self.assertIn("Body", t["heaviest"])
            r = work.build(p, "flask"); self.assertEqual(r.get("problems"), [], r); b = open(os.path.join(p.folder("flask", 1), "model.glb"), "rb").read(); g = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]]); m = {x["name"]: x for x in g["materials"]}
            self.assertFalse(m["Outline"].get("doubleSided")); self.assertFalse(m["Glass wall #bfe6ee"].get("doubleSided")); self.assertEqual(m["Glass #bfe6ee"]["alphaMode"], "BLEND"); self.assertIn("baseColorTexture", m["Cork"]["pbrMetallicRoughness"])


if __name__ == "__main__": unittest.main()
