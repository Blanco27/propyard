import json, os, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); CORE = os.path.join(HERE, "..", "core"); sys.path.insert(0, CORE)
import store
from store import Project, Refused

ROWS = [dict(name="Stühle groß", desc="d", size=[1, 1, 1]), dict(name="Lamp", desc="d", size=[.3, .3, .5])]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="Café ä "); self.p = Project(self.tmp.name); self.p.save_list("Möbel", ROWS); self.a = "stuehle-gross"

    def tearDown(self): self.tmp.cleanup()
    def st(self, a=None): return self.p.state()[0][a or self.a]
    def go(self, *types, **d):
        for t in types: self.p.add(t, self.a, **d)
    def to_review(self): self.go("start", "build", "photos", "submit"); self.go("checked", ok=True)


class Lists(Base):
    def test_ids_and_order(self):
        self.assertEqual(self.p.config()["current"], "moebel"); self.assertEqual(list(self.p.state()[0]), ["stuehle-gross", "lamp"])
        self.assertEqual(store.slug("Lamp", {"lamp"}), "lamp-2"); self.assertEqual(store.slug("日本"), "asset"); self.assertEqual(store.slug("CON"), "con-asset")

    def test_bad_rows(self):
        for r in (dict(name="", desc="d", size=[1, 1, 1]), dict(name="a", desc="", size=[1, 1, 1]), dict(name="a", desc="d", size=[1, 1]), dict(name="a", desc="d", size=[1, 0, 1]), dict(name="a", desc="d", size=[1, "x", 1])):
            with self.assertRaises(Refused): self.p.save_list("x", [r])
        with self.assertRaises(Refused): self.p.save_list("x", [])

    def test_list_name_cannot_leave_folder(self):
        with self.assertRaises(Refused): self.p.list("../config")

    def test_settings(self):
        self.p.configure(max=5); self.assertEqual(self.p.config()["max"], 5); self.assertEqual(self.p.config()["agents"], 3)
        with self.assertRaises(Refused): self.p.configure(nonsense=1)
        self.assertEqual(open(self.p.path(".gitignore")).read(), "work/\n")


class Flow(Base):
    def test_straight_way(self):
        self.assertEqual(self.st()["status"], "planned"); self.go("start"); self.assertEqual((self.st()["status"], self.st()["step"]), ("building", "write"))
        self.go("build", tris=12); self.assertEqual(self.st()["step"], "photo"); self.go("photos", count=8); self.go("start", "build", "photos"); self.assertEqual([b["n"] for b in store.built(self.st())], [1, 2])
        self.go("submit"); self.assertEqual(self.st()["status"], "checking"); self.go("checked", ok=True, text="hinges thin"); s = self.st(); self.assertEqual((s["status"], s["open"]), ("review", "hinges thin"))
        self.go("approve", build=2); self.assertEqual(self.st()["status"], "approved"); self.go("undo"); self.assertEqual(self.st()["status"], "review"); self.go("approve"); self.assertEqual(self.st()["clips"][-1]["verdict"], "approved")

    def test_changes_start_new_round(self):
        self.to_review(); self.go("change", text="", pins=[{"x": 0, "note": "crooked"}]); s = self.st(); self.assertEqual((s["status"], s["kind"]), ("changes", "rework")); self.assertEqual(len(store.needs_claude(s)), 1)
        self.go("start"); self.assertEqual(store.needs_claude(self.st()), []); self.assertEqual(self.st()["status"], "changes"); self.go("build", "photos", "submit"); self.go("checked", ok=False, text="still crooked"); self.assertEqual(self.st()["status"], "changes")
        self.assertEqual(self.st()["thread"][-1]["who"], "claude")

    def test_restart_keeps_history(self):
        self.to_review(); self.go("restart", text="too heavy"); s = self.st(); self.assertEqual((s["status"], s["kind"], len(store.built(s))), ("building", "new", 1)); self.go("start", "build"); self.assertEqual(store.built(self.st())[-1]["n"], 2)

    def test_three_failures_stop(self):
        self.go("start", "build", "photos", "start"); self.go("failed", "failed", text="x"); self.assertEqual(self.st()["status"], "building"); self.go("failed", text="x", log="trace"); s = self.st(); self.assertEqual((s["status"], s["fail"]["log"]), ("failed", "trace"))
        self.go("retry", text="simpler"); self.assertEqual((self.st()["status"], self.st()["fails"]), ("building", 0)); self.go("start"); self.go("failed", "failed", "failed"); self.go("use_last"); self.assertEqual(self.st()["status"], "checking")

    def test_success_resets_failures(self):
        self.go("start"); self.go("failed", "failed"); self.go("build", "photos", "start"); self.go("failed", "failed"); self.assertEqual(self.st()["status"], "building")

    def test_remove_and_back(self):
        self.go("start"); self.go("remove"); self.assertEqual(self.st()["status"], "removed")
        with self.assertRaises(Refused): self.go("start")
        self.go("put_back"); self.assertEqual(self.st()["status"], "building")

    def test_refused(self):
        for t, d in (("approve", {}), ("change", {"text": "x"}), ("undo", {}), ("retry", {}), ("submit", {}), ("checked", {"ok": True}), ("restart", {"text": "x"}), ("question", {"text": " "}), ("nonsense", {})):
            with self.assertRaises(Refused, msg=t): self.go(t, **d)
        self.to_review()
        with self.assertRaises(Refused): self.go("change", text="  ")
        with self.assertRaises(Refused): self.go("approve", build=7)
        self.go("approve")
        with self.assertRaises(Refused): self.go("start")
        with self.assertRaises(Refused): self.p.add("start", "nobody")

    def test_questions(self):
        self.go("question", text="How tall?"); self.assertEqual(len(store.needs_claude(self.st())), 1); self.go("answer", text="1 m"); self.assertEqual(store.needs_claude(self.st()), [])


