import json, os, subprocess, sys, tempfile, threading, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import blender, store, work
from store import Project, Refused
from unittest import mock
FAKE = os.path.join(HERE, "fake_blender.py"); CLI = os.path.join(HERE, "..", "core", "propyard.py")
row = lambda n, g="Furniture": dict(name=n, desc="d", size=[1, 1, 1], group=g)


class Base(unittest.TestCase):
    names = ("Chair", "Broken", "Silent", "Dark")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Café ä "); self.p = Project(self.tmp.name); self.p.configure(blender=FAKE, kit=False); work.approve_list(self.p, "Room", [row(n) for n in self.names])
        os.makedirs(self.p.path("scripts")); self.script("def build(asset): pass")

    def tearDown(self): self.tmp.cleanup()
    def script(self, t):
        with open(self.p.path("scripts", "furniture.py"), "w") as f: f.write(t)
    def st(self, a="chair"): return self.p.state()[0][a]
    def ready(self, a="chair"): work.build(self.p, a); self.p.add("submit", a); self.p.add("checked", a, ok=True)
    def cli(self, *a): return subprocess.run([sys.executable, CLI, "--root", self.tmp.name, *a], capture_output=True, text=True, encoding="utf-8", timeout=60)


class Build(Base):
    def test_restart_forgets_the_lead(self):
        work.build(self.p, "chair"); self.p.add("submit", "chair"); self.p.add("checked", "chair", ok=False, text="Finer legs"); work.build(self.p, "chair"); self.p.add("submit", "chair"); self.p.add("checked", "chair", ok=True); work.decide(self.p, "change", "chair", text="Darker wood")
        self.assertIn("Finer legs", self.cli("brief", "Furniture").stdout); work.decide(self.p, "restart", "chair", text="Start again"); b = self.cli("brief", "Furniture").stdout
        self.assertNotIn("Finer legs", b); self.assertIn("Darker wood", b); self.assertIn("Start again", b); self.assertEqual(json.loads(self.cli("plan").stdout)["build_from_scratch"], {"Furniture": ["chair"]})

    def test_good(self):
        r = work.build(self.p, "chair", "first shape"); self.assertEqual((r["build"], r["builds_left"], r["tris"]), (1, 2, 100)); b = store.built(self.st())[0]; self.assertEqual((b["note"], b["photos"]), ("first shape", 8)); self.assertTrue(os.path.exists(r["look_at"]))
        self.assertEqual(sorted(os.listdir(self.p.folder("chair", 1)))[:2], ["check.json", "model.blend"])

    def test_limit_per_round(self):
        for _ in range(3): work.build(self.p, "chair")
        with self.assertRaisesRegex(Refused, "limit"): work.build(self.p, "chair")
        self.p.add("submit", "chair"); self.p.add("checked", "chair", ok=True, text="open"); work.decide(self.p, "change", "chair", text="x"); self.assertEqual(work.build(self.p, "chair")["build"], 4)

    def test_failures(self):
        for i in (1, 2, 3): r = work.build(self.p, "broken"); self.assertEqual((r["failed"], r["tries"], r["stopped"]), ("ValueError: legs", i, i == 3))
        self.assertEqual(self.st("broken")["status"], "failed"); self.assertEqual(os.listdir(self.p.folder("broken")), [])
        self.script("# FIXED"); work.decide(self.p, "retry", "broken", text="simpler"); self.assertEqual(work.build(self.p, "broken")["build"], 1)
        r = work.build(self.p, "silent"); self.assertIn("without a reason", r["failed"]); self.assertIn("Segfault", r["log"])

    def test_photos_fail_model_stays(self):
        r = work.build(self.p, "dark"); self.assertIn("photos_failed", r); self.assertEqual(len(store.built(self.st("dark"))), 1)

    def test_try_leaves_no_trace(self):
        r = work.trial(self.p, "chair"); self.assertEqual((r["problems"], r["size_wanted"]), ([], [1.0, 1.0, 1.0])); self.assertEqual(self.st()["status"], "planned"); self.assertEqual([f for f in os.listdir(self.p.path("work")) if f.startswith("try")], []); self.assertIn("legs", work.trial(self.p, "broken")["failed"]); self.assertEqual(self.cli("try", "chair").returncode, 0)

    def test_try_shows_while_shaping(self):
        work.begin(self.p, "chair"); work.trial(self.p, "chair"); a = self.st(); self.assertEqual((a["step"], a["status"]), ("write", "building")); e = self.p.state()[1]; self.assertEqual([x["step"] for x in e if x["type"] == "step"], ["test", "write"]); self.assertEqual(a["since"], next(x["t"] for x in e if x["type"] == "start")); store.typical(e); work.build(self.p, "chair"); store.typical(self.p.state()[1])

    def test_no_way_back_when_builds_are_used_up(self):
        p = self.p; p.configure(max=2); work.build(p, "chair"); p.add("submit", "chair"); self.assertEqual(self.cli("check", "chair", "back", "x").returncode, 0); work.build(p, "chair"); p.add("submit", "chair")
        r = self.cli("check", "chair", "back", "x"); self.assertNotEqual(r.returncode, 0); self.assertIn("all 2 builds", r.stdout + r.stderr); self.assertEqual(self.st()["status"], "checking"); self.assertEqual(self.cli("check", "chair", "ok", "open").returncode, 0); self.assertEqual(self.st()["open"], "open")

    def test_open_points(self):
        p = self.p; work.build(p, "chair"); p.add("submit", "chair"); self.assertNotEqual(self.cli("check", "chair", "back", "x", "--open", "a").returncode, 0); self.assertEqual(self.cli("check", "chair", "ok", "Good shape", "--open", "Legs thin", " ", "Seat flat").returncode, 0); s = self.st(); self.assertEqual((s["open"], s["points"]), ("Good shape", ["Legs thin", "Seat flat"]))
        self.assertFalse(s["done"]); self.assertNotEqual(self.cli("check", "chair", "ok", "x", "--open", "a", "b", "c", "d").returncode, 0); self.cli("check", "chair", "ok", "Lovely"); s = self.st(); self.assertEqual((s["done"], s["open"], [c["open"] for c in s["clips"] if c["type"] == "check"]), (True, "Lovely", [""])); self.cli("check", "chair", "ok", "Good", "--open", "Legs thin")
        work.decide(p, "change", "chair", text="Fix what is still open:\n- Legs thin"); s = self.st(); self.assertEqual((s["status"], s["points"], s["open"]), ("changes", [], "")); self.assertIn("still open:\n    - Legs thin", self.cli("brief", "Furniture").stdout)

    def test_verdict_can_be_reworded(self):
        p = self.p; self.ready(); n = len(self.st()["clips"]); p.add("checked", "chair", ok=True, text="Better words", points=["Legs thin"]); s = self.st(); self.assertEqual((s["status"], s["open"], s["points"], len(s["clips"])), ("review", "Better words", ["Legs thin"], n))
        with self.assertRaises(Refused): p.add("checked", "chair", ok=False, text="x")
        work.decide(p, "approve", "chair")
        with self.assertRaises(Refused): p.add("checked", "chair", ok=True)

    def test_no_script(self):
        os.remove(self.p.path("scripts", "furniture.py"))
        with self.assertRaisesRegex(Refused, "furniture.py"): work.build(self.p, "chair")
        self.assertEqual(self.st()["status"], "planned")


