"""Changing a model the user had before, with the real Blender: it keeps its place and its paint, also in an FBX. Skipped where there is none."""
import hashlib, json, os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, known, own, store, work
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None
MAKE = """import bpy,sys
src,out=sys.argv[-2:]
bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=src);M=[o for o in bpy.data.objects if o.type=="MESH"]
for o in M: w=o.matrix_world.copy();o.parent=None;o.matrix_world=w;o.location.x+=3;o.location.z+=.5
bpy.ops.object.select_all(action="DESELECT")
for o in M: o.select_set(True)
bpy.context.view_layer.objects.active=M[0]
if len(M)>1: bpy.ops.object.join()
o=bpy.context.object;bpy.ops.object.transform_apply();o.name=o.data.name="SM_Chest_LOD0";img=bpy.data.images.new("Paint",64,64);img.pixels=[.6,.1,.1,1]*4096;img.pack();m=bpy.data.materials.new("Painted");m.use_nodes=True;t=m.node_tree;s=next(n for n in t.nodes if n.type=="BSDF_PRINCIPLED");x=t.nodes.new("ShaderNodeTexImage");x.image=img;t.links.new(x.outputs[0],s.inputs["Base Color"]);o.data.materials.clear();o.data.materials.append(m)
for f in o.data.polygons: f.material_index=0
if not o.data.uv_layers: o.data.uv_layers.new()
bpy.ops.export_scene.gltf(filepath=out+"/Chest.glb",export_format="GLB",use_selection=True)
far=o.copy();far.data=o.data.copy();far.name="SM_Chest_LOD1";far.location.y+=5;hit=o.copy();hit.data=o.data.copy();hit.name="UCX_Chest";hit.location.y-=5
for q in (far,hit): bpy.context.scene.collection.objects.link(q)
bpy.ops.object.armature_add();bpy.ops.export_scene.fbx(filepath=out+"/Rigged.fbx",path_mode="COPY",embed_textures=True)
"""
PLAIN = "import kit\ndef build(a):\n    P=kit.original()\n    assert P[0].name=='Piece 1' and len(P)>3\n    P[-1].location.z=0\n    print('red', kit.recolor(P,'#991a1a','#1a3399'))\n    kit.mesh('Box',[(3,0,2),(3.1,0,2),(3.1,.1,2),(3,.1,2),(3,0,2.1),(3.1,0,2.1),(3.1,.1,2.1),(3,.1,2.1)],[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],kit.cel('Wax','#efe2c0','#c9b48a',spots=[('#a8925f',30,.3)]))\n"
LOOK = """import bpy,sys,json
f=sys.argv[-1];bpy.ops.wm.read_factory_settings(use_empty=True);(bpy.ops.import_scene.fbx if f.lower().endswith("fbx") else bpy.ops.import_scene.gltf)(filepath=f);bpy.context.view_layer.update()
M=[o for o in bpy.data.objects if o.type=="MESH"];P=[o.matrix_world@v.co for o in M for v in o.data.vertices];I=[i for i in bpy.data.images if i.size[0]];c=[tuple(round(x,2) for x in i.pixels[:3]) for i in I]
print("@@LOOK@@"+json.dumps(dict(names=[o.name for o in M],lo=[min(p[i] for p in P) for i in range(3)],hi=[max(p[i] for p in P) for i in range(3)],images=len(I),first=c,uv=[l.name for o in M for l in o.data.uv_layers])))
"""


