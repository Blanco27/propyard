"""Finished models as FBX, with the real Blender. Skipped where there is none."""
import os, tempfile, unittest
import test_levels_real as L
import blender, store, work
CODE = '''import bpy, kit
def build(a):
    n = bpy.data.materials.new("Rust"); n.use_nodes = True; t = n.node_tree; s = next(x for x in t.nodes if x.type == "BSDF_PRINCIPLED"); t.links.new(t.nodes.new("ShaderNodeTexNoise").outputs["Color"], s.inputs["Base Color"])
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, .5)); o = bpy.context.object; o.data.materials.append(n)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.2, location=(0, -.55, .5)); q = bpy.context.object; q.data.materials.append(kit.paint("Red", "#c04030")); kit.outline(o, .01)
'''
READ = '''import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.fbx(filepath=sys.argv[-1])
for o in sorted(bpy.data.objects, key=lambda o: o.name):
    P = [o.matrix_world @ v.co for v in o.data.vertices]; print("@@", o.name, *["%.2f" % f(getattr(p, k) for p in P) for k in "xyz" for f in (min, max)], sum(len(p.vertices) - 2 for p in o.data.polygons), "front+y" if max(abs(p.x) for p in P if p.y > max(q.y for q in P) - .05) < .3 else "front-y", *sorted({os.path.basename(n.image.filepath) for m in o.data.materials for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image} if (os := __import__("os")) else []))
'''


@unittest.skipUnless(L.EXE, "no Blender")
class Fbx(unittest.TestCase):
    def test_approve_switch_and_undo(self):
        with tempfile.TemporaryDirectory(prefix="Café ä ") as d:
            p = store.Project(d); p.configure(kit=False, fit=False, photo=[640, 360], texture=512, far=[.5], lines="all", format="both"); work.approve_list(p, "T", [dict(name="Box", desc="d", size=[1, 1.26, 1], group="G")]); os.makedirs(p.path("scripts"))
            with open(p.path("scripts", "g.py"), "w", encoding="utf-8") as f: f.write(CODE)
            r = work.build(p, "box"); self.assertNotIn("failed", r, r); p.add("submit", "box"); p.add("checked", "box", ok=True, text="Good"); A = os.path.join(d, "assets"); os.makedirs(A); open(os.path.join(A, "box.fbx"), "w").write("mine")
            work.decide(p, "approve", "box"); self.assertEqual(work.no_fbx(p), [("t", "box")]); files = work.to_fbx(p, "box"); self.assertEqual(work.no_fbx(p), []); self.assertEqual(open(os.path.join(A, "box.fbx")).read(), "mine")
            self.assertIn("assets/box-2.fbx", files); raw = open(os.path.join(A, "box-2.fbx"), "rb").read(); self.assertNotIn(os.path.basename(d).encode(), raw); self.assertNotIn(b"asset-review", raw); self.assertEqual(sum(f.endswith(".png") for f in files), 1, files); self.assertTrue(os.path.exists(os.path.join(A, "box.glb")))
            s = os.path.join(d, "r.py"); open(s, "w").write(READ); _, lines = blender.run(L.EXE, s, [os.path.join(A, "box-2.fbx")], timeout=100); got = [l.split()[1:] for l in lines if l.startswith("@@")]
            self.assertEqual([g[0] for g in got], ["box-2_LOD0", "box-2_LOD1"], lines[-5:]); x0, x1, y0, y1, z0, z1 = map(float, got[0][1:7]); self.assertEqual(got[0][8], "front-y"); self.assertAlmostEqual(z0, 0, delta=.02); self.assertAlmostEqual(z1, 1, delta=.03); self.assertGreater(int(got[0][7]), int(got[1][7])); self.assertTrue(any(w.endswith(".png") for w in got[0][9:]), got[0])
            self.assertTrue(os.path.exists(os.path.join(A, os.path.basename(got[0][-1]))), got[0]); work.decide(p, "undo", "box"); self.assertEqual(sorted(os.listdir(A)), ["box.fbx"])
            p.configure(format="fbx"); work.decide(p, "approve", "box"); work.to_fbx(work.in_list(p, "t"), "box"); self.assertFalse(os.path.exists(os.path.join(A, "box.glb"))); self.assertTrue(p.state()[0]["box"]["approved"]["file"].endswith("box-2.fbx"))


if __name__ == "__main__": unittest.main()
