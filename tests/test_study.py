"""Choosing models from a folder, and the state the page shows while Claude learns their style."""
import os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import known, store, study, style, work
from store import Refused


class Study(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(prefix="Café ä "); self.d = self.t.name; self.p = store.Project(self.d)

    def tearDown(self): self.t.cleanup()

    def files(self, **dirs):
        out = []
        for d, n in dirs.items():
            os.makedirs(os.path.join(self.d, "m", d))
            for i in range(n):
                f = os.path.join(self.d, "m", d, "a%03d.glb" % i); open(f, "w").write("x" * (i + 1)); out.append(f)
        return out

    def test_selection_covers_every_folder_and_size(self):
        F = self.files(plants=3, props=90, walls=20); S = known.spread(F, 24); self.assertEqual((len(S), len(set(S))), (24, 24))
        n = {d: sum(os.sep + d + os.sep in f for f in S) for d in ("plants", "props", "walls")}; self.assertGreaterEqual(n["plants"], 1); self.assertGreater(n["props"], n["walls"]); self.assertGreater(n["walls"], n["plants"])
        props = sorted(os.path.getsize(f) for f in S if "props" in f); self.assertLess(props[0], 12); self.assertGreater(props[-1], 78); self.assertEqual(S, known.spread(F, 24)); self.assertEqual(known.spread(F, 200), F)

    def test_more_folders_than_picks(self):
        F = self.files(**{"d%02d" % i: 2 for i in range(40)}); S = known.spread(F, 24); self.assertEqual(len(S), 24); self.assertEqual(len({os.path.dirname(f) for f in S}), 24); self.assertEqual(known.spread(F, 0), [])

    def test_count(self):
        self.files(a=3, b=2); open(os.path.join(self.d, "m", "a", "a000.fbx"), "w").write("x")
        self.assertEqual(known.count(self.p, "m")["found"], 5); self.assertEqual(known.count(self.p, ' "m" ')["found"], 5); self.assertIsNone(known.count(self.p, "nope")["found"]); self.assertIsNone(known.count(self.p, " ")["found"]); self.assertTrue(known.count(self.p, "m", 0)["more"])

    def test_steps(self):
        p = self.p
        with self.assertRaisesRegex(Refused, "Nothing is being studied"): study.guide_done(p)
        study.begin(p, ["a", "b", "c"], 9, True); [study.read_one(p, i) for i in "abc"]; study.reading_done(p); self.assertEqual(study.load(p)["step"], "compare")
        with self.assertRaisesRegex(Refused, "1 models are in no kind yet: c"): study.kinds(p, [{"name": "X", "models": ["a", "b"]}])
        with self.assertRaisesRegex(Refused, "weren't read: z"): study.kinds(p, [{"name": "X", "models": ["a", "z"]}])
        with self.assertRaisesRegex(Refused, "two kinds"): study.kinds(p, [{"name": "X", "models": ["a", "b"]}, {"name": "Y", "models": ["b", "c"]}])
        study.kinds(p, [{"name": "X", "models": ["a", "known:b"]}, {"name": "Y", "models": ["c"]}])
        with self.assertRaisesRegex(Refused, "colours"): study.note(p, "X", ["red"], "r")
        study.note(p, "x", ["#aabbcc"], "Thick boards"); self.assertEqual(study.load(p)["step"], "compare"); study.note(p, "Y", ["#aabbcc"], "Round"); self.assertEqual(study.load(p)["step"], "guide")
        with self.assertRaisesRegex(Refused, "room for 160"): study.note(p, "X", ["#aabbcc"], "x" * 161)
        study.question(p, "Which?", ["One", "Two"])
        with self.assertRaises(Refused): study.answer(p, "Three")
        study.answer(p, "Two"); self.assertIn({"type": "study_answer", "question": "Which?", "answer": "Two"}, work.inbox(p)); self.assertNotIn("study_answer", str(work.inbox(p)))
        study.guide_done(p); study.finish(p); self.assertEqual(study.load(p)["step"], "done"); self.assertNotIn("study_answer", str(work.inbox(p, True)))

    def test_kinds_by_pattern(self):
        p = self.p; M = ["wall-a", "wall-b", "wall-lamp", "stool", "rope"]; study.begin(p, M, 5, True); [study.read_one(p, i) for i in M]; study.reading_done(p); got = lambda: {k["name"]: k["models"] for k in study.load(p)["kinds"]}
        study.kinds(p, [{"name": "Walls", "models": ["known:Wall-*"]}, {"name": "Lamps", "models": ["wall-lamp"]}, {"name": "Rest", "models": ["*"]}]); self.assertEqual(got(), {"Walls": ["wall-a", "wall-b"], "Lamps": ["wall-lamp"], "Rest": ["stool", "rope"]})
        with self.assertRaisesRegex(Refused, "in no kind yet: rope"): study.kinds(p, [{"name": "Walls", "models": ["wall*"]}, {"name": "S", "models": ["s*"]}])
        with self.assertRaisesRegex(Refused, "needs a name and models"): study.kinds(p, [{"name": "None", "models": ["zz*"]}, {"name": "S", "models": ["*"]}])

    def test_limits_follow_the_users_models(self):
        """As many triangles as the richer models of about this size, unless the user set a number."""
        import limits
        p = self.p; rows = [dict(name="Cup", desc="d", size=[.1, .1, .1], group="G"), dict(name="Stool", desc="d", size=[.5, .4, .6], group="G"), dict(name="House", desc="d", size=[5, 4, 6], group="G")]
        look = self.learn("m", "Learned"); store.write_json(known.folder(p, "index.json"), [{"id": "x%d" % i, "size": [s, s, s], "tris": t + i} for i, (s, t) in enumerate([(.1, 900)] * 6 + [(.6, 9000)] * 6 + [(6, 50000)] * 6)])
        work.approve_list(p, "T", rows, "world", look); a = {x["id"]: x for x in p.state()[0].values()}; self.assertEqual([limits.of(p, a[i]) for i in ("cup", "stool", "house")], [1000, 9100, 50100]); self.assertEqual(limits.table(p)["from"], "models")
        style.write(p, style.read(p) + "\n## Shape\n\n- Leave room below iron, or the outline shows as a black line.\n"); p.configure(lines=""); style.write(p, style.read(p).replace("Learned", "Learned, a comic with dark lines")); self.assertEqual(limits.lines(p)[0], "none")
        import subprocess; cli = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "..", "core", "propyard.py"), "--root", self.d, "lines", *a], capture_output=True, text=True); self.assertIn("overturn", cli("inner").stderr); self.assertEqual(limits.lines(p)[0], "none"); self.assertEqual(cli("inner", "--user-wants-it").returncode, 0); self.assertEqual(limits.lines(p)[0], "inner"); p.configure(lines="")
        limits.change(p, "house", limit=20000); self.assertEqual(limits.of(p, p.state()[0]["house"]), 20000); p.configure(triMedium=5000); self.assertEqual(limits.of(p, p.state()[0]["stool"]), 5000)
        p.configure(look={"kind": "words", "words": "x"}); self.assertNotEqual(limits.table(p)["from"], "models")

    def test_a_quick_look_needs_no_kinds(self):
        study.begin(self.p, ["a"], 1, False); study.read_one(self.p, "a"); study.reading_done(self.p); study.note(self.p, None, ["#aabbcc"], "Calm"); self.assertEqual(study.load(self.p)["step"], "guide")

    def test_the_learned_guide_stays(self):
        p, rows = self.p, [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]
        self.learn("m", "Learned words")
        work.approve_list(p, "T", rows, "small", {"kind": "match", "folder": "m", "sign": "A star"}); self.assertIn("Learned words", style.read(p)); self.assertIn("- A star", style.signature(p))
        work.approve_list(p, "U", rows, "small", {"kind": "words", "words": "Other"}); self.assertIn("Other", style.read(p)); self.assertNotIn("Learned words", style.read(p))

    def learn(self, folder, words, how=""):
        """What Claude does with known and study, without Blender."""
        p, look = self.p, {"kind": "match", "folder": folder, "how": how}; k = study.of(p, look); study.point(p, k); at = study.base(p, k)
        study.begin(p, ["a"], 1, how == "full", folder, at); study.read_one(p, "a", at); study.reading_done(p, at); store.write_json(os.path.join(at, "index.json"), [{"id": "a", "name": "a", "size": [1, 1, 1], "tris": 5, "materials": [], "file": "x"}])
        open(study.draft(p), "w", encoding="utf-8").write("# Style guide\n\n## Look\n\n%s\n" % words); study.guide_done(p); return look

    def test_going_back_and_choosing_something_else(self):
        p = self.p; rows = [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]; A, B = {"kind": "match", "folder": "a"}, {"kind": "match", "folder": "b"}; orders = lambda: [e for e in work.inbox(p) if "request" in e]
        study.ask(p, {"idea": "farm", "look": A, "want": "list"}); e = orders(); self.assertEqual((e[0]["type"], e[0]["request"]), ("suggest_list", 1)); self.learn("a", "Style A")
        study.ask(p, {"want": ""}); study.ask(p, {"idea": "farm", "look": A, "want": "list"}); study.check(p, 1); self.assertEqual(orders(), [])  # back and forth
        s = study.setup(p); store.write_json(p.path("work", "setup.json"), {**s, "rows": rows, "ready": True, "want": ""})
        study.ask(p, {"look": B, "want": "style", "rows": rows}); e = orders(); self.assertEqual((e[0]["type"], e[0]["request"], e[0]["look"]["folder"]), ("learn_style", 2, "b"))
        with self.assertRaisesRegex(Refused, "Request 1 is over.*learn_style.*\"b\""): study.check(p, 1)
        with self.assertRaisesRegex(Refused, "Add --request 2"): study.check(p, None)
        self.assertEqual(study.learned(p, A), 1); self.assertEqual(study.learned(p, B), 0); self.learn("b", "Style B"); s = study.setup(p); self.assertTrue(s["ready"]); self.assertEqual(s["rows"], rows)
        self.assertEqual(study.ask(p, {"look": A, "want": "style", "rows": rows})["learned"], 1); self.assertEqual(orders(), []); self.assertTrue(study.setup(p)["ready"])  # the first folder again costs nothing
        self.assertEqual(style.read(p), ""); work.approve_list(p, "T", rows, "small", A); self.assertIn("Style A", style.read(p)); self.assertNotIn("Style B", style.read(p)); self.assertEqual(sorted(os.listdir(p.path("work", "_known"))), sorted([study.current(p), "current.json"]))

    def test_words_and_images_get_their_guide_before_the_list(self):
        import refs, subprocess, json
        p = self.p; rows = [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]; words = {"kind": "words", "words": "Calm  and grey", "sign": "A star"}; event = lambda: next(e for e in work.inbox(p) if "request" in e)
        study.ask(p, {"idea": "farm", "look": words, "want": "list"}); e = event(); self.assertEqual(study.shown(p)["step"], "guide"); self.assertEqual(e["write_the_style_guide_to"], study.draft(p)); f = os.path.join(self.d, "l.json"); open(f, "w").write(json.dumps(rows))
        cli = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "..", "core", "propyard.py"), "--root", self.d, *a], capture_output=True, text=True)
        self.assertIn("Write it to", cli("suggest", f, "--request", "1").stderr); open(study.draft(p), "w").write("# Style guide\n\n## Look\n\nCalm and grey, round\n"); self.assertEqual(cli("study", "--guide", "--request", "1").returncode, 0); r = cli("suggest", f, "--request", "1"); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(style.read(p), ""); self.assertEqual(study.learned(p, {"kind": "words", "words": "Calm and grey "}), 1)  # only spaces differ
        refs.add(p, "a.png", use="style"); refs.add(p, "b.png", use="style"); images = {"kind": "images", "images": ["a.png", "b.png"]}; study.ask(p, {"look": images, "want": "style", "rows": rows}); self.assertEqual((event()["type"], study.shown(p)["step"], study.shown(p)["read"]), ("learn_style", "compare", []))
        for n, step in (("a.png", "compare"), ("b.png", "guide")): refs.save_brief(p, n, {"title": "t", "facts": [["Edges", "Round"]]}); study.image_read(p); self.assertEqual(study.shown(p)["step"], step)
        open(study.draft(p), "w").write("# Style guide\n\n## Look\n\nFrom images\n"); study.guide_done(p); self.assertTrue(study.setup(p)["ready"]); self.assertEqual(study.learned(p, images), 2)
        work.approve_list(p, "T", rows, "small", words); self.assertIn("Calm and grey, round", style.read(p)); self.assertIn("- A star", style.signature(p)); self.assertFalse([d for d in os.listdir(p.path("work", "_known")) if d.startswith(("words", "images"))]); self.assertFalse(study.unused(p))

    def test_a_full_study_answers_a_quick_look(self):
        p = self.p; quick, full = ({"kind": "match", "folder": "a", "how": h} for h in ("quick", "full")); self.learn("a", "Quick", "quick"); self.assertEqual((study.learned(p, quick), study.learned(p, full)), (1, 0))
        self.learn("a", "Full", "full"); self.assertEqual((study.learned(p, quick), study.learned(p, full)), (1, 1)); self.assertEqual(study.of(p, quick), study.of(p, full)); self.assertIn("Full", study.settle(p, quick))

    def test_neighbours_among_many_models(self):
        p = self.p; self.learn("a", "A"); many = [{"id": "thing-%d" % i, "name": "Thing%d" % i, "file": "x", "size": [1, 1, 2]} for i in range(700)]; far = {"id": "stable", "name": "HorseStable", "file": "x", "size": [9, 9, 9]}; hut = {"id": "hut", "name": "WoodHutB", "file": "x", "size": [2, 2, 3]}
        store.write_json(known.folder(p, "index.json"), many + [far, hut]); a = {"id": "g", "name": "Guard hut", "desc": "Boards", "group": "G", "size": [1, 1, 2], "clips": []}
        self.assertEqual(len(known.nearest(p, a, {}, None)), 702); self.assertEqual(known.nearest(p, a, {})[0]["id"], "known:hut")
        with open(p.path("STYLE.md"), "w", encoding="utf-8") as f: f.write("## Shape\n- Boards: wide ones. Best example: known:stable.\n- Glass: known:thing-5.\n")
        self.assertIn("known:stable", [o["id"] for o in known.nearest(p, a, {})[:2]])

    def test_own_words_instead_of_the_models(self):
        p = self.p; rows = [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]; words = {"kind": "words", "words": "Calm and grey"}
        study.ask(p, {"idea": "farm", "look": {"kind": "match", "folder": "a"}, "want": "list"}); work.inbox(p); self.learn("a", "Style A"); study.ask(p, {"look": words, "want": "stop", "rows": rows})
        with self.assertRaisesRegex(Refused, "nothing else is wanted"): study.check(p, 1)
        name = work.approve_list(p, "T", rows, "small", words); self.assertIn("Calm and grey", style.read(p)); self.assertNotIn("Style A", style.read(p)); self.assertTrue(study.unused(p)); self.assertEqual(len(known.index(p)), 1)
        self.assertEqual(known.nearest(p, p.asset(p.list()["assets"][0]["id"]) if hasattr(p, "asset") else p.state()[0][p.list()["assets"][0]["id"]], p.state()[0]), []); self.assertIn("Forget what you learned", str(work.inbox(p)))

    def test_cancelled_questions_leave_nothing(self):
        p = self.p; study.ask(p, {"idea": "farm", "look": {"kind": "match", "folder": "a"}, "want": "list"}); self.learn("a", "Style A"); study.drop(p); os.remove(p.path("work", "setup.json")); self.assertFalse(os.path.exists(p.path("work", "_known"))); self.assertEqual(style.read(p), "")
        study.ask(p, {"idea": "farm", "want": "list"}); self.assertEqual(study.setup(p)["request"], 2)  # an answer to the old question can't be taken for the new one

    def test_edits_never_replace_a_newer_list(self):
        p = self.p; study.ask(p, {"idea": "farm", "want": "list"}); s = study.setup(p); store.write_json(p.path("work", "setup.json"), {**s, "rows": ["new"], "ready": True, "want": ""})
        study.ask(p, {"rows": ["old"], "told": 5}); self.assertEqual(study.setup(p)["rows"], ["new"]); study.ask(p, {"rows": ["edited"], "told": s["asked"]}); self.assertEqual(study.setup(p)["rows"], ["edited"])

    def test_own_models_for_the_asset_list(self):
        """Read ones have a size, the others only a name, and what Propyard delivered itself isn't listed again."""
        p = self.p; m = os.path.join(self.d, "m"); os.makedirs(p.path("work", "_known")); rows = [{"id": i, "name": i, "file": os.path.join(m, i + ".glb")} for i in ("a", "b")] + [{"id": "stool", "name": "stool", "file": os.path.join(self.d, "assets", "stool.glb")}]
        store.write_json(p.path("work", "_known", "all.json"), rows); store.write_json(p.path("work", "_known", "index.json"), [{**rows[0], "size": [1, 2, 3], "tris": 5}])
        work.approve_list(p, "T", [dict(name="Stool", desc="d", size=[.5, .4, .6], group="G")]); d = p.list(); d["assets"][0]["approved"] = {"build": 1, "files": {"assets/stool.glb": "x"}}; store.write_json(p.path("lists", d["id"] + ".json"), d)
        self.assertEqual(known.models(p), [{"id": "a", "name": "a", "file": "m/a.glb", "size": [1, 2, 3], "tris": 5}, {"id": "b", "name": "b", "file": "m/b.glb"}])

    def test_guess(self):
        """The place where nearly all models are, as deep as it is still clear. Otherwise nothing."""
        def put(d, n, ext=".glb"):
            os.makedirs(os.path.join(self.d, d), exist_ok=True)
            for i in range(n): open(os.path.join(self.d, d, "%s%d%s" % (os.path.basename(d), i, ext)), "w").write("x")
        self.assertEqual(known.guess(self.p), ""); put("Assets/Art/Props/Chairs", 2); self.assertEqual(known.guess(self.p), "")
        put("Assets/Art/Props/Lamps", 9); put("Assets/Art/Props/Tables", 7); put("Assets/Characters", 2); put("Packages/x", 90); put(".cache/x", 90); put("Library/x", 90); self.assertEqual(known.guess(self.p), "Assets/Art/Props")
        put("other/scans", 30); self.assertEqual(known.guess(self.p), ""); self.assertEqual(known.guess(self.p, 0), "")

    def test_browse(self):
        self.files(a=3, b=0); b = known.browse(self.p); self.assertEqual((b["use"], b["within"], b["here"], b["found"], [(f["name"], f["found"]) for f in b["folders"]]), (".", True, 0, 3, [("m", 3)]))
        b = known.browse(self.p, "m"); self.assertEqual((b["use"], [(f["name"], f["found"]) for f in b["folders"]]), ("m", [("a", 3), ("b", 0)])); b = known.browse(self.p, os.path.join(b["path"], "a")); self.assertEqual((b["use"], b["here"], b["folders"]), ("m/a", 3, []))
        b = known.browse(self.p, os.path.dirname(self.p.root)); self.assertFalse(b["within"]); self.assertEqual(os.path.normcase(b["use"]), os.path.normcase(os.path.dirname(self.p.root))); self.assertEqual(known.browse(self.p, "nope")["use"], ".")
        if os.name == "nt": self.assertIn("C:\\", [f["name"] for f in known.browse(self.p, "/")["folders"]])


if __name__ == "__main__": unittest.main()
