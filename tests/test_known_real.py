"""Reading models the user has and comparing with them, with the real Blender. Skipped where there is none."""
import hashlib, os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, known, refs, store, work
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
STATIC = os.path.join(HERE, "..", "page", "static")
MAKE = """import bpy,sys
src,out=sys.argv[-2:]
bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=src)
bpy.ops.export_scene.fbx(filepath=out+"/as fbx.fbx");bpy.ops.wm.obj_export(filepath=out+"/as_obj.obj");bpy.ops.wm.save_as_mainfile(filepath=out+"/as blend.blend")
bpy.ops.wm.obj_export(filepath=out+"/centimetres.obj",global_scale=100)
from mathutils import Matrix
for o in [o for o in bpy.data.objects if o.type=="MESH"]:
    w=o.matrix_world.copy();o.parent=None;o.data.transform(Matrix.Rotation(-1.5707963,4,"X")@w);o.matrix_world=Matrix();o.rotation_mode="XYZ";o.rotation_euler=(1.5707963,0,0);o.keyframe_insert("rotation_euler",frame=1)
bpy.ops.wm.save_as_mainfile(filepath=out+"/turned.blend")
"""


@unittest.skipUnless(EXE, "no Blender here")
class Known(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            m = os.path.join(d, "My models"); os.makedirs(m); s = os.path.join(d, "make.py"); open(s, "w").write(MAKE); chest = os.path.join(STATIC, "example-3.glb"); self.assertEqual(blender.run(EXE, s, [chest, m])[0], 0); shutil.copy(chest, m); open(os.path.join(m, "broken.glb"), "w").write("no")
            h = lambda: {f: hashlib.md5(open(os.path.join(m, f), "rb").read()).hexdigest() for f in sorted(os.listdir(m))}; before = h()
            p = store.Project(d); p.configure(photo=[640, 360], agents=4); out, n = known.read(p, "My models"); self.assertEqual(before, h()); r = {o["name"]: o for o in out}; self.assertEqual(n, 7); self.assertIn("failed", r["broken"])
            for k in ("as fbx", "as obj", "as blend", "centimetres", "example-3", "turned"):
                self.assertNotIn("failed", r[k], r[k])
                for a, b in zip(r[k]["size"], r["example-3"]["size"]): self.assertAlmostEqual(a, b, 1, k)
            self.assertIn("taken as", r["centimetres"]["note"]); self.assertTrue(any(m.startswith("Brass #e8aa3a rough") for m in r["as blend"]["materials"]), r["as blend"]["materials"]); self.assertTrue(os.path.exists(known.folder(p, "all.png")))
            work.approve_list(p, "T", [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]); os.makedirs(p.path("scripts")); shutil.copy(os.path.join(HERE, "scripts", "stool.py"), p.path("scripts", "g.py")); work.build(p, "stool")
            os.makedirs(p.path("refs"), exist_ok=True); shutil.copy(os.path.join(p.folder("stool", 1), "photo-0.webp"), p.path("refs", "a.webp")); refs.add(p, "a.webp", "asset", "stool", "t"); refs.save_brief(p, "a.webp", {"facts": [["Shape", "x"]], "views": ["Front", {"view": "Right", "box": [.2, .2, .5, .6]}]})
            c = work.compare(p, "stool", ["known:example-3", "known:as-obj"]); self.assertTrue(os.path.exists(c["next_to_image"])); self.assertTrue(os.path.exists(c["next_to_models"])); self.assertFalse(os.path.exists(os.path.join(p.folder("stool", 1), "beside-0.webp")))
            if os.environ.get("KEEP"): [shutil.copy(f, os.environ["KEEP"]) for f in (c["next_to_image"], c["next_to_models"], known.folder(p, "all.png"))]

    def test_pictures_in_a_folder_of_their_own(self):
        """As in Unity: the model finds no picture, it lies next door and is named like the material or the model."""
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            for n in ("Models", "Atlas"): os.makedirs(os.path.join(d, "Props", n))
            s = os.path.join(d, "make.py"); open(s, "w").write("""import bpy,sys
out=sys.argv[-1]
for name,mat in (("Game_Oak","M_Oak"),("Game_Env_Pine","Whatever"),("Bare","M_Bare")):
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.mesh.primitive_cube_add();m=bpy.data.materials.new(mat);bpy.context.object.data.materials.append(m);bpy.ops.export_scene.fbx(filepath=out+"/Models/"+name+".fbx")
for n in ("T_Oak_BaseColor","T_Oak_Normal","Game_Pine_Albedo","T_Bare_Normal"):
    i=bpy.data.images.new(n,8,8);i.generated_color=(.8,.1,.1,1);i.filepath_raw=out+"/Atlas/"+n+".png";i.file_format="PNG";i.save()
"""); self.assertEqual(blender.run(EXE, s, [os.path.join(d, "Props")])[0], 0)
            p = store.Project(d); p.configure(photo=[640, 360]); r = {o["name"]: o for o in known.read(p, "Props/Models")[0]}; self.assertEqual([r[k]["bare"] for k in ("Game Oak", "Bare")], [False, True], r); self.assertTrue(r["Game Env Pine"]["bare"])
            self.assertEqual(known.pictures([os.path.join(d, "x.fbx")], os.path.join(d, "Props")).keys(), {d}); self.assertEqual(list(known.pictures([os.path.join(d, "Props", "Models", "a.fbx")], os.path.join(d, "Props", "Models")).values()), [{}])

    def test_more_than_fit(self):
        """A large folder: some are read, all are known by name, and further ones are read when they are needed, also by several agents at once."""
        from concurrent.futures import ThreadPoolExecutor
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            m = os.path.join(d, "models"); os.makedirs(m)
            for n in ("Oak table", "Oak chair", "Iron lamp", "Barrel", "Crate"): shutil.copy(os.path.join(STATIC, "example-1.glb"), os.path.join(m, n + ".glb"))
            p = store.Project(d); p.configure(photo=[640, 360])
            with mock.patch.object(known, "MOST", 2): out, n = known.read(p, ["models/Iron lamp.glb", "models"])
            self.assertEqual((len(out), n, out[0]["id"]), (2, 5, "iron-lamp")); self.assertEqual(len(known.names(p)), 5)
            self.assertEqual({x["id"] for x in known.search(p, ["OAK"])}, {"oak-table", "oak-chair"}); self.assertTrue(known.search(p, ["lamp"])[0]["read"])
            left = [x["id"] for x in known.names(p) if x["id"] not in {i["id"] for i in known.index(p)}]
            with ThreadPoolExecutor(3) as pool: list(pool.map(lambda i: known.more(p, ["known:" + i]), left))
            self.assertEqual(len(known.index(p)), 5); self.assertTrue(all("tris" in i for i in known.index(p)))
            with self.assertRaisesRegex(store.Refused, "no model called sofa"): known.more(p, ["sofa"])



if __name__ == "__main__": unittest.main()
