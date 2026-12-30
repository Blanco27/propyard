"""The user's own models as assets: open, change, replace the original, put it back. With a stand-in for Blender."""
import json, os, time, unittest
from test_work import Base, row
from test_server import Web
import known, own, store, work
from unittest import mock
from store import Refused


def with_models(p, files):
    d = os.path.join(p.root, "Models"); os.makedirs(d, exist_ok=True)
    for n, text in files.items(): open(os.path.join(d, n), "wb").write(text)
    out = known.read(p, "Models"); return d, out
read = lambda f: open(f, "rb").read()


class Own(Base):
    names = ("Chair",)

    def setUp(self):
        super().setUp(); self.d, _ = with_models(self.p, {"Anvil.glb": b"anvil", "Rig.glb": b"bones", "Old.blend": b"blend", "Lamp.fbx": b"lamp"}); self.f = os.path.join(self.d, "Anvil.glb")

    def adopt(self, kid="anvil", text="No hammer"):
        a = own.adopt(self.p, kid, text); work.decide(self.p, "change", a, text=text); return a
    def finish(self, a):
        open(self.p.path("scripts", a + ".py"), "w").close(); work.build(self.p, a); self.p.add("submit", a); self.p.configure(fit=False); self.p.add("checked", a, ok=True); work.decide(self.p, "approve", a)

    def test_looking_changes_nothing(self):
        before = json.dumps(self.p.list()); m = {x["id"]: x for x in known.models(self.p)}; self.assertEqual((m["anvil"]["file"], m["anvil"]["bytes"], m["rig"]["loses"]), ("Models/Anvil.glb", 5, ["a skeleton"])); own.look(self.p, "anvil"); self.assertEqual(json.dumps(self.p.list()), before); self.assertEqual(read(self.f), b"anvil")

    def test_first_wish(self):
        for bad in ("", "  "):
            with self.assertRaises(Refused): own.adopt(self.p, "anvil", bad)
        a = self.adopt(); s = self.st(a); self.assertEqual((s["status"], len(store.built(s)), store.built(s)[0]["own"], s["group"], store.this_round(s)), ("changes", 1, True, "Furniture", [])); self.assertNotIn("anvil", [m["id"] for m in known.models(self.p)]); self.assertEqual(own.adopt(self.p, "anvil", "again"), a); self.assertEqual(read(self.f), b"anvil")
        e = [x for x in work.inbox(self.p) if x["type"] == "change"][0]; self.assertEqual((e["asset"], e["own_model"], e["group"]), (a, "Models/Anvil.glb", "Furniture"))
        b = self.cli("brief", "Furniture", "--only", a).stdout; self.assertIn("kit.original()", b); self.assertIn("Piece 1", b); self.assertIn("anvil.py", b)

    def test_a_namesake_changes_nothing(self):
        a = self.adopt(); os.makedirs(os.path.join(self.d, "A")); new = os.path.join(self.d, "A", "Anvil.glb"); open(new, "wb").write(b"other anvil"); known.read(self.p, "Models")
        at = {n["file"]: n["id"] for n in known.names(self.p)}; self.assertEqual((at[self.f], at[new]), ("anvil", "anvil-2")); b = self.adopt("anvil-2", "Blue"); self.assertNotEqual(a, b)
        self.assertEqual((self.st(a)["origin"]["file"], self.st(b)["origin"]["file"]), ("Models/Anvil.glb", "Models/A/Anvil.glb")); self.assertEqual(self.st(a)["thread"][-1]["text"], "No hammer"); self.assertEqual(read(os.path.join(self.p.folder(b, 1), "model.glb")), b"glTFother anvil")
        with mock.patch.object(known, "_read") as again: known.read(self.p, "Models"); again.assert_not_called()

    def test_ids_stay_without_an_asset(self):
        os.makedirs(os.path.join(self.d, "A")); new = os.path.join(self.d, "A", "Rig.glb"); open(new, "wb").write(b"x"); known.read(self.p, "Models"); self.assertEqual({n["file"]: n["id"] for n in known.names(self.p)}[new], "rig-2")
        os.remove(os.path.join(self.d, "Rig.glb")); known.read(self.p, "Models"); self.assertEqual({n["file"]: n["id"] for n in known.names(self.p)}[new], "rig-2"); self.assertEqual(len({n["id"] for n in known.names(self.p)}), 4)

    def test_ids_that_moved_before(self):
        """Older versions gave the id of an asset's original to another file."""
        a = self.adopt(); os.makedirs(os.path.join(self.d, "A")); new = os.path.join(self.d, "A", "Anvil.glb"); open(new, "wb").write(b"other anvil"); known.read(self.p, "Models")
        turn = {"anvil": "anvil-2", "anvil-2": "anvil"}
        for f in ("all.json", "index.json"): f = known.folder(self.p, f); store.write_json(f, [{**n, "id": turn.get(n["id"], n["id"])} for n in store.read_json(f)])
        self.assertEqual(own.adopt(self.p, "anvil-2", "x"), a); self.assertNotEqual(own.adopt(self.p, "anvil", "x"), a)
        d = self.p.list(); d["assets"] = [r for r in d["assets"] if r["id"] in (a, "chair")]; store.write_json(self.p.path("lists", d["id"] + ".json"), d); known.read(self.p, "Models"); self.assertEqual({n["file"]: n["id"] for n in known.names(self.p)}[self.f], "anvil")

    def test_spots_are_where_the_file_has_them(self):
        a = own.adopt(self.p, "anvil", "", [{"note": "here"}]); work.decide(self.p, "change", a, pins=[{"n": 1, "x": .1, "y": .2, "z": .3, "note": "here"}]); self.assertIn("x 1.10, y 1.70, z 0.20", self.cli("brief", "Furniture", "--only", a).stdout)

    def test_photos_belong_to_the_original(self):
        a = self.adopt(); open(self.p.path("scripts", a + ".py"), "w").close(); work.build(self.p, a); own.shots(self.p, a); self.assertEqual([c["photos"] for c in store.built(self.st(a))], [8, 8]); self.assertEqual(self.st(a)["step"], "write")

    def test_replace_and_back(self):
        a = self.adopt()
        with self.assertRaisesRegex(Refused, "approved"): own.replace(self.p, a)
        self.finish(a); self.assertEqual(read(self.f), b"anvil"); self.assertTrue(own.home(self.st(a))); own.replace(self.p, a); new = read(os.path.join(self.p.folder(a, 2), "model.glb")); o = self.st(a)["origin"]
        self.assertEqual(read(self.f), new); self.assertEqual(read(os.path.join(self.p.root, o["replaced"]["copy"])), b"anvil"); self.assertFalse(own.home(self.st(a))); self.assertEqual(os.listdir(self.d).count("Anvil.glb"), 1); self.assertEqual([f for f in os.listdir(self.d) if "propyard" in f], [])
        own.put_back(self.p, a); self.assertEqual(read(self.f), b"anvil"); self.assertTrue(own.home(self.st(a))); own.watch(self.p, a); self.assertEqual(self.st(a)["origin"].get("state", ""), "")
        with self.assertRaises(Refused): own.put_back(self.p, a)

    def test_changed_by_somebody_else(self):
        a = self.adopt(); open(self.f, "wb").write(b"newer anvil"); own.watch(self.p, a); self.assertEqual(self.st(a)["origin"]["state"], "changed"); self.finish(a); own.replace(self.p, a); self.assertEqual(read(os.path.join(self.p.root, self.st(a)["origin"]["replaced"]["copy"])), b"newer anvil")
        open(self.f, "wb").write(b"third"); own.watch(self.p, a); self.assertEqual(self.st(a)["origin"]["state"], "changed")
        with self.assertRaisesRegex(Refused, "was changed after"): own.put_back(self.p, a)
        self.assertEqual(read(self.f), b"third")

    def test_undo_refused_changes_nothing(self):
        a = self.adopt(); self.finish(a); own.replace(self.p, a); open(self.f, "wb").write(b"third"); ok = self.st(a)["approved"]
        with self.assertRaisesRegex(Refused, "was changed after"): work.decide(self.p, "undo", a)
        s = self.st(a); self.assertEqual((s["status"], s["approved"], os.path.exists(os.path.join(self.p.root, ok["file"]))), ("approved", ok, True))

    def test_a_copied_path_has_quotes(self): self.assertEqual(len(known.read(self.p, '"%s"' % self.d)[0]), 4)

    def test_second_version_keeps_the_first_copy(self):
        a = self.adopt(); self.finish(a); own.replace(self.p, a); work.decide(self.p, "change", a, text="wider"); self.finish(a); self.assertEqual(self.st(a)["approved"]["build"], 3); own.replace(self.p, a); r = self.st(a)["origin"]["replaced"]; self.assertEqual((r["build"], read(os.path.join(self.p.root, r["copy"]))), (3, b"anvil")); self.assertEqual(os.listdir(self.p.path("originals", a)), ["Anvil.glb"]); own.put_back(self.p, a); self.assertEqual(read(self.f), b"anvil")

    def test_fbx_brings_pictures(self):
        f, pic = os.path.join(self.d, "Lamp.fbx"), os.path.join(self.d, "Lamp_Color.png"); open(pic, "wb").write(b"mine"); a = self.adopt("lamp"); self.finish(a); own.replace(self.p, a); self.assertTrue(read(f).startswith(b"FBX")); self.assertEqual(read(pic), b"RIFF"); own.put_back(self.p, a); self.assertEqual((read(f), read(pic)), (b"lamp", b"mine"))

    def test_blend_stays(self):
        a = self.adopt("old"); self.finish(a)
        with self.assertRaisesRegex(Refused, "can't write .blend"): own.replace(self.p, a)
        self.assertEqual(read(os.path.join(self.d, "Old.blend")), b"blend")

    def test_drop(self):
        a = self.adopt(); self.finish(a); own.replace(self.p, a); made = os.path.join(self.p.root, self.st(a)["approved"]["file"]); self.assertTrue(os.path.exists(made)); work.decide(self.p, "remove", a); self.assertEqual(read(self.f), b"anvil"); self.assertFalse(os.path.exists(made)); self.assertNotIn(a, self.p.state()[0]); self.assertIn("anvil", [m["id"] for m in known.models(self.p)])
        b = self.adopt(); self.assertNotEqual(a, b); self.assertEqual(len(store.built(self.st(b))), 1)

    def test_undo_brings_the_original_back(self):
        a = self.adopt(); self.finish(a); own.replace(self.p, a); work.decide(self.p, "undo", a); self.assertEqual(read(self.f), b"anvil"); self.assertEqual(self.st(a)["status"], "review")

    def test_same_name_in_the_target_folder(self):
        os.makedirs(os.path.join(self.p.root, "assets")); mine = os.path.join(self.p.root, "assets", "Chair.glb"); open(mine, "wb").write(b"mine"); self.ready(); work.decide(self.p, "approve", "chair"); self.assertEqual(read(mine), b"mine"); self.assertEqual(self.st()["approved"]["file"], "assets/chair-2.glb")

    def test_open(self):
        open(self.f, "wb").write(b"anvil, but longer"); own.look(self.p, "anvil"); k = own.entry(self.p, "anvil"); self.assertEqual((k["state"], k["tris"]), ("changed", 1217)); os.remove(self.f); own.look(self.p, "anvil"); self.assertEqual(own.entry(self.p, "anvil")["state"], "gone"); self.assertTrue(os.path.exists(known.folder(self.p, "anvil", "model.glb")))
        a = self.adopt(); self.finish(a)
        with self.assertRaisesRegex(Refused, "isn't there any more"): own.replace(self.p, a)
        g = os.path.join(self.d, "Rig.glb"); open(g, "wb").write(b"no more"); own.look(self.p, "rig"); self.assertEqual(own.entry(self.p, "rig")["state"], "broken"); self.assertTrue(os.path.exists(known.folder(self.p, "rig", "model.glb")))

    def test_original_is_never_tidied(self):
        a = self.adopt(); self.finish(a); work.tidy(self.p, -1); self.assertTrue(os.path.exists(os.path.join(self.p.folder(a, 1), "model.glb")))

    def test_no_test_pieces(self):
        work.approve_list(self.p, "Many", [row("A%d" % i) for i in range(9)]); first = store.tests(self.p.state()[0]); self.assertEqual(len(first), 3); self.adopt(); self.assertEqual(store.tests(self.p.state()[0]), first)

    def test_more_assets_join(self):
        a = self.adopt(); work.approve_list(self.p, "", [row("Table")], add=True); self.assertEqual(self.p.state()[0][a]["origin"]["known"], "anvil")


