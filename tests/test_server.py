import http.client, json, os, sys, tempfile, threading, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "core"))
import server, store, work
from test_work import FAKE, row
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


class Web(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); p = store.Project(self.tmp.name); p.configure(blender=FAKE); work.approve_list(p, "Room", [row("Chair"), row("Lamp")]); os.makedirs(p.path("scripts")); open(p.path("scripts", "furniture.py"), "w").close(); self.p = p
        self.page = tempfile.TemporaryDirectory(); server.PAGE = self.page.name; open(os.path.join(self.page.name, "index.html"), "w").write("<b>%TOKEN%</b>")
        self.srv, self.site = server.make(self.tmp.name, [0]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self): self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup(); self.page.cleanup()

    def ask(self, method, path, body=None, host=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", self.site.port, timeout=30); head = {"Host": host or "127.0.0.1:%d" % self.site.port}; head.update({k.replace("_", "-"): v for k, v in h.items()})
        c.request(method, path, json.dumps(body) if isinstance(body, (dict, list)) else body, head); r = c.getresponse(); d = r.read(); c.close(); return r.status, d

    def post(self, path, body, **h): return self.ask("POST", path, body, **{"X_Propyard": self.site.token, **h})
    def ready(self): work.build(self.p, "chair"); self.p.add("submit", "chair"); self.p.add("checked", "chair", ok=True)

    def test_fbx_in_use_is_tried_again(self):
        def until(f):
            for _ in range(100):
                if f(self.p.state()[0]["chair"].get("approved") or {}): return True
                time.sleep(.1)
        approve = {"type": "approve", "asset": "chair"}; self.p.configure(format="fbx"); fbx = os.path.join(self.p.root, "assets", "chair.fbx"); wait = server.AGAIN; server.AGAIN = .3; self.addCleanup(setattr, server, "AGAIN", wait)
        self.ready(); self.assertEqual(self.post("/api/event", approve)[0], 200); self.assertTrue(until(lambda ok: ok.get("fbx") == "done")); old = open(fbx, "rb").read()
        self.assertEqual(self.post("/api/event", {"type": "change", "asset": "chair", "text": "x"})[0], 200); self.ready(); os.chmod(fbx, 0o444)  # can't be written, like a file that is open elsewhere
        self.assertEqual(self.post("/api/event", approve)[0], 200); self.assertTrue(until(lambda ok: ok.get("held"))); self.assertEqual(open(fbx, "rb").read(), old)
        os.chmod(fbx, 0o644); self.assertTrue(until(lambda ok: ok.get("fbx") == "done")); self.assertNotEqual(open(fbx, "rb").read(), old); self.assertTrue(until(lambda ok: self.site.later is None))

    def test_page_and_state(self):
        self.assertIn(self.site.token.encode(), self.ask("GET", "/")[1]); d = json.loads(self.ask("GET", "/api/state")[1]); self.assertEqual([a["id"] for a in d["assets"]], ["chair", "lamp"]); self.assertIn("write", d["typical"]["new"])

    def test_strangers(self):
        self.assertEqual(self.ask("GET", "/", host="evil.example")[0], 403); self.assertEqual(self.ask("GET", "/api/state", host="evil.example:%d" % self.site.port)[0], 403); e = {"type": "remove", "asset": "chair"}
        self.assertEqual(self.ask("POST", "/api/event", e)[0], 403); self.assertEqual(self.post("/api/event", e, Origin="http://evil.example")[0], 403); self.assertEqual(self.ask("POST", "/api/event", e, X_Propyard="wrong")[0], 403); self.assertEqual(self.post("/api/event", e, Origin="http://127.0.0.1:%d" % self.site.port)[0], 200)

    def test_no_other_files(self):
        self.ready(); open(self.p.path("refs.txt"), "w").write("secret")
        for u in ("/files/room/chair/1/model.blend", "/files/room/chair/1/../../../../config.json", "/files/room/chair/1/%2e%2e%2fcheck.json", "/refs/../config.json", "/refs/%2e%2e/config.json", "/refs/..", "/../core/store.py", "/%2e%2e/index.html", "/config.json", "/refs/.hidden", "/files/room/chair/1/check.json"): self.assertEqual(self.ask("GET", u)[0], 404, u)
        for f in ("model.glb", "thumb.webp", "photo-7.webp"): self.assertEqual(self.ask("GET", "/files/room/chair/1/" + f)[0], 200, f)

    def test_decisions(self):
        self.assertEqual(self.post("/api/event", {"type": "approve", "asset": "chair"})[0], 409); self.ready(); s, d = self.post("/api/event", {"type": "change", "asset": "chair", "text": " wider ", "pins": [dict(x=.1, y=.2, z=.3, n=1, note="a", cam=[1, 2, 3], evil="x")]}); self.assertEqual(s, 200, d); m = self.p.state()[0]["chair"]["thread"][-1]; self.assertEqual(m["text"], "wider"); self.assertNotIn("evil", m["pins"][0])
        self.assertEqual(self.post("/api/event", {"type": "checked", "asset": "chair", "ok": True})[0], 409); self.assertEqual(self.post("/api/event", {"type": "change"})[0], 400); self.assertEqual(self.post("/api/event", b"nonsense")[0], 400)

    def test_settings(self):
        self.assertEqual(self.post("/api/settings", {"max": 5, "theme": "dark"})[0], 200); self.assertEqual(self.p.config()["max"], 5)
        for bad in ({"max": 0}, {"max": True}, {"color": "red;"}, {"theme": "x"}, {"height": 99}, {"other": 1}): self.assertEqual(self.post("/api/settings", bad)[0], 409, bad)
        s, d = self.post("/api/settings", {"blender": "/nowhere"}); self.assertFalse(json.loads(d)["ok"])

    def test_images(self):
        s, d = self.post("/api/refs", PNG, X_Name="My%20B%C3%A4r.PNG"); self.assertEqual(json.loads(d)["name"], "my-baer.png"); self.assertEqual(json.loads(self.post("/api/refs", PNG, X_Name="../../my-baer.png")[1])["name"], "my-baer-2.png"); self.assertEqual(self.ask("GET", "/refs/my-baer.png")[1], PNG); self.assertEqual(self.post("/api/refs", b"<svg onload=x>")[0], 409)
        c = http.client.HTTPConnection("127.0.0.1", self.site.port); c.putrequest("POST", "/api/refs"); c.putheader("X-Propyard", self.site.token); c.putheader("Content-Length", "30000000"); c.endheaders(); self.assertEqual(c.getresponse().status, 413); c.close()

    def test_wakes_when_something_changes(self):
        for _ in range(40):
            if self.site.blender["ok"] is not None: break
            time.sleep(.1)
        m = json.loads(self.ask("GET", "/api/state")[1])["mark"]; from urllib.parse import quote; out = []
        t = threading.Thread(target=lambda: out.append((time.time(), json.loads(self.ask("GET", "/api/state?seen=" + quote(m))[1])))); t.start(); time.sleep(.8); self.assertEqual(out, []); now = time.time(); self.p.add("start", "lamp"); t.join(5); self.assertLess(out[0][0] - now, 1); self.assertEqual(out[0][1]["assets"][1]["status"], "building")

    def test_first_start(self):
        self.post("/api/setup", {"idea": "castle", "want": "list"}); w = [e for e in work.inbox(self.p) if e["type"] == "suggest_list"]; self.assertEqual(w[0]["idea"], "castle"); s, d = self.post("/api/list", {"title": "Hall", "rows": [row("Bench")], "use": "models", "look": {"kind": "words", "words": "bright"}}); self.assertEqual(s, 200, d); self.assertEqual(self.p.config()["current"], "hall"); self.assertIn("bright", open(self.p.path("STYLE.md")).read()); self.assertEqual(self.post("/api/list", {"title": "x", "rows": [{"name": "a"}]})[0], 409)

    def test_images_of_a_look_not_taken_go(self):
        up = lambda n, use="style": json.loads(self.post("/api/refs", PNG, X_Name=n, X_For="project%3A", X_Use=use)[1])["name"]; there = lambda: sorted(store.read_json(self.p.path("refs", "refs.json"), {})); own = up("own.png"); a, b, s = up("a.png"), up("b.png"), up("s.png", "sign")
        words = {"kind": "words", "words": "Faceted low-poly", "signImages": [s]}; save = lambda look, imgs: self.assertEqual(self.post("/api/setup", {"idea": "x", "look": look, "keep": {"imgs": imgs}})[0], 200); go = lambda look: self.assertEqual(self.post("/api/list", {"title": "Hall", "rows": [row("Bench")], "use": "models", "look": look})[0], 200)
        save(words, [a, b]); self.assertEqual(len(there()), 4); go(words); self.assertEqual(there(), [own, s]); self.assertFalse(os.path.exists(self.p.path("refs", a)))
        a, b = up("a.png"), up("b.png"); save({"kind": "images", "images": [a]}, [a]); go({"kind": "images", "images": [a]}); self.assertIn(a, there()); self.assertIn(b, there())
        c = up("c.png"); save({"kind": "images", "images": [c]}, [c]); self.assertEqual(self.post("/api/setup", {"drop": True})[0], 200); self.assertEqual(there(), sorted([own, s, a, b]))

    def test_missing_files_are_asked_for(self):
        get = lambda: json.loads(self.ask("GET", "/api/state")[1]); glb = os.path.join(self.p.root, "assets", "chair.glb"); fmt = lambda f: self.assertEqual(self.post("/api/settings", {"format": f})[0], 200); make = lambda on: json.loads(self.post("/api/missing", {"make": on})[1])
        fmt("fbx"); self.ready(); self.post("/api/event", {"type": "approve", "asset": "chair"}); fbx = glb[:-4] + ".fbx"
        def until(f):
            for _ in range(100):
                if f(): return True
                time.sleep(.1)
        self.assertTrue(until(lambda: self.p.state()[0]["chair"]["approved"]["fbx"] == "done")); self.assertEqual(get()["missing"], {}); fmt("both"); self.assertEqual(get()["missing"], {"glb": 1}); time.sleep(.5); self.assertFalse(os.path.exists(glb))
        make(False); self.assertEqual(get()["missing"], {}); fmt("both"); self.assertEqual(get()["missing"], {}); fmt("fbx"); fmt("both"); self.assertEqual(get()["missing"], {"glb": 1}); self.assertEqual(make(True), {"n": 1}); self.assertTrue(until(lambda: os.path.exists(glb))); self.assertEqual(get()["missing"], {}); self.assertGreater(get()["born"], 0)

    def test_adding_survives_a_reload(self):
        self.post("/api/setup", {"idea": "a well", "quick": True, "add": True, "want": "list"}); self.assertTrue(json.loads(self.ask("GET", "/api/state")[1])["setup"]["add"])

    def test_knows_open_pages(self):
        ping = lambda: json.loads(self.ask("GET", "/api/ping")[1])["open"]; self.assertFalse(ping())
        for _ in range(40):
            if self.site.blender["ok"] is not None: break
            time.sleep(.1)
        from urllib.parse import quote; m = self.site.mark(); c = http.client.HTTPConnection("127.0.0.1", self.site.port); c.request("GET", "/api/state?seen=" + quote(m), headers={"Host": "127.0.0.1:%d" % self.site.port}); time.sleep(.5); self.assertTrue(ping()); c.sock.close(); c.close(); time.sleep(1); self.assertFalse(ping())

    def test_same_port_again(self):
        a = server.usual_ports(self.p); self.assertEqual(a, server.usual_ports(self.p)); store.write_json(self.p.path("work", "server.json"), {"port": 47888}); self.assertEqual(server.usual_ports(self.p)[0], 47888); store.write_json(self.p.path("work", "server.json"), {"port": 80}); self.assertNotEqual(server.usual_ports(self.p)[0], 80)

    def test_quality_requests(self):
        PN = PNG; n = json.loads(self.post("/api/refs", PN, X_Name="a.png", X_For="asset%3Achair")[1])["name"]; d = json.loads(self.ask("GET", "/api/state")[1]); self.assertEqual(d["assets"][0]["refs"], [n]); self.assertEqual(d["assets"][1]["refs"], []); self.assertEqual(self.post("/api/refs", PN, X_For="moon%3Ax")[0], 409)
        self.assertEqual(self.post("/api/ref", {"image": n, "use": "style"})[0], 200); self.assertEqual(self.post("/api/ref", {"image": "../config.json", "remove": True})[0], 409); self.assertEqual(self.post("/api/ref", {"image": n, "fact": 5, "text": "x"})[0], 409); self.assertEqual(self.post("/api/ref", {"image": n, "remove": True})[0], 200); self.assertFalse(os.path.exists(self.p.path("refs", n)))
        self.assertEqual(self.post("/api/style", {"color": 0, "hex": "red"})[0], 409); self.assertEqual(self.post("/api/style", {"section": 7, "text": "x"})[0], 409)
        for u in ("/known/../config.json", "/known/x/index.json", "/known/_x/model.glb", "/known/x/model.glb"): self.assertEqual(self.ask("GET", u)[0], 404, u)

    def test_large_list(self):
        work.approve_list(self.p, "Big", [row("Thing %d" % i) for i in range(500)])
        with open(self.p.log().path, "a") as f:
            n = 1
            for i in range(500):
                for k in ("start", "build", "photos", "start", "build", "photos", "submit", "checked"): n += 1; f.write(json.dumps(dict(n=n, t=n, type=k, asset="thing-%d" % i, ok=True)) + "\n")
        self.ask("GET", "/api/state"); self.p.add("start", "thing-1") if False else None; t = time.time(); self.site.cache = (None, b""); s, d = self.ask("GET", "/api/state"); dt = time.time() - t; print("\n500 assets, 4000 events: %.0f ms, %.0f KB" % (dt * 1000, len(d) / 1000)); self.assertLess(dt, .25); t = time.time(); work.decide(self.p, "approve", "thing-3") if False else self.p.add("question", "thing-3", text="x"); print("one decision: %.0f ms" % ((time.time() - t) * 1000))


if __name__ == "__main__": unittest.main()