class Finder(unittest.TestCase):
    def test_versions(self):
        blender._versions.clear(); self.assertEqual(blender.find(FAKE)[1], (5, 3, 0)); blender._versions.clear(); os.environ["FAKE_VERSION"] = "Blender 4.5.1"
        try:
            with self.assertRaisesRegex(blender.NoBlender, "4.5 is too old"): blender.find(FAKE)
        finally: del os.environ["FAKE_VERSION"]; blender._versions.clear()
        with self.assertRaisesRegex(blender.NoBlender, "doesn't start"): blender.find("/nowhere/blender")

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "slow.py"); open(f, "w").write("import time;print('hi',flush=True);time.sleep(30)"); t = time.time(); code, lines = blender.run(f, "x", timeout=1); self.assertIsNone(code); self.assertEqual(lines, ["hi"]); self.assertLess(time.time() - t, 6)

    def test_slots(self):
        with tempfile.TemporaryDirectory() as d:
            now, most, m = [0], [0], threading.Lock()
            def go():
                with blender.slot(d, 2):
                    with m: now[0] += 1; most[0] = max(most[0], now[0])
                    time.sleep(.2)
                    with m: now[0] -= 1
            T = [threading.Thread(target=go) for _ in range(6)]; [t.start() for t in T]; [t.join() for t in T]; self.assertEqual(most[0], 2); self.assertEqual(os.listdir(d), [])


