import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import clash, known, limits, refs, store, style, work
from store import Refused
from test_work import Base, row

MD = "# My guide\n\nEvery agent reads this before building.\n\nChunky and warm\n\n## Palette\n\nPlain colours only.\n\n- Wood light #C98F55, wood mid #A86F3C\n- Cream paint #F3E6CB for fences\n\n## Shape\n\n- Thick boards\n- Few sides\n\n## My own part\n\nKeep | this *exactly*   \n"


class Style(Base):
    def setUp(self): super().setUp(); style.write(self.p, MD)
    def test_view(self):
        v = style.view(self.p); self.assertEqual([c["name"] for c in v["colors"]], ["Wood light", "Wood mid", "Cream paint"]); self.assertEqual([s["title"] for s in v["sections"]], ["Look", "Palette", "Shape", "My own part"]); self.assertEqual(v["sections"][0]["text"], "Chunky and warm"); self.assertEqual(v["sections"][1]["text"], "Plain colours only.")
    def test_same_after_join(self): self.assertEqual(style.join(style.split(MD)), MD)
    def test_edits_touch_only_their_place(self):
        style.set_color(self.p, 1, "#112233"); self.assertEqual(style.read(self.p), MD.replace("#A86F3C", "#112233")); style.write(self.p, MD); style.set_section(self.p, 2, "- Thin boards"); self.assertEqual(style.read(self.p), MD.replace("- Thick boards\n- Few sides", "- Thin boards")); style.write(self.p, MD); style.set_section(self.p, 0, "Cold"); self.assertEqual(style.read(self.p), MD.replace("Chunky and warm", "Cold")); style.write(self.p, MD); style.set_section(self.p, 1, "Muted."); t = style.read(self.p); self.assertIn("wood mid #A86F3C", t); self.assertIn("Muted.", t); self.assertNotIn("Plain colours only", t); self.assertTrue(t.endswith("Keep | this *exactly*   \n"))
        with self.assertRaises(Refused): style.set_section(self.p, 9, "x")
    def test_learn(self):
        style.learn(self.p, "Boards at least 3 cm", "Bench"); self.assertTrue(style.read(self.p).startswith(MD)); self.assertEqual(style.rules(self.p), ["Boards at least 3 cm (from Bench)"]); [style.learn(self.p, "r%d" % i) for i in range(14)]
        with self.assertRaisesRegex(Refused, "Merge"): style.learn(self.p, "one more")
    def test_no_guide(self): os.remove(style.path(self.p)); self.assertIsNone(style.view(self.p)); style.learn(self.p, "a"); self.assertEqual(style.rules(self.p), ["a"])


