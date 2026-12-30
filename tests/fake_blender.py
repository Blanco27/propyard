"""Stands in for Blender: same command line, same answers, no 3D. The asset's id decides what happens."""
import json, os, sys, time
if "--version" in sys.argv: print(os.environ.get("FAKE_VERSION", "Blender 5.3.0")); sys.exit()
job = json.load(open(sys.argv[-1], encoding="utf-8")); out = job.get("out")
say = lambda k, **d: print("@@%s@@%s" % (k, json.dumps(d)), flush=True)
PIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "page", "static", "figure.webp")
put = lambda n, b=b"RIFF": open(os.path.join(out, n), "wb").write(b)
task = os.path.basename(next((x for x in sys.argv if x.endswith(".py") and "in_blender" in x), ""))
if task == "read_model.py":  # one of the user's models
    text = open(job["file"], "rb").read()
    if text.startswith(b"no"): say("MODEL", text="Not a model"); sys.exit(1)
    real = text.startswith(b"glTF"); put("model.glb", text if real else b"glTF" + text); [put(n, open(PIC, "rb").read() if real else b"RIFF") for n in ("thumb.webp", "photo.webp")]; time.sleep(float(os.environ.get("FAKE_READ", 0))); say("MODEL", tris=1200 + len(text), size=[1, 2, .5], materials=["Wood"], note="", at=[1, 2, 0], scale=1, loses=["a skeleton"] if b"bones" in text else []); sys.exit()
if task == "own_model.py": [put(n, open(PIC, "rb").read()) for n in ["sheet.png"] + ["photo-%d.webp" % i for i in range(8)]]; put("pieces.json", json.dumps([{"name": "Piece 1", "tris": 1200, "from": [0, 1, 0], "to": [2, 3, .5]}]).encode()); sys.exit()
if task == "export_fbx.py": put(job["name"] + "." + job.get("as", "fbx"), b"FBX" + open(job["models"][0], "rb").read()); put(job["name"] + "_Color.png"); sys.exit()
a = job["asset"]
time.sleep(float(os.environ.get("FAKE_TIME", 0)))
if "broken" in a["id"] and "FIXED" not in open(job["script"], encoding="utf-8").read(): say("WRONG", text="ValueError: legs", log="line 3"); sys.exit(1)
if "silent" in a["id"]: print("Segfault"); sys.exit(11)
open(os.path.join(out, "model.glb"), "wb").write(b"glTF" + a["id"].encode() + os.urandom(4)); open(os.path.join(out, "model.blend"), "wb").write(b"x")
say("BUILD", tris=100, size=a["size"], problems=[], hints=[], baked=False)
if "dark" in a["id"]: sys.exit(1)
for n in ["thumb.webp", "sheet.png"] + ["photo-%d.webp" % i for i in range(8)]: open(os.path.join(out, n), "wb").write(b"RIFF")
say("PHOTOS", count=8)