class Delivery(Base):
    def test_approve_and_undo(self):
        self.ready(); work.decide(self.p, "approve", "chair", build=1); f = work.target(self.p, "chair"); self.assertTrue(os.path.exists(f)); self.assertEqual(self.p.list()["assets"][0]["approved"]["file"], "assets/chair.glb")
        work.decide(self.p, "undo", "chair"); self.assertFalse(os.path.exists(f)); self.assertNotIn("approved", self.p.list()["assets"][0])

    def test_no_approval_without_its_file(self):
        p = self.p; block = os.path.join(p.root, "taken"); open(block, "w").close(); self.ready()
        for fmt in ("glb", "both", "fbx"):
            p.configure(format=fmt, target="taken")
            with self.assertRaisesRegex(Refused, "isn't approved yet"): work.decide(p, "approve", "chair", build=1)
            self.assertEqual(self.st()["status"], "review"); self.assertNotIn("approved", p.list()["assets"][0])
        p.configure(format="glb", target="assets"); work.decide(p, "approve", "chair", build=1); self.assertEqual((self.st()["status"], self.there()), ("approved", ["chair.glb"]))

    def test_file_in_use_keeps_the_old_approval_note(self):
        p = self.p; self.again("glb"); old = self.st()["approved"]; work.decide(p, "change", "chair", text="x"); self.ready()
        with mock.patch.object(work.shutil, "copyfile", side_effect=PermissionError(13, "Permission denied")), self.assertRaisesRegex(Refused, "Permission denied"): work.decide(p, "approve", "chair")
        self.assertEqual((self.st()["status"], self.st()["approved"]), ("review", old)); work.decide(p, "approve", "chair"); self.assertEqual(self.there(), ["chair.glb"]); self.assertTrue(self.is_newest("chair.glb"))

    def test_one_file_in_use_keeps_them_all(self):
        p, real = self.p, open; p.configure(format="glb")
        def ready():
            if self.st()["status"] == "approved": work.decide(p, "change", "chair", text="x")
            work.build(p, "chair"); n = store.built(self.st())[-1]["n"]
            with real(os.path.join(p.folder("chair", n), "model-1.glb"), "wb") as f: f.write(b"far %d" % n)
            p.add("submit", "chair"); p.add("checked", "chair", ok=True)
        def locked(f, mode="r", *a, **k):
            if mode == "r+b" and str(f).endswith("_LOD1.glb"): raise PermissionError(13, "Permission denied", f)
            return real(f, mode, *a, **k)
        ready(); work.decide(p, "approve", "chair"); self.assertEqual(self.there(), ["chair.glb", "chair_LOD1.glb"]); work.decide(p, "change", "chair", text="x"); ready(); glb = os.path.join(p.root, "assets", "chair.glb"); old = real(glb, "rb").read()
        with mock.patch.object(work, "open", locked, create=True), self.assertRaisesRegex(Refused, "isn't approved yet"): work.decide(p, "approve", "chair")
        self.assertEqual(real(glb, "rb").read(), old); work.decide(p, "change", "chair", text="y"); ready(); work.decide(p, "approve", "chair"); self.assertEqual(self.there(), ["chair.glb", "chair_LOD1.glb"]); self.assertTrue(self.is_newest("chair.glb"))

    def test_refused_approval_delivers_nothing(self):
        self.ready(); self.assertRaises(Refused, work.decide, self.p, "approve", "chair", build=7); self.assertRaises(Refused, work.decide, self.p, "approve", "dark"); self.assertFalse(os.path.exists(os.path.join(self.p.root, "assets")))

    def test_never_overwrites_foreign_file(self):
        f = work.target(self.p, "chair"); os.makedirs(os.path.dirname(f)); open(f, "w").write("mine"); self.ready(); work.decide(self.p, "approve", "chair"); self.assertEqual(open(f).read(), "mine"); self.assertTrue(os.path.exists(f[:-4] + "-2.glb"))

    def test_undo_keeps_edited_file(self):
        self.ready(); work.decide(self.p, "approve", "chair"); f = work.target(self.p, "chair"); open(f, "a").write("edited"); work.decide(self.p, "undo", "chair"); self.assertTrue(os.path.exists(f))

    def again(self, fmt=None, fbx=True):
        """One more round until the model is approved. Returns what lies in the folder."""
        p = self.p; p.configure(**({"format": fmt} if fmt else {}))
        if self.st()["status"] == "approved": work.decide(p, "change", "chair", text="x")
        self.ready(); work.decide(p, "approve", "chair")
        if fbx and p.config()["format"] != "glb": work.to_fbx(p, "chair")
        return self.there()

    def there(self): return sorted(os.listdir(os.path.join(self.p.root, "assets")))
    def is_newest(self, f): n = store.built(self.st())[-1]["n"]; return open(os.path.join(self.p.root, "assets", f), "rb").read().endswith(open(os.path.join(self.p.folder("chair", n), "model.glb"), "rb").read())

    def test_new_fbx_takes_the_place_of_the_old_one(self):
        for fmt, want in (("both", ["chair.fbx", "chair.glb", "chair_Color.png"]), ("fbx", ["chair.fbx", "chair_Color.png"])):
            for _ in range(3): self.assertEqual(self.again(fmt), want); self.assertTrue(self.is_newest("chair.fbx")); self.assertNotIn("before", self.st()["approved"])
            work.decide(self.p, "undo", "chair"); self.assertEqual(self.there(), [])

    def test_old_fbx_stays_until_the_new_one_is_there(self):
        self.again("both"); self.again(fbx=False); ok = self.st()["approved"]; self.assertEqual((list(ok["files"]), ok["fbx"], sorted(ok["before"])), (["assets/chair.glb"], "waiting", ["assets/chair.fbx", "assets/chair_Color.png"])); self.assertIn("chair.fbx", self.there())
        with mock.patch.object(blender, "run", return_value=(1, ["boom"])), self.assertRaisesRegex(Refused, "boom"): work.to_fbx(self.p, "chair")
        self.assertIn("chair.fbx", self.there()); self.assertEqual(self.again(), ["chair.fbx", "chair.glb", "chair_Color.png"]); self.assertTrue(self.is_newest("chair.fbx"))
        self.again(fbx=False); work.decide(self.p, "undo", "chair"); self.assertEqual(self.there(), [])  # also while the FBX is still to come

    def test_what_is_no_longer_made_goes(self):
        self.again("both"); self.assertEqual(self.again("glb"), ["chair.glb"]); self.again("both"); self.assertEqual(self.again("fbx"), ["chair.fbx", "chair_Color.png"]); self.assertEqual(self.st()["approved"]["file"], "assets/chair.fbx")

    def test_edited_fbx_stays(self):
        self.again("both"); f = os.path.join(self.p.root, "assets", "chair.fbx")
        with open(f, "a") as h: h.write("edited")
        old = open(f, "rb").read(); self.assertIn("chair-2.fbx", self.again()); self.assertEqual(open(f, "rb").read(), old); self.assertTrue(self.is_newest("chair-2.fbx"))
        self.assertNotIn("chair-3.fbx", self.again()); self.again("glb"); self.assertEqual(self.there(), ["chair.fbx", "chair.glb"]); self.assertEqual(open(f, "rb").read(), old)

    def test_fbx_in_use_waits_with_a_reason(self):
        self.again("both"); old = open(os.path.join(self.p.root, "assets", "chair.fbx"), "rb").read(); self.again(fbx=False); real = open
        def locked(f, mode="r", *a, **k):
            if mode == "r+b" and str(f).endswith("chair.fbx"): raise PermissionError(13, "Permission denied", f)
            return real(f, mode, *a, **k)
        with mock.patch.object(work, "open", locked, create=True), mock.patch.object(blender, "run") as run, self.assertRaisesRegex(work.Held, "chair.fbx is open"): work.to_fbx(self.p, "chair")
        run.assert_not_called(); ok = self.st()["approved"]; self.assertEqual((ok["fbx"], ok["held"]), ("waiting", "FBX file is in use")); self.assertEqual(real(os.path.join(self.p.root, "assets", "chair.fbx"), "rb").read(), old)
        work.to_fbx(self.p, "chair"); ok = self.st()["approved"]; self.assertEqual(ok["fbx"], "done"); self.assertNotIn("held", ok); self.assertNotIn("why", ok); self.assertTrue(self.is_newest("chair.fbx")); self.assertEqual(self.there(), ["chair.fbx", "chair.glb", "chair_Color.png"])

    def test_another_format_makes_nothing_by_itself(self):
        p = self.p; self.again("fbx"); self.assertEqual(work.missing(p), {}); p.configure(format="both"); self.assertEqual(work.missing(p), {"glb": [("room", "chair")]}); self.assertEqual(work.to_come(p), [])
        self.assertEqual(work.order(p), 1); self.assertEqual((work.missing(p), work.to_come(p)), ({}, [("room", "chair", "glb")])); work.to_glb(p, "chair"); ok = self.st()["approved"]; self.assertEqual((self.there(), ok["file"], ok["fbx"], "glb" in ok), (["chair.fbx", "chair.glb", "chair_Color.png"], "assets/chair.glb", "done", False)); self.assertTrue(self.is_newest("chair.glb")); self.assertEqual(work.to_come(p), [])
        work.decide(p, "undo", "chair"); self.assertEqual(self.there(), []); self.again("glb"); p.configure(format="fbx"); self.assertEqual((list(work.missing(p)), work.to_come(p)), (["fbx"], [])); work.order(p); self.assertEqual(work.to_come(p), [("room", "chair", "fbx")]); work.to_fbx(p, "chair"); self.assertEqual(work.missing(p), {})

    @unittest.skipUnless(os.name == "nt", "only Windows holds on to open files")
    def test_undo_all_or_nothing(self):
        self.again("both"); before, real = self.there(), open
        def locked(f, mode="r", *a, **k):
            if mode == "r+b" and str(f).endswith("chair.fbx"): raise PermissionError(13, "Permission denied", f)
            return real(f, mode, *a, **k)
        with mock.patch.object(work, "open", locked, create=True), self.assertRaisesRegex(Refused, "still approved, chair.fbx"): work.decide(self.p, "undo", "chair")
        self.assertEqual((self.st()["status"], self.there()), ("approved", before)); work.decide(self.p, "undo", "chair"); self.assertEqual((self.st()["status"], self.there()), ("review", []))

    def test_file_in_use_goes_next_time(self):
        self.again("both")
        with mock.patch.object(work.os, "remove", side_effect=PermissionError): left = work.clear(self.p, store.delivered(self.st()))
        self.assertEqual(left, self.st()["approved"]["files"])

    def test_tidy(self):
        work.build(self.p, "chair"); self.ready(); work.decide(self.p, "approve", "chair"); self.assertEqual(work.tidy(self.p), 0); self.assertEqual(work.tidy(self.p, -1), 2); self.assertTrue(os.path.exists(os.path.join(self.p.folder("chair", 1), "photo-0.webp"))); self.assertTrue(os.path.exists(os.path.join(self.p.folder("chair", 2), "model.glb")))