class Images(Base):
    def put(self, n, *a, **k): os.makedirs(self.p.path("refs"), exist_ok=True); open(self.p.path("refs", n), "wb").write(b"\x89PNG"); refs.add(self.p, n, *a, **k)
    B = {"title": "Chair", "views": ["Front", {"view": "Right", "box": [.5, 0, .5, 1]}], "facts": [["Shape", "Round back"], ["Materials", "Oak"]], "differs": "Three legs", "missing": "The back"}
    def test_limits(self):
        import limits; p = self.p; a = lambda: self.p.state()[0]["chair"]; p.configure(use="small"); self.assertEqual((limits.table(p)["edges"], limits.of(p, a())), ("Mixed", 8000)); self.assertEqual(self.cli("kind", "chair", "figure").returncode, 0); self.assertEqual(limits.of(p, a()), 25000)
        p.configure(triFigure=30000); self.assertEqual(limits.of(p, a()), 30000); limits.change(p, "chair", limit=1234); self.assertEqual(limits.of(p, a()), 1234); self.assertIn("at most 1,234 for the shape", self.cli("brief", "Furniture", "--only", "chair").stdout)
        o = limits.verdict(p, a(), {"tris": 3000, "lines": 1200, "problems": ["x"]}); self.assertEqual((o["shape_tris"], len(o["problems"])), (1800, 2)); self.assertEqual(len(limits.verdict(p, a(), {"tris": 2400, "lines": 1200})), 4)
        limits.change(p, "chair", limit=None); self.assertEqual(limits.of(p, a()), 30000); p.configure(triFigure=0); self.assertEqual(limits.of(p, a()), 25000)
        for bad in ({"limit": 3}, {"limit": True}, {"limit": "9"}, {"kindof": "big"}):
            with self.assertRaises(Refused): limits.change(p, "chair", **bad)
        with self.assertRaises(Refused): p.configure(triSmall=-1)

    def test_edges_and_budget(self):
        self.put("a.png", "asset", "chair", "room"); refs.change(self.p, "a.png", lambda r, d: r.update(use="template")); f = os.path.join(self.p.dir, "b.json")
        def read(edge): store.write_json(f, {**self.B, "facts": self.B["facts"] + ([["Edges", edge]] if edge else [])}); return self.cli("read", "a.png", f)
        for bad in ("", "soft and nice"): r = read(bad); self.assertNotEqual(r.returncode, 0); self.assertIn("Round, Mixed or Faceted", r.stdout + r.stderr)
        import limits; self.p.configure(use="models"); self.assertIn("Shape: round", read("Round, full curves").stdout); self.assertEqual(limits.table(self.p)["now"]["figure"], 120000); self.p.configure(use="world"); read("faceted: flat"); self.assertEqual(limits.table(self.p)["now"]["figure"], 4000)
        i = [x[0] for x in refs.load(self.p)["a.png"]["facts"]].index("Edges"); refs.edit(self.p, "a.png", fact=i, text="Round after all"); self.assertIn("Shape: round", read("Faceted").stdout)
        refs.change(self.p, "a.png", lambda r, d: r.update(use="detail")); self.assertEqual(read("").returncode, 0)

    def test_levels(self):
        a = self.st(); self.put("p.png"); self.put("l.png", "list", "", "room"); self.put("g.png", "group", "furniture", "room", "template"); self.put("a.png", "asset", "chair", "room"); self.put("other.png", "asset", "chair", "elsewhere")
        self.assertEqual(refs.of(self.p, a), ["a.png", "l.png"]); self.assertEqual(refs.of(self.p, self.st("dark")), ["g.png", "l.png"])
    def test_brief_and_corrections(self):
        self.put("a.png", "asset", "chair", "room"); work.inbox(self.p, True); refs.save_brief(self.p, "a.png", self.B); refs.edit(self.p, "a.png", fact=0, text="Square back"); refs.edit(self.p, "a.png", follow="image"); r = work.inbox(self.p); self.assertEqual([e["type"] for e in r], ["brief_changed"]); self.assertEqual(work.inbox(self.p), [])
        refs.save_brief(self.p, "a.png", self.B); t = self.cli("brief", "Furniture", "--only", "chair").stdout; self.assertIn("Square back **(corrected", t); self.assertNotIn("Round back", t); self.assertIn("Follow the image", t); self.assertIn("1.80 m tall", t)
    def test_bad_briefs(self):
        self.put("a.png")
        for b in ({}, {"facts": [["a", "b"]], "views": ["Diagonal"]}, {"facts": [["a", "b"]], "views": [{"view": "Front", "box": [0, 0, 2, 1]}]}):
            with self.assertRaises(Refused): refs.save_brief(self.p, "a.png", b)
    def test_claude_is_told_and_remove(self):
        self.put("a.png"); self.assertIn("read_images", [e["type"] for e in work.inbox(self.p)]); self.assertEqual(work.inbox(self.p), []); self.assertIn("read_images", [e["type"] for e in work.inbox(self.p, True)]); refs.remove(self.p, "a.png"); self.assertFalse(os.path.exists(self.p.path("refs", "a.png"))); self.assertEqual(json.loads(self.cli("images").stdout), [])


