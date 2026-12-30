"""The shared kit of a project, with the real Blender. Skipped where there is none."""
import os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, shared, store, work
from store import Refused
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
KIT = '''import kit, bpy, mine
WOOD = None
@kit.part("Wood", "boards and beams", show=[{}, {"tone": "dark"}])
def wood(tone="light"): return kit.paint("Wood " + tone, {"light": "#c98f55", "dark": "#6a4020"}[tone])
@kit.part("Leg", "turned leg")
def leg(h=.4): return kit.lathe("Leg", [(.03, 0), (.02, h)], wood("dark"))
'''
RUN = '''import bpy, kit
from parts import wood, leg
def build(a):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, .45)); o = bpy.context.object; o.scale = (.5, .5, .1); o.data.materials.append(%s); leg(.42)
'''
row = lambda n: dict(name=n, desc="d", size=[.5, .5, .5], group="G")


@unittest.skipUnless(EXE, "no Blender")
class Shared(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Café ä "); self.p = p = store.Project(self.tmp.name); work.approve_list(p, "Room", [row(n) for n in ("Stool", "Bench", "Table")]); os.makedirs(p.path("scripts")); os.makedirs(p.path("kit")); os.makedirs(os.path.join(self.tmp.name, "tools")); open(os.path.join(self.tmp.name, "tools", "mine.py"), "w").close()
    def tearDown(self): self.tmp.cleanup()
    def write(self, *f, t):
        with open(self.p.path(*f), "w", encoding="utf-8") as s: s.write(t)

    def test_all(self):
        p = self.p; self.write("scripts", "g.py", t=RUN % "wood()")
        with self.assertRaisesRegex(Refused, "shared kit first"): work.trial(p, "stool")
        self.write("kit", "parts.py", t=KIT)
        with self.assertRaisesRegex(Refused, "mine"): shared.show(p)
        self.assertEqual(shared.link(p, "tools")["folders"], ["tools"]); self.write("guide.md", t="x"); self.assertEqual(shared.link(p, ".asset-review/guide.md")["guides"], [".asset-review/guide.md"])
        r = shared.show(p); self.assertEqual(r["parts"], ["Wood", "Leg"]); self.assertGreater(os.path.getsize(r["look_at"]), 9000); self.assertTrue(os.path.exists(p.path("kit", "wood.webp"))); self.assertEqual(shared.parts(p)[0]["call"], "parts.wood(tone='light')")
        v = [x["v"] for x in shared.parts(p)]; shared.show(p); self.assertEqual([x["v"] for x in shared.parts(p)], v)
        t = work.trial(p, "stool"); self.assertEqual((t["parts"], t["new"], t["problems"]), (["Leg", "Wood"], {}, []))
        self.write("scripts", "g.py", t=RUN % 'kit.paint("Oak", "#aa8855")'); t = work.trial(p, "stool"); self.assertIn("Not from the shared kit: Oak. Use Wood, Leg", t["problems"][0])
        self.write("scripts", "g.py", t=RUN % 'kit.new(kit.paint("Oak", "#aa8855"), "lighter")'); b = work.build(p, "stool"); self.assertEqual((b["problems"], b["new"], b["parts"]), ([], {"Oak": "lighter"}, ["Leg", "Wood"]))
        self.assertEqual(shared.missing(p, p.state()[0]), {}); p.add("submit", "stool"); p.add("checked", "stool", ok=True); work.decide(p, "approve", "stool"); self.assertEqual(shared.missing(p, p.state()[0]), {"stool": ["Oak"]}); self.assertEqual([x["assets"] for x in shared.view(p)], [["Stool"], ["Stool"]])
        self.write("kit", "parts.py", t=KIT.replace("#c98f55", "#55c98f"))
        with self.assertRaisesRegex(Refused, "changed but not checked"): work.trial(p, "bench")
        with self.assertRaisesRegex(Refused, "fixed: Wood"): shared.show(p)
        self.assertEqual(shared.parts(p)[0]["v"], 1); r = shared.show(p, "Wood is green now"); self.assertEqual(r["changed"], ["Wood"]); self.assertEqual(shared.parts(p)[0]["v"], 2)
        import style; self.assertEqual(style.older(p.state()[0]["stool"], style.changes(p)), ["Wood is green now"])
        self.write("kit", "parts.py", t=KIT.replace("#c98f55", "#55c98f") + '\n@kit.part("Oak")\ndef oak(): return kit.paint("Oak", "#aa8855")\n'); shared.show(p); self.assertEqual(shared.missing(p, p.state()[0]), {})
        shared.lesson(p, "Wood", "Grain runs across: turn the boards"); shared.lesson(p, "wood", "Second"); shared.lesson(p, "Export", "Third"); t = "\n".join(shared.text(p)); [self.assertIn(x, t) for x in ("parts.wood(tone='light')", "approved Stool", "guide.md", "tools", "Grain runs", "Third")]; self.assertEqual(t.lower().count("# wood"), 1)
        os.makedirs(p.path("work", "_known"), exist_ok=True); store.write_json(p.path("work", "_known", "index.json"), [{"id": "old", "name": "Old", "size": [9, 9, 9]}, {"id": "near", "name": "Near", "size": [.5, .5, .5]}]); shared.shows(p, "known:old", ["leg"]); p.edit_asset("bench", uses=["Leg"]); import known; r = known.nearest(p, p.state()[0]["bench"], {}); self.assertEqual((r[0]["id"], r[0]["shares"]), ("known:old", ["Leg"]))
        self.write("only.md", t="x"); shared.link(p, ".asset-review/only.md", only=["Wood"]); has = lambda a: "only.md" in "\n".join(shared.text(p, [p.state()[0][a]])); self.assertTrue(has("stool")); self.assertFalse(has("bench"))
        with self.assertRaisesRegex(Refused, "Not in the shared kit: Tin"): shared.shows(p, "known:old", ["Tin"])
        self.write("kit", "parts.py", t='"""Call leg last."""\n' + KIT); self.assertIn("Call leg last.", "\n".join(shared.text(p)))
        p.configure(kit=False); self.assertEqual((shared.paths(p), shared.text(p), shared.view(p)), ([], [], []))


if __name__ == "__main__": unittest.main()