class Groups(Base):
    names = ("Chair", "Stool", "Bed")
    order = lambda self: work.groups(self.p.list())

    def test_move(self):
        self.ready(); work.set_group(self.p, "chair", "Hall"); self.assertEqual(self.order(), ["Furniture", "Hall"]); self.assertTrue(work.script_for(self.p, self.st()).endswith("furniture.py")); self.assertNotIn("script", self.st("stool")); work.set_group(self.p, "stool", " hall "); self.assertEqual(self.st("stool")["group"], "Hall")
        with self.assertRaisesRegex(Refused, "The user put"): work.set_group(self.p, "stool", "Kitchen", by="claude")
        self.assertEqual(self.cli("group", "bed", "Bedroom").returncode, 0); self.assertEqual(self.st("bed")["group"], "Bedroom"); work.set_group(self.p, "bed", "Barn")
        with self.assertRaises(Refused): work.set_group(self.p, "bed", "  ")

    def test_rename_and_join(self):
        import refs
        os.makedirs(self.p.path("refs"), exist_ok=True); refs.add(self.p, "a.png", "group", "furniture", "room"); work.rename_group(self.p, "Furniture", "Seats"); self.assertEqual(self.order(), ["Seats"]); self.assertEqual(refs.load(self.p)["a.png"]["id"], "seats"); work.set_group(self.p, "bed", "Beds"); work.rename_group(self.p, "Beds", "seats"); self.assertEqual(self.order(), ["Seats"]); work.rename_group(self.p, "Seats", "SEATS"); self.assertEqual(self.order(), ["SEATS"])
        with self.assertRaises(Refused): work.rename_group(self.p, "Nothing", "x")

    def test_order_stays(self):
        work.set_group(self.p, "stool", "B"); work.set_group(self.p, "bed", "C"); work.set_group(self.p, "chair", "C"); self.assertEqual(self.order(), ["B", "C"]); work.approve_list(self.p, "", [row("Lamp", "B")], add=True); self.assertEqual(self.order(), ["B", "C"])