class Inbox(Base):
    def test_told_once_and_again(self):
        self.assertEqual([e["type"] for e in work.inbox(self.p)], ["list"]); self.assertEqual(work.inbox(self.p), []); self.ready(); work.decide(self.p, "question", "chair", text="How tall?"); work.decide(self.p, "change", "chair", text="wider", pins=[dict(x=0, y=0, z=0, n=1, note="here")])
        r = work.inbox(self.p); self.assertEqual([e["type"] for e in r], ["question", "change"]); self.assertEqual(r[1]["spots"][0]["note"], "here"); self.assertEqual(work.inbox(self.p), [])
        r = work.inbox(self.p, again=True); self.assertEqual([e["type"] for e in r], ["continue", "question", "change"]); self.assertEqual(r[0]["unfinished"], ["chair"])

    def test_wait_wakes_up(self):
        work.inbox(self.p); self.ready(); w = subprocess.Popen([sys.executable, CLI, "--root", self.tmp.name, "wait"], stdout=subprocess.PIPE, text=True, encoding="utf-8"); time.sleep(1.5); self.assertIsNone(w.poll()); self.assertTrue(self.p.listening()); work.decide(self.p, "approve", "chair"); out = json.loads(w.communicate(timeout=10)[0]); self.assertEqual(out[0]["type"], "approve")

    def test_pause(self):
        self.ready(); work.inbox(self.p); self.p.pause(True); self.assertEqual([e["type"] for e in work.inbox(self.p)], ["pause"]); self.assertEqual(work.inbox(self.p), [])
        for f in (lambda: work.build(self.p, "dark"), lambda: work.begin(self.p, "dark"), lambda: work.trial(self.p, "dark")):
            with self.assertRaisesRegex(Refused, "paused"): f()
        self.assertEqual(self.st("dark")["status"], "planned"); self.assertIn("paused", json.loads(self.cli("plan").stdout)); work.decide(self.p, "change", "chair", text="wider"); self.assertEqual([e["type"] for e in work.inbox(self.p)], ["change"]); self.assertEqual([e["type"] for e in work.inbox(self.p, True)], ["pause", "change"])
        self.p.pause(False); r = work.inbox(self.p); self.assertEqual(sorted(e["type"] for e in r), ["change", "continue", "resume"]); self.assertIn("dark", next(e for e in r if e["type"] == "continue")["planned"]); self.assertEqual(work.inbox(self.p), []); work.build(self.p, "dark"); self.assertEqual(len(self.p.pauses()["spans"]), 1); self.assertNotIn("resume", [e["type"] for e in work.inbox(self.p, True)])

    def test_approvals_in_a_break_are_told(self):
        for a in ("broken", "silent", "dark"): work.decide(self.p, "remove", a)
        self.ready(); work.inbox(self.p); self.p.pause(True); work.inbox(self.p); self.p.pause(False); work.decide(self.p, "approve", "chair"); self.assertEqual([e["type"] for e in work.inbox(self.p)], ["resume", "approve", "all_approved"]); self.assertEqual(work.inbox(self.p), []); self.assertEqual(work.inbox(self.p, True), [])

    def test_all_approved(self):
        for a in ("broken", "silent", "dark"): work.decide(self.p, "remove", a)
        self.ready(); work.inbox(self.p); work.decide(self.p, "approve", "chair"); self.assertEqual([e["type"] for e in work.inbox(self.p)], ["approve", "all_approved"])