class Files(Base):
    def test_two_writers(self):
        code = "import sys;sys.path.insert(0,%r);from store import Project;p=Project(%r)\nfor i in range(200):p.add('note','lamp',text=sys.argv[1]+str(i))" % (CORE, self.tmp.name)
        ps = [subprocess.Popen([sys.executable, "-c", code, k]) for k in "ab"]; self.assertEqual([p.wait() for p in ps], [0, 0])
        ev = self.p.log().refresh(); self.assertEqual(len(ev), 400); self.assertEqual([e["n"] for e in ev], list(range(1, 401)))
        for k in "ab": self.assertEqual([e["text"] for e in ev if e["text"][0] == k], [k + str(i) for i in range(200)])

    def test_half_line(self):
        self.go("start"); f = self.p.log().path
        with open(f, "ab") as h: h.write(b'{"n":2,"type":"bui')
        self.assertEqual(self.st()["status"], "building"); self.go("build"); q = Project(self.tmp.name); self.assertEqual(len(store.built(q.state()[0][self.a])), 1); self.assertEqual([e["n"] for e in q.log().events], [1, 2])

    def test_stale_lock(self):
        f = self.p.log().path + ".lock"; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").close(); os.utime(f, (1, 1)); self.go("start"); self.assertFalse(os.path.exists(f))

    def test_heartbeat(self):
        self.assertFalse(self.p.listening()); self.p.beat(); self.assertTrue(self.p.listening())
        store.write_json(self.p.path("work", "claude.json"), {"t": time.time() - 60, "until": time.time() - 1}); self.assertFalse(self.p.listening()); self.p.beat(busy=600); d = json.load(open(self.p.path("work", "claude.json"))); self.assertGreater(d["until"], time.time() + 500)


class Together(unittest.TestCase):
    """Several threads and several writers at once."""
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.p = Project(self.tmp.name); self.p.save_list("Room", [dict(name="Chair", desc="d", size=[1, 1, 1])])
    def tearDown(self): self.tmp.cleanup()

    def test_readers_see_every_event_once(self):
        p, bad, stop = self.p, [], threading.Event()
        def read():
            while not stop.is_set():
                n = [e["n"] for e in p.state()[1]]
                if n != list(range(1, len(n) + 1)): bad.append(n)
        T = [threading.Thread(target=read) for _ in range(4)]; [t.start() for t in T]; other = Project(self.tmp.name)
        for i in range(150): other.add("note", "chair", text=str(i))
        stop.set(); [t.join() for t in T]; self.assertEqual(bad, []); self.assertEqual(len(p.state()[1]), 150)

    def test_adding_keeps_what_others_note(self):
        other, real = Project(self.tmp.name), store.write_json; late = threading.Thread(target=lambda: other.edit_asset("chair", idea="tall"))
        def slow(f, d):  # somebody notes something between reading and writing
            if f.endswith("room.json") and not late.ident: late.start(); time.sleep(.3)
            real(f, d)
        with mock.patch.object(store, "write_json", slow): self.p.save_list("", [dict(name="Lamp", desc="d", size=[1, 1, 1])], "room", True); late.join()
        d = self.p.list("room"); self.assertEqual(([a["id"] for a in d["assets"]], d["title"], d["assets"][0].get("idea")), (["chair", "lamp"], "Room", "tall"))


class Times(unittest.TestCase):
    def test_breaks_dont_count(self):
        E = self.ev(12, 600); on = [e for e in E if e["type"] == "start"]; self.assertEqual(store.typical(E, [[e["t"] + 1, e["t"] + 301] for e in on])["new"]["write"], 300); self.assertEqual(store.typical(E, [[E[-1]["t"], None]])["new"]["write"], 600)

    def ev(self, runs, write):
        out, t = [], 0
        for i in range(runs):
            for k, dt in (("start", 0), ("step", write), ("build", 10), ("photos", 30), ("submit", 1), ("checked", 50)): t += dt; out.append(dict(n=len(out) + 1, t=t, type=k, asset=str(i), **({"step": "build"} if k == "step" else {})))
        return out

    def test_first_guess_then_experience(self):
        g = store.FIRST_GUESS["new"]["write"]; self.assertEqual(store.typical([])["new"]["write"], g); self.assertEqual(store.typical(self.ev(1, 600))["new"]["write"], g); self.assertEqual(store.typical(self.ev(12, 600))["new"]["build"], 10)
        self.assertEqual(store.typical(self.ev(12, 600))["rework"]["write"], store.FIRST_GUESS["rework"]["write"])


if __name__ == "__main__": unittest.main()