@unittest.skipUnless(EXE, "no Blender here")
class Own(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            m = os.path.join(d, "Models"); os.makedirs(m); scripts = {n: os.path.join(d, n + ".py") for n in ("make", "look")}; open(scripts["make"], "w").write(MAKE); open(scripts["look"], "w").write(LOOK)
            code, out = blender.run(EXE, scripts["make"], [os.path.join(HERE, "..", "page", "static", "example-3.glb"), m]); self.assertEqual(code, 0, "\n".join(out[-8:]))

            def look(f):
                got = []; blender.run(EXE, scripts["look"], [f], on_line=lambda t: got.append(json.loads(t[8:])) if t.startswith("@@LOOK@@") else None); return got[0]
            near = lambda a, b: [self.assertAlmostEqual(x, y, 2) for x, y in zip(a["lo"] + a["hi"], b["lo"] + b["hi"])]
            p = store.Project(d); p.configure(photo=[640, 360], agents=1, kit=False, fit=False, format="glb"); work.approve_list(p, "T", [dict(name="Stool", desc="d", size=[.5, .4, .6], group="Hall")]); known.read(p, "Models"); r = {i["id"]: i for i in known.index(p)}
            self.assertEqual(r["chest"]["loses"], []); self.assertEqual(r["rigged"]["loses"], ["a skeleton", "simpler versions", "collision shapes"]); self.assertLess(max(r["rigged"]["size"]), 2, "only the near version was read"); self.assertAlmostEqual(r["chest"]["at"][0], 3, 1)
            os.makedirs(p.path("scripts"))
            for kid, name in (("chest", "Chest.glb"), ("rigged", "Rigged.fbx")):
                f = os.path.join(m, name); before = hashlib.md5(open(f, "rb").read()).hexdigest(); a = own.adopt(p, kid, "Blue"); work.decide(p, "change", a, text="Blue"); open(p.path("scripts", a + ".py"), "w").write(PLAIN); own.shots(p, a); b = work.build(p, a); self.assertNotIn("failed", b, b); self.assertIn("red", b["printed"]); self.assertTrue(b["baked"]); self.assertTrue(any("was" in h for h in b["hints"]), b["hints"]); self.assertEqual([x for x in b["problems"] if "instead of" in x], [])
                p.add("submit", a); p.add("checked", a, ok=True); work.decide(p, "approve", a); v2 = look(os.path.join(p.folder(a, 2), "model.glb")); self.assertEqual(hashlib.md5(open(f, "rb").read()).hexdigest(), before); own.replace(p, a); now = look(f); near(now, v2)
                self.assertGreater(now["lo"][0], 2, "stays away from the middle, as in the file"); self.assertGreater(now["lo"][2], .4); self.assertEqual(now["images"], 2, now); self.assertTrue(any(c[2] > c[0] for c in now["first"]), now["first"]); self.assertEqual(len(now["uv"]), len(now["names"]), "one place in the picture for old and new parts")
                self.assertTrue(now["names"][0].startswith("SM_Chest_LOD0" if name == "Chest.glb" else "Rigged"), now["names"]); own.put_back(p, a); self.assertEqual(hashlib.md5(open(f, "rb").read()).hexdigest(), before); self.assertEqual(sorted(os.listdir(m)), ["Chest.glb", "Rigged.fbx"])
            if os.environ.get("KEEP"): [shutil.copy(os.path.join(p.folder(a, 2), "sheet.png"), os.path.join(os.environ["KEEP"], a + ".png")) for a in ("chest", "rigged")]

    def test_plain_colours_and_the_original_beside(self):
        """Materials without a picture: each piece knows its own, one is painted anew and the others stay."""
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            os.makedirs(os.path.join(d, "Models")); s = os.path.join(d, "make.py"); open(s, "w").write("""import bpy,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
for i,(n,c) in enumerate((("Rubber",(.05,.06,.08,1)),("Wood",(.6,.25,.05,1)),("Tar",(.05,.06,.08,1)))):
    bpy.ops.mesh.primitive_cube_add(size=.5,location=(i,0,.25));m=bpy.data.materials.new(n);m.use_nodes=True;next(x for x in m.node_tree.nodes if x.type=="BSDF_PRINCIPLED").inputs["Base Color"].default_value=c;bpy.context.object.data.materials.append(m)
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.join();bpy.ops.export_scene.gltf(filepath=sys.argv[-1]+"/Cart.glb",export_format="GLB")
"""); self.assertEqual(blender.run(EXE, s, [os.path.join(d, "Models")])[0], 0)
            p = store.Project(d); p.configure(photo=[640, 360], agents=1, kit=False, fit=False); work.approve_list(p, "T", [dict(name="Stool", desc="d", size=[.5, .4, .6], group="Hall")]); known.read(p, "Models"); a = own.adopt(p, "cart", "Blue"); work.decide(p, "change", a, text="Blue"); own.shots(p, a)
            rows = json.load(open(os.path.join(p.folder(a, 1), "pieces.json"))); self.assertEqual(sorted(r["materials"][0].split(" ")[0] for r in rows), ["Rubber", "Tar", "Wood"]); self.assertTrue(all(len(r["materials"]) == 1 for r in rows)); os.makedirs(p.path("scripts"))
            open(p.path("scripts", a + ".py"), "w").write("import kit\ndef build(a):\n    P=[o for o in kit.original() if o.data.materials[0].name.startswith('Rubber')]\n    print(kit.recolor(P,'#3f444f','#1b2a52'))\n    print('x'*4000)\n")
            b = work.build(p, a); self.assertNotIn("failed", b, b); self.assertTrue(b["printed"].startswith("(the beginning")); m = {x.split(" ")[0]: x for x in p.state()[0][a]["clips"][-1]["materials"]}; self.assertIn("#1b2a5", m["Rubber"]); self.assertNotIn("#1b2a5", m["Tar"]); self.assertEqual(len(m), 3)
            c = work.compare(p, a); self.assertEqual(c["from_left"], [a, "the original"]); self.assertIn("From the front", c["rows"]); self.assertTrue(os.path.exists(c["next_to_models"])); os.environ.get("KEEP") and shutil.copy(c["next_to_models"], os.environ["KEEP"])
            with self.assertRaisesRegex(store.Refused, "Write known:cart"): work.compare(p, a, ["cart"])


if __name__ == "__main__": unittest.main()