class Commands(Base):
    def test_round_trip(self):
        r = self.cli("build", "chair", "dark", "--note", "x"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertEqual([o["build"] for o in json.loads(r.stdout)], [1, 1]); self.assertEqual(self.cli("submit", "chair").returncode, 0); self.assertEqual(self.cli("check", "chair", "back", "thin legs").returncode, 0)
        b = self.cli("brief", "Furniture").stdout; self.assertIn("thin legs", b); self.assertIn("(id `chair`)", b); self.assertIn("broken", self.cli("build", "broken").stdout); r = self.cli("submit", "nobody"); self.assertEqual(r.returncode, 1); self.assertIn("no asset", r.stderr)

    def test_suggest(self):
        f = os.path.join(self.tmp.name, "l.json"); open(f, "w").write(json.dumps([row("Bench")])); self.assertEqual(self.cli("suggest", f, "--title", "T").returncode, 0); s = store.read_json(self.p.path("work", "setup.json")); self.assertTrue(s["ready"]); self.assertEqual(s["rows"][0]["name"], "Bench")

    def test_finds_root_from_subfolder(self):
        d = os.path.join(self.tmp.name, "a", "b"); os.makedirs(d); r = subprocess.run([sys.executable, CLI, "status"], cwd=d, capture_output=True, text=True, encoding="utf-8"); self.assertEqual(json.loads(r.stdout)["list"], "Room")


if __name__ == "__main__": unittest.main()