class Page(unittest.TestCase):
    setUp, tearDown, ask, post = Web.setUp, Web.tearDown, Web.ask, Web.post

    def test_from_the_page(self):
        d, _ = with_models(self.p, {"Anvil.glb": b"anvil"}); s = lambda: json.loads(self.ask("GET", "/api/state")[1]); self.assertEqual(s()["mine"][0]["file"], "Models/Anvil.glb"); self.assertEqual(self.post("/api/open-model", {"model": "anvil"})[0], 200); self.assertEqual(self.post("/api/event", {"type": "question", "asset": "own:anvil", "text": "x"})[0], 409); self.assertEqual(self.post("/api/event", {"type": "change", "asset": "own:anvil", "text": ""})[0], 409)
        c, r = self.post("/api/event", {"type": "change", "asset": "own:anvil", "text": "No hammer"}); self.assertEqual((c, json.loads(r)["asset"]), (200, "anvil")); x = s(); self.assertEqual(x["mine"], []); a = x["assets"][-1]; self.assertEqual((a["origin"]["file"], a["status"], x["list"]["groups"]), ("Models/Anvil.glb", "changes", ["Furniture"])); self.assertEqual(self.ask("GET", "/files/room/anvil/1/model.glb")[1], b"glTFanvil")
        for _ in range(50):
            if self.p.state()[0]["anvil"]["clips"][0]["photos"]: break
            time.sleep(.1)
        self.assertEqual(self.ask("GET", "/files/room/anvil/1/photo-3.webp")[0], 200); self.assertEqual(self.post("/api/event", {"type": "replace", "asset": "anvil"})[0], 409); self.assertEqual(self.post("/api/event", {"type": "adopt", "asset": "chair"})[0], 409)
        self.assertEqual(self.post("/api/group", {"asset": "chair", "group": "Hall"})[0], 200); self.assertEqual(self.post("/api/group-name", {"from": "Hall", "to": "Kitchen"})[0], 200); self.assertIn("Kitchen", s()["list"]["groups"]); self.assertEqual(self.post("/api/event", {"type": "remove", "asset": "anvil"})[0], 200); self.assertEqual(len(s()["mine"]), 1)


del Web, Base  # their own tests run in their own files
if __name__ == "__main__": unittest.main()
