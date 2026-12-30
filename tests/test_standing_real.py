"""Does the model stand on the floor? With the real Blender. Skipped where there is none."""
import os, subprocess, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender
try: EXE = blender.find()[0]
except blender.NoBlender: EXE = None

SCRIPT = r'''
import sys, bpy
sys.path.insert(0, sys.argv[-1])
import run_build as rb
def box(at, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at); o = bpy.context.object; o.scale = size; bpy.context.view_layer.update(); return o
def tip(at):
    bpy.ops.mesh.primitive_cone_add(radius1=0, radius2=.05, depth=.1, location=at); bpy.context.view_layer.update(); return bpy.context.object
table = [box((0, 0, .95), (1, 1, .1)), box((.4, .4, .46), (.1, .1, .92)), box((-.4, -.4, .46), (.1, .1, .92))]
say = lambda name, o: print("CASE", name, rb.standing(o))
say("stands", table)
say("hovers", table + [box((2, 0, 0), (.1, .1, .1))])
say("tip", table + [tip((.4, .4, -.02))])
say("beside", table + [box((2, 0, .05), (.1, .1, .1))])
'''


@unittest.skipUnless(EXE, "no Blender here")
class Standing(unittest.TestCase):
    def test_hints(self):
        r = subprocess.run([EXE, "-b", "--factory-startup", "--python-expr", SCRIPT, "--", os.path.join(HERE, "..", "core", "in_blender")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        got = {x.split(" ", 2)[1]: x.split(" ", 2)[2] for x in r.stdout.splitlines() if x.startswith("CASE")}
        self.assertEqual(got.get("stands"), "[]", r.stdout[-800:]); self.assertEqual(got["beside"], "[]"); self.assertIn("hovers 50 mm", got["hovers"]); self.assertIn("small tip", got["tip"])


if __name__ == "__main__": unittest.main()