class Asking(Base):
    def test_one_waits_others_go_on(self):
        self.p.add("asked", "chair", text="Three legs or four?", options=["Three", "Four"]); self.assertEqual(self.st()["status"], "asking"); work.build(self.p, "dark")
        with self.assertRaisesRegex(Refused, "answer"): work.build(self.p, "chair")
        work.inbox(self.p); work.decide(self.p, "decided", "chair", text="Three"); r = work.inbox(self.p); self.assertEqual((r[0]["type"], r[0]["text"]), ("decided", "Three")); self.assertEqual(self.st()["status"], "planned"); work.build(self.p, "chair"); self.assertEqual(store.needs_claude(self.st()), [])
        with self.assertRaises(Refused): work.decide(self.p, "decided", "chair", text="x")
    def test_not_during_review(self):
        self.ready()
        with self.assertRaises(Refused): self.p.add("asked", "chair", text="?")


class Tests(Base):
    def test_pieces(self):
        work.approve_list(self.p, "Long", [row("A%d" % i, "G%d" % (i // 3)) for i in range(9)]); os.replace(self.p.path("scripts", "furniture.py"), self.p.path("scripts", "g0.py")); [open(self.p.path("scripts", "g%d.py" % i), "w").close() for i in (1, 2)]
        d = json.loads(self.cli("plan").stdout); self.assertEqual(d["test_pieces"], ["a0", "a3", "a6"]); self.assertEqual(d["waits_for_them"], 6); work.inbox(self.p)
        for a in ("a0", "a3"): self.ready(a); work.decide(self.p, "approve", a)
        self.assertNotIn("tests_done", [e["type"] for e in work.inbox(self.p)]); self.ready("a6"); work.decide(self.p, "approve", "a6"); r = work.inbox(self.p); self.assertEqual(r[-1]["type"], "tests_done"); d = json.loads(self.cli("plan").stdout); self.assertEqual(sum(map(len, d["build_now"].values())), 6); self.assertNotIn("test_pieces", d); self.assertEqual(work.inbox(self.p), [])
    def test_off_and_short(self):
        self.assertNotIn("test_pieces", json.loads(self.cli("plan").stdout)); work.approve_list(self.p, "L", [row("A%d" % i) for i in range(9)]); self.p.configure(tests=False); self.assertNotIn("test_pieces", json.loads(self.cli("plan").stdout))


class Drafts(Base):
    def test_images_on_rows(self):
        p = self.p; os.makedirs(p.path("refs"), exist_ok=True)
        for n in ("a.png", "b.png", "c.png"): open(p.path("refs", n), "wb").write(b"x"); refs.add(p, n, "draft")
        self.assertEqual(refs.load(p)["a.png"]["use"], "template"); work.inbox(p); self.assertNotIn("read_images", [e["type"] for e in work.inbox(p, True)]); self.assertNotIn("a.png", self.cli("images").stdout)
        store.write_json(p.path("work", "setup.json"), {"rows": [dict(name="Jug", desc="", size=[None] * 3, imgs=["b.png"])]}); f = p.path("work", "l.json"); store.write_json(f, [dict(name="Jug", desc="d", size=[.1, .1, .2], kind="small")]); self.assertEqual(self.cli("suggest", f).returncode, 0); self.assertEqual(store.read_json(p.path("work", "setup.json"))["rows"][0]["imgs"], ["b.png"])
        n = work.approve_list(p, "New", [dict(row("Lamp"), imgs=["a.png"]), dict(row("Jug"), imgs=["b.png", "gone.png"])]); d = refs.load(p); self.assertEqual(sorted(d), ["a.png", "b.png"]); self.assertEqual((d["b.png"]["kind"], d["b.png"]["id"], d["b.png"]["list"]), ("asset", "jug", n)); self.assertFalse(os.path.exists(p.path("refs", "c.png"))); self.assertIn("read_images", [e["type"] for e in work.inbox(p)])
        refs.add(p, "d.png", "draft"); open(p.path("refs", "d.png"), "wb").write(b"x"); work.approve_list(p, "", [dict(row("Cup"), imgs=["d.png"])], add=True); self.assertEqual(refs.load(p)["d.png"]["id"], "cup")
    def test_lines_have_a_limit(self):
        import limits; limits.change(self.p, "chair", limit=1000); a = self.p.state()[0]["chair"]; self.assertEqual(limits.verdict(self.p, a, {"tris": 2000, "lines": 1000}).get("problems", []), []); self.assertIn("2,000 triangles on top", limits.verdict(self.p, a, {"tris": 2900, "lines": 2000})["problems"][0])


class Openings(Base):
    def test_inside_is_a_setting(self):
        ask = lambda: self.cli("brief", "Furniture", "--only", "chair").stdout
        self.assertIn("gets an inside with something to see", ask()); self.assertIn('"inside_filled": true', self.cli("plan").stdout)
        with self.assertRaises(Refused): self.p.configure(inside="no")
        self.p.configure(inside=False); self.assertIn("insides plain", ask()); self.assertNotIn("something to see", ask()); self.assertIn('"inside_filled": false', self.cli("plan").stdout)


class Signature(Base):
    def test_signature_and_idea(self):
        p = self.p; style.write(p, "# Style guide\n\n## Look\n\nWarm\n\n## Avoid\n\n- Noise\n"); style.add_signature(p); style.add_signature(p); self.assertEqual([t for t, _ in style.split(style.read(p))][1:], ["Look", "Signature", "Avoid"]); i = [x for x in style.view(p)["sections"] if x["title"] == "Signature"][0]["i"]; style.set_section(p, i, "- A star"); self.assertIn("## Signature\n\n- A star\n\n## Avoid", style.read(p))
        self.assertNotEqual(self.cli("begin", "chair", "dark", "--idea", "x").returncode, 0); self.assertEqual(self.cli("begin", "chair", "--idea", "A star  in the back").returncode, 0); self.assertEqual(self.p.state()[0]["chair"]["idea"], "A star in the back"); self.assertIn("Special about it: A star in the back", self.cli("brief", "Furniture", "--only", "chair").stdout); self.cli("begin", "chair", "--idea", ""); self.assertNotIn("Special about it", self.cli("brief", "Furniture", "--only", "chair").stdout)


    def test_the_list_says_who_carries_it(self):
        p = self.p; f = p.path("work", "l.json"); R = lambda n, **k: dict(name=n, desc="d", size=[1, 1, 1], group="G", **k); store.write_json(f, [R("Lamp", sign=True), R("Cup")]); self.cli("suggest", f); self.assertNotIn("sign", store.read_json(p.path("work", "setup.json"))["rows"][0]); self.assertNotEqual(self.cli("sign", "chair").returncode, 0); self.assertNotIn("Signature", self.cli("brief", "Furniture", "--only", "chair").stdout)
        style.write(p, "# Style guide\n\n## Look\n\nWarm\n\n## Signature\n\n- A star\n"); t = self.cli("suggest", f).stdout; self.assertIn("1 of them carry the signature. Before this list it was 0 of 4", t); work.approve_list(p, "", store.read_json(p.path("work", "setup.json"))["rows"], add=True); self.assertEqual(style.signed(self.p), (1, 6))
        b = self.cli("brief", "G").stdout; self.assertIn("Signature: yes", b); self.assertIn("Signature: none on this one", b); self.cli("sign", "cup"); self.assertEqual(style.signed(self.p)[0], 2); self.cli("sign", "cup", "lamp", "--off"); self.assertEqual(style.signed(self.p)[0], 0); self.assertIn('"signature": "0 of 6', self.cli("plan").stdout)


    def test_mark_from_the_first_step(self):
        p = self.p; f = p.path("work", "l.json"); setup = p.path("work", "setup.json"); R = lambda n, **k: dict(name=n, desc="d", size=[1, 1, 1], group="G", **k); store.write_json(f, [R("Lamp", sign=True), R("Cup")])
        open(p.path("refs", "m.png"), "wb").write(b"x") if os.path.isdir(p.path("refs")) else (os.makedirs(p.path("refs")), open(p.path("refs", "m.png"), "wb").write(b"x")); refs.add(p, "m.png", use="sign")
        look = {"kind": "words", "words": "Warm", "sign": "A star", "signImages": ["m.png"]}; store.write_json(setup, {"look": look, "want": "list", "asked": 1}); self.cli("suggest", f, "--signature", "Something else"); s = store.read_json(setup); self.assertEqual(s["look"]["sign"], "A star"); self.assertTrue(s["rows"][0]["sign"])
        work.approve_list(p, "New", s["rows"], "models", look); g = style.read(self.p); self.assertIn("## Signature\n\n- A star\n- The mark is on the image `.asset-review/refs/m.png`", g); self.assertIn("## Look\n\nWarm", g)
        a = self.p.state()[0]; self.assertEqual(refs.of(self.p, a["lamp"]), ["m.png"]); self.assertEqual(refs.of(self.p, a["cup"]), []); self.assertNotIn("Signature", style.first({"kind": "words", "words": "Warm"}))
        store.write_json(setup, {"want": "list"}); style.write(self.p, "# Style guide\n"); self.cli("suggest", f, "--signature", "A  ring"); s = store.read_json(setup); self.assertEqual((s["look"]["sign"], s["rows"][0].get("sign")), ("A ring", True))


    def test_shapes_can_be_switched(self):
        p = self.p; G = "# Style guide\n\n## Look\n\nSoft light\n\n%s## Avoid\n\n- Noise\n"; n = {}
        for w in style.EDGES:
            style.write(p, G % ("## Shape\n\n- %s: shapes with rounded corners\n- Second\n\n" % w)); self.assertEqual(limits.edges(p), (w, "guide")); n[w] = limits.table(p)["now"]["medium"]
        self.assertTrue(n["Faceted"] < n["Mixed"] < n["Round"], n); style.set_edges(p, "Mixed"); self.assertIn("- Mixed: shapes with rounded corners\n- Second\n\n## Avoid", style.read(p)); self.assertRaises(Refused, style.set_edges, p, "Square")
        style.write(p, G % ""); style.set_edges(p, "Faceted"); self.assertIn("## Shape\n\n- Faceted\n\n## Avoid", style.read(p)); style.write(p, G % "## Shape\n\n- Everything is thick\n\n"); style.set_edges(p, "Round"); self.assertIn("## Shape\n\n- Round\n- Everything is thick\n\n## Avoid", style.read(p))
        style.set_edges(p, ""); self.assertIn("## Shape\n\n- Everything is thick\n\n## Avoid", style.read(p)); style.write(p, G % "## Shape\n\n- Round: thick parts\n- Second\n\n"); style.set_edges(p, ""); self.assertIn("## Shape\n\n- Thick parts\n- Second\n\n## Avoid", style.read(p)); self.assertNotEqual(limits.edges(p)[1], "guide"); style.set_edges(p, "Round")
        i = [x for x in style.view(p)["sections"] if x["title"] == "Shape"][0]; self.assertEqual(i["text"], "- Thick parts\n- Second"); style.set_section(p, i["i"], "- Thick parts, also legs\n- Second"); self.assertIn("- Round: thick parts, also legs\n- Second", style.read(p)); self.assertEqual(style.edges(p), "Round")
        n0 = len(style.changes(p)); done = any(a["status"] == "approved" for a in p.state()[0].values()); style.set_edges(p, "Mixed"); style.set_edges(p, "Faceted"); self.assertEqual(len(style.changes(p)), n0 + done); style.set_edges(p, "Round"); self.assertEqual(len(style.changes(p)), n0)


class Suggest(Base):
    def test_says_what_is_wrong(self):
        f = os.path.join(self.p.root, "l.json")
        for r, says in (({"name": "Stool", "size": [1, 1, 1]}, "Asset 2 (Stool) has no desc"), ({"desc": "x"}, "Asset 2 has no name and no size"), ({"name": "Stool", "desc": "x", "size": [1, 2]}, "Asset 2 (Stool) needs a size of three numbers"), ({"name": "Stool", "desc": "x", "size": [1, 2, "3 m"]}, "three numbers"), ("Stool", "Asset 2 has no name")):
            store.write_json(f, [row("Bench"), r]); out = self.cli("suggest", f); self.assertEqual(out.returncode, 1); self.assertIn(says, out.stderr); self.assertNotIn("Traceback", out.stderr)

    def test_command_for_agents(self):
        import propyard; from unittest import mock; self.assertIn("python", self.cli("brief", "Furniture").stdout.split("Command: `")[1][:12])
        for name, has, want in (("nt", {}, "python"), ("posix", {"python": sys.executable}, "python"), ("posix", {"python3": sys.executable}, "python3"), ("posix", {}, propyard.shlex.quote(sys.executable)), ("posix", {"python": "/usr/bin/python2"}, propyard.shlex.quote(sys.executable))):
            with mock.patch.object(propyard.shutil, "which", has.get), mock.patch.object(propyard.os, "name", name): got = propyard.python()
            self.assertEqual(got, want)


class Lines(Base):
    def test_denied_lines_stay_off(self):
        for t in ("No thick black outlines", "No dark comic lines", "Without thick dark outlines", "Never use black outlines", "Don't draw dark lines", "Don’t draw dark lines", "Not a cartoon", "Soft edges instead of black outlines", "Avoid comic or cartoon looks", "Calm shapes. No visible dark lines."): self.assertNotEqual(limits.said(t), "all", t)
        for t in ("Not realistic, a cartoon", "No textures, thick black outlines", "No gradients but dark outlines", "No noise.\nBold comic style", "Not only dark lines", "Nothing realistic: hand-drawn", "Knot wood with dark outlines"): self.assertEqual(limits.said(t), "all", t)
        for t in ("Cartoon look, no outlines", "Comic style without thick black outlines", "No outlines. Hand-drawn", "Cartoon, don't draw any lines"): self.assertEqual(limits.said(t), "none", t)
        for t in ("Cartoon look", "Cartoon, no straight lines", "No outlines inside, thick dark outlines around"): self.assertEqual(limits.said(t), "all", t)
        self.assertEqual(limits.said("Clean panels"), "")

    def test_guide_without_outlines_wins_over_images(self):
        p = self.p; refs.add(p, "a.png", use="style"); refs.save_brief(p, "a.png", {"title": "A", "facts": [["Edges", "Round"], ["Lines", "Thick dark outlines"]]}); self.assertEqual(limits.lines(p)[0], "all"); self.assertEqual(clash.found(p), [])
        style.write(p, "# Style guide\n\n## Look\n\nCartoon look, no outlines\n"); self.assertEqual(limits.lines(p)[0], "none"); self.assertEqual([c["key"] for c in clash.found(p)], ["lines"])
        clash.settle(p, "lines", "images"); self.assertEqual(limits.lines(p)[0], "all"); self.assertEqual(clash.found(p), [])

    def test_who_decides(self):
        p = self.p; G = lambda t: style.write(p, "# Style guide\n\n## Look\n\n%s\n" % t)
        for t, w in (("Bold comic style", "all"), ("Thick dark outlines", "all"), ("Clean panels, bold colours", "none"), ("Realistic, no comic lines", "none"), ("Painted without outlines", "none"), ("Clear lines and calm shapes", "none")): G(t); self.assertEqual(limits.lines(p)[0], w, t)
        G("Bold comic style"); limits.set_lines(p, "none"); self.assertEqual(limits.lines(p), ("none", "project")); limits.set_lines(p, "inner", "chair"); self.assertEqual(limits.lines(p, p.state()[0]["chair"]), ("inner", "asset")); self.assertIn("Comic lines: inner", self.cli("brief", "Furniture", "--only", "chair").stdout)
        self.assertRaises(Refused, limits.set_lines, p, "some"); self.assertIn("with all lines", self.cli("lines", "all").stdout); self.assertIn("with all lines", self.cli("lines", "auto", "chair").stdout); self.assertNotIn("lines", self.p.state()[0]["chair"])


class Clash(Base):
    def test_images_against_guide(self):
        p = self.p; style.write(p, "# Style guide\n\n## Look\n\nWarm\n\n## Shape\n\n- Faceted: flat\n"); self.assertEqual(clash.found(p), []); refs.add(p, "a.png", use="style"); self.assertEqual(clash.found(p), [])
        refs.save_brief(p, "a.png", {"title": "A", "facts": [["Edges", "Round, soft curves"], ["Lines", "Thick dark outlines"]]}); c = clash.found(p); self.assertEqual([(x["about"], x["images"], x["guide"], x["settled"]) for x in c], [("Shape", "Round shapes", "Faceted", False)])
        b = self.cli("brief", "Furniture", "--only", "chair").stdout; self.assertIn("- Shape: the style images show round shapes, the style guide says Faceted. **Follow the style guide.**", b); self.assertIn("images_and_guide_differ", self.cli("plan").stdout)
        clash.settle(p, c[0]["key"], "guide"); self.assertTrue(clash.found(p)[0]["settled"]); self.assertNotIn("images_and_guide_differ", self.cli("plan").stdout); self.assertIn("round shapes", self.cli("brief", "Furniture", "--only", "chair").stdout)
        style.set_edges(p, "Mixed"); c = clash.found(p)[0]; self.assertFalse(c["settled"]); clash.settle(p, c["key"], "images"); self.assertEqual(style.edges(p), "Round"); self.assertEqual(clash.found(p), [])
        p.configure(lines="none"); self.assertEqual(clash.found(p)[0]["about"], "Comic lines"); clash.settle(p, "lines", "images"); self.assertEqual(p.config()["lines"], "all"); self.assertEqual(clash.found(p), [])
        self.assertEqual(self.cli("clash", "Wood colour", "--images", "Pale honey wood", "--guide", "Dark oak").returncode, 0); c = clash.found(p)[0]; self.assertRaises(Refused, clash.settle, p, "nonsense", "guide"); clash.settle(p, c["key"], "images"); self.assertEqual(clash.found(p), []); store.write_json(p.path("work", "style.json"), {"t": 9e9})
        e = next(x for x in work.inbox(p) if x["type"] == "style_changed"); self.assertEqual(e["follow_the_images"], [{"about": "Wood colour", "images": "Pale honey wood", "guide": "Dark oak"}]); self.assertEqual(clash.handed_over(p), [])


class Classes(Base):
    def test_own_classes(self):
        import limits; p = self.p; a = lambda: self.p.state()[0]["chair"]; f = p.path("work", "c.json"); store.write_json(f, [{"name": "Small props", "limit": 5000, "texture": 1024}, {"name": "Kit walls", "note": "Fits the grid", "limit": 8000}, {"name": "Houses", "limit": 60000, "texture": 4096, "far": [.45, .21]}])
        self.assertEqual(self.cli("classes", f).returncode, 0); self.assertEqual(limits.kinds(p), ("small-props", "kit-walls", "houses")); self.assertEqual(limits.of(p, a()), 8000); self.assertEqual(limits.spec(p, a()), {"texture": 2048, "far": []})
        self.assertNotEqual(self.cli("kind", "chair", "figure").returncode, 0); self.assertEqual(self.cli("kind", "chair", "houses").returncode, 0); self.assertEqual((limits.of(p, a()), limits.spec(p, a())), (60000, {"texture": 4096, "far": [.45, .21]})); t = self.cli("brief", "Furniture", "--only", "chair").stdout; self.assertIn("at most 60,000", t); self.assertIn("4096 pixels. 2 simpler", t)
        for bad in ([{"id": "a", "name": "A", "limit": 1}], [{"id": "a", "name": "A", "limit": 100, "far": [.2, .5]}], [{"id": "a", "name": "A", "limit": 100}] * 2, [{"id": "a", "name": "", "limit": 100}], [{"id": "a", "name": "A", "limit": 100, "texture": 1000}]):
            with self.assertRaises(Refused): p.configure(classes=bad)
        self.assertEqual(self.cli("classes", "--reset").returncode, 0); self.assertEqual(limits.kinds(p), limits.KINDS)
    def test_simpler_versions_are_delivered(self):
        p = self.p; work.build(p, "chair"); [open(os.path.join(p.folder("chair", 1), "model-%d.glb" % i), "wb").write(b"%d" % i) for i in (1, 2)]; p.add("submit", "chair"); p.add("checked", "chair", ok=True); work.decide(p, "approve", "chair"); d = os.path.join(p.root, "assets"); self.assertEqual(sorted(os.listdir(d)), ["chair.glb", "chair_LOD1.glb", "chair_LOD2.glb"]); work.decide(p, "undo", "chair"); self.assertEqual(os.listdir(d), [])


class Older(Base):
    def test_style_moves_on(self):
        p = self.p; import style; old = lambda a: style.older(self.p.state()[0][a], style.changes(p)); self.ready(); work.decide(p, "approve", "chair"); self.assertEqual(old("chair"), []); r = self.cli("restyle", "Rounder shapes"); self.assertIn("older style: Chair", r.stdout, r.stderr); self.assertEqual(old("chair"), ["Rounder shapes"]); self.assertEqual(old("dark"), [])
        work.build(p, "dark"); p.add("submit", "dark"); self.assertEqual(self.cli("check", "dark", "ok").returncode, 0)  # the only finished one is out of date
        self.assertTrue(json.loads(self.cli("nearest", "dark").stdout)[0]["older_style"]); work.decide(p, "keep_style", "chair"); self.assertEqual(old("chair"), []); self.cli("restyle", "Thicker lines"); self.assertEqual(old("chair"), ["Thicker lines"])
        with self.assertRaises(Refused): work.decide(p, "keep_style", "dark")
        self.assertNotEqual(self.cli("restyle", " ").returncode, 0); work.decide(p, "change", "chair", text="new style"); self.assertEqual(old("chair"), [])
    def test_style_is_compared(self):
        p = self.p; self.ready(); work.decide(p, "approve", "chair"); work.build(p, "dark"); p.add("submit", "dark"); r = self.cli("check", "dark", "ok"); self.assertNotEqual(r.returncode, 0); self.assertIn("--with chair", r.stderr); r = self.cli("fit", "dark", "Style", "chair", "ok", "Equally round", "--shapes", "Even faces"); self.assertIn("no picture", r.stderr); store.write_json(os.path.join(p.folder("dark", 1), "beside.json"), ["chair"]); self.assertIn("--shapes", self.cli("fit", "dark", "Style", "chair", "ok", "Equally round").stderr); self.assertEqual(self.cli("fit", "dark", "Style", "chair", "ok", "Equally round", "--shapes", "Even faces").returncode, 0); self.assertEqual(self.st("dark")["fit"][0]["note"], "Equally round. Even faces"); self.assertEqual(self.cli("check", "dark", "ok").returncode, 0, r.stderr)
    def test_switched_off(self):
        p = self.p; p.configure(fit=False); self.ready(); work.decide(p, "approve", "chair"); work.build(p, "dark"); p.add("submit", "dark"); self.assertEqual(self.cli("check", "dark", "ok").returncode, 0)


class NewKinds(Base):
    def test_guide_comes_first(self):
        p = self.p; self.ready(); self.assertNotIn("style_guide_first", self.cli("plan").stdout); work.decide(p, "approve", "chair"); work.approve_list(p, "", [{"name": "Tree", "desc": "Old oak", "size": [3, 3, 4], "group": "Plants"}], add=True)
        self.assertEqual(json.loads(self.cli("plan").stdout)["style_guide_first"]["assets"][-1], "tree"); r = self.cli("brief", "Plants"); self.assertNotEqual(r.returncode, 0); self.assertIn("covers", r.stderr)
        self.assertEqual(self.cli("covers", "--rule", "Plants: full, even clumps").returncode, 0); g = open(p.path("STYLE.md"), encoding="utf-8").read(); self.assertIn("## Shape", g); self.assertIn("- Plants: full, even clumps", g); r = self.cli("brief", "Plants"); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("full, even clumps", r.stdout); self.assertNotIn("style_guide_first", self.cli("plan").stdout)


class Fit(Base):
    def test_fit(self):
        self.ready(); work.decide(self.p, "approve", "chair"); work.build(self.p, "dark"); self.assertEqual([o["id"] for o in json.loads(self.cli("nearest", "dark").stdout)], ["chair"]); self.assertEqual(self.cli("fit", "dark", "Wood", "chair", "off", "Too red").returncode, 0); self.assertNotEqual(self.cli("fit", "dark", "Wood", "broken", "ok", "x").returncode, 0); self.assertEqual(self.st("dark")["fit"][0]["ok"], False); self.cli("fit", "dark", "Wood", "chair", "ok", "Good"); self.assertEqual(len(self.st("dark")["fit"]), 1)


if __name__ == "__main__": unittest.main()
