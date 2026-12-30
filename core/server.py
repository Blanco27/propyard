"""The review page. Only this computer can reach it, and only the page itself may change anything."""
import hashlib
import json
import mimetypes
import os
import re
import secrets
import select
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import blender
import clash
import known
import study
import limits
import own
import refs
import shared
import store
import style
import work
from store import Refused

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "page", "dist")
PORTS = range(47810, 47910)
TYPES = {".glb": "model/gltf-binary", ".webp": "image/webp", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".woff2": "font/woff2"}
POLICY = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
IMAGE = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}
FILE = re.compile(r"/files/([a-z0-9-]+)/([a-z0-9-]+)/(\d{1,4})/(model(?:-[1-3])?\.glb|thumb\.webp|photo-[0-7]\.webp)")
AGAIN = 15  # seconds until an FBX that couldn't be written is tried again
MAX_IMAGE, MAX_JSON = 25_000_000, 2_000_000


class Site:
    """Shared by all requests of one project."""

    def __init__(self, root):
        self.p, self.lock, self.token = store.Project(root), threading.RLock(), secrets.token_urlsafe(24)
        self.blender, self.port, self.cache = {"ok": None, "text": ""}, 0, (None, b"")
        self.pages, self.seen = 0, 0  # requests of open pages that are waiting right now, and when the last one came
        threading.Thread(target=self.look_for_blender, daemon=True).start()
        self.turning, self.later = threading.Lock(), None
        self.write_files()
        born = self.p.path("work", "born.json")
        if not os.path.exists(born):
            store.write_json(born, {"t": round(time.time())})
        self.born = (store.read_json(born) or {}).get("t", 0)  # part of the addresses of models and photos: a project begun anew never shows what the browser kept of the old one
        self.opening = set()  # models of the user that Blender reads right now, because somebody opened them

    def look_at(self, ident):
        """Somebody opened a model of the user, or an asset that began as one. Reading takes a few seconds, the page shows it when it is there."""
        def go():
            try:
                own.look(self.p, ident)
            except (Refused, blender.NoBlender, TimeoutError, OSError) as e:
                n = next((n for n in known.names(self.p) if n["id"] == ident), None)
                if n and not own.entry(self.p, ident):
                    own.note(self.p, ident, {**n, "failed": str(e).split("\n")[0][:300]})
            finally:
                self.opening.discard(ident)
        if not ident.startswith("asset:"):
            if ident not in self.opening:
                self.opening.add(ident)
                threading.Thread(target=go, daemon=True).start()
            return
        own.watch(self.p, ident[6:])

    def shots(self, asset):
        """Photos of an original, while the page goes on."""
        def go():
            try:
                own.shots(self.p, asset)
            except (Refused, blender.NoBlender, TimeoutError, OSError):
                pass  # the model can be seen anyway, and the task for the agent takes them again
        threading.Thread(target=go, daemon=True).start()

    def write_files(self, again=False):
        """Approved models become FBX files in the background, one after the other, and GLB files that were ordered later. again: also the ones that failed."""
        def go():
            if not self.turning.acquire(blocking=False):
                return  # someone is at it and looks again after each one
            try:
                tried, held = set(), False
                while todo := [x for x in work.to_come(self.p, again) if x not in tried]:
                    for n, i, kind in [x for x in todo if x[2] == "glb"] or todo[:1]:  # copies are quick, all of them at once
                        tried.add((n, i, kind))
                        try:
                            (work.to_glb if kind == "glb" else work.to_fbx)(work.in_list(self.p, n), i)
                        except work.Held:
                            held = True
                        except (Refused, blender.NoBlender, OSError):
                            continue  # the reason is noted in the list
                if self.later:
                    self.later.cancel()
                    self.later = None
                if held:
                    self.later = threading.Timer(AGAIN, self.write_files)
                    self.later.daemon = True
                    self.later.start()
            finally:
                self.turning.release()
        threading.Thread(target=go, daemon=True).start()

    def look_for_blender(self):
        try:
            exe, v = blender.find(self.p.config()["blender"])
            self.blender = {"ok": True, "text": "%d.%d" % v[:2]}
        except blender.NoBlender as e:
            self.blender = {"ok": False, "text": str(e)}
        return self.blender

    def open(self):
        """Is the page open in a browser? An open page always asks again within a moment."""
        return self.pages > 0 or time.monotonic() - self.seen < 3

    def mark(self):
        """Changes whenever the page has something new to show."""
        def t(*p):
            try:
                s = os.stat(self.p.path(*p))
                return "%d.%d" % (s.st_mtime_ns, s.st_size)
            except OSError:
                return "-"
        name = self.p.config()["current"]
        return "|".join([t("config.json"), t("lists", name + ".json"), t("work", name, "events.jsonl"), t("work", "setup.json"), t("work", "pause.json"), t("refs", "refs.json"), t("STYLE.md"), t("style-changes.json"), t("clashes.json"), t("kit", "kit.json"), t("work", "_known", "current.json"), os.path.relpath(known.folder(self.p), self.p.path()), t(*os.path.relpath(known.folder(self.p, "index.json"), self.p.path()).split(os.sep)), t(*os.path.relpath(study.draft(self.p), self.p.path()).split(os.sep)), str(self.p.listening()), str(self.blender["ok"])])

    def draft(self):
        """The style guide learned from the user's models, until the list is approved."""
        look = study.setup(self.p).get("look")
        n = study.learned(self.p, look)
        if not n:
            return None
        with open(study.draft(self.p, study.base(self.p, study.of(self.p, look))), encoding="utf-8") as f:
            return {**style.view(self.p, f.read()), "models": n, "from": look["kind"]}

    def elsewhere(self, current):
        """Assets of the other lists, for the page that shows everything the project has."""
        out = []
        for n in self.p.list_names():
            if n != current:
                try:
                    title, state = self.p.list(n)["title"], self.p.state(n)[0]
                except (Refused, KeyError, TypeError):
                    continue
                for a in state.values():
                    if a["status"] != "removed":
                        b = store.built(a)
                        out.append({"list": n, "title": title, "id": a["id"], "name": a["name"], "desc": a["desc"], "size": a["size"], "status": a["status"], "build": next((c["n"] for c in reversed(b) if c.get("photos")), None)})
        return out

    def state(self):
        with self.lock:
            m = self.mark()
            if self.cache[0] != m:
                p, conf = self.p, self.p.config()
                d = {"mark": m, "new": p.new, "project": os.path.basename(p.root), "root": hashlib.md5(p.root.encode()).hexdigest(), "config": conf, "lists": p.list_names(), "assets": [], "list": None, "born": self.born, "missing": {} if conf["leave"] else {k: len(L) for k, L in work.missing(p).items()},
                     "claude": p.listening(), "blender": self.blender, "setup": store.read_json(p.path("work", "setup.json")),
                     "pause": p.pauses(), "refs": refs.load(p), "style": {**look, "match": limits.matching(p)} if (look := style.view(p)) else None, "limits": limits.table(p), "clashes": [c for c in clash.found(p) if not c["settled"]], "parts": shared.view(p), "draft": self.draft(), "mine": known.models(p), "elsewhere": self.elsewhere(conf["current"]), "known": [{k: x[k] for k in ("id", "name", "size")} for x in known.index(p) if "failed" not in x and not study.unused(p)]}
                if conf["current"]:
                    try:
                        s, events = p.state()
                        imgs, log = d["refs"], style.changes(p)
                        d.update(tests=store.tests(s, conf["tests"]), list={**{k: v for k, v in p.list().items() if k != "assets"}, "groups": work.groups(p.list())}, typical=store.typical(events, d["pause"]["spans"]),
                                 assets=[{**{k: v for k, v in a.items() if k not in ("todo", "was", "before", "fails", "asked_in")}, "groupId": store.slug(a["group"]), "most": limits.of(p, a, d["limits"]), "old": style.older(a, log), "refs": refs.of(p, a, imgs, conf["current"])} for a in s.values()],
                                 waiting=sum(len(store.needs_claude(a)) for a in s.values()))
                    except Refused:
                        pass
                self.cache = (m, d)
            return self.cache[1]


class Handler(BaseHTTPRequestHandler):
    site = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def left(self):
        """The browser tab was closed while its request was waiting."""
        try:
            return bool(select.select([self.connection], [], [], 0)[0]) and not self.connection.recv(1, socket.MSG_PEEK)
        except (OSError, ValueError):
            return True

    # who is asking?
    def home(self):
        return {"127.0.0.1:%d" % self.site.port, "localhost:%d" % self.site.port}

    def stranger(self):
        return self.headers.get("Host", "").lower() not in self.home()

    def forged(self):
        o = self.headers.get("Origin")
        return (o is not None and re.sub(r"^http://", "", o.lower()) not in self.home()) or not secrets.compare_digest(self.headers.get("X-Propyard", ""), self.site.token)

    def send(self, code, data=b"", kind="application/json; charset=utf-8", cache="no-store"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        try:
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", cache), ("X-Content-Type-Options", "nosniff"),
                         ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", POLICY), ("Cross-Origin-Resource-Policy", "same-origin"), ("X-Frame-Options", "DENY")):
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionError):
            self.close_connection = True

    def file(self, path, cache="no-store"):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return self.send(404, {"error": "Not found"})
        ext = os.path.splitext(path)[1].lower()
        self.send(200, data, TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream", cache)

    def do_GET(self):
        if self.stranger():
            return self.send(403)
        u, s = urlparse(self.path), self.site
        path = unquote(u.path)
        if path == "/":
            with open(os.path.join(PAGE, "index.html"), encoding="utf-8") as f:
                return self.send(200, f.read().replace("%TOKEN%", s.token).encode(), TYPES[".html"])
        if path == "/api/ping":
            return self.send(200, {"propyard": True, "root": s.p.root, "open": s.open()})
        if path == "/api/study":
            return self.send(200, {"study": study.shown(s.p), "now": time.time()})
        if path == "/api/state":
            seen, end = parse_qs(u.query).get("seen", [""])[0], time.monotonic() + 20
            with s.lock:
                s.pages += 1
            try:
                while seen and s.mark() == seen and time.monotonic() < end and not self.left():
                    time.sleep(.25)
            finally:
                with s.lock:
                    s.pages -= 1
            if self.left():
                self.close_connection = True
                return None
            s.seen = time.monotonic()
            return self.send(200, {**s.state(), "now": time.time()})
        m = FILE.fullmatch(path)
        if m:
            return self.file(os.path.join(s.p.folder(m[2], int(m[3]), m[1]), m[4]), "private, max-age=31536000, immutable")
        m = re.fullmatch(r"/known/([a-z0-9-]+)/(model\.glb|thumb\.webp|photo\.webp)", path)
        if m:
            return self.file(known.folder(s.p, m[1], m[2]), "no-cache")
        m = re.fullmatch(r"/kit/([a-z0-9-]+\.webp)", path)
        if m:
            return self.file(s.p.path("kit", m[1]), "no-cache")
        m = re.fullmatch(r"/refs/([\w.-]+)", path)
        if m and not m[1].startswith("."):
            return self.file(s.p.path("refs", m[1]), "private, max-age=60")
        m = re.fullmatch(r"/([\w-]+\.(?:js|css|woff2|webp|svg|png|glb))", path)
        if m:
            return self.file(os.path.join(PAGE, m[1]))
        self.send(404, {"error": "Not found"})

    do_HEAD = do_GET

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        path = urlparse(self.path).path
        if self.stranger() or self.forged():
            self.close_connection = True
            return self.send(403, {"error": "This page is out of date. Reload it."})
        if not 0 <= size <= (MAX_IMAGE if path == "/api/refs" else MAX_JSON):
            self.close_connection = True
            return self.send(413, {"error": "This picture is larger than 25 MB." if path == "/api/refs" else "This is too much at once."})
        body = self.rfile.read(size)
        try:
            if path == "/api/guess":
                f = known.guess(self.site.p)
                return self.send(200, {"folder": f, **(known.count(self.site.p, f) if f else {})})
            if path == "/api/folders":
                return self.send(200, known.browse(self.site.p, str(json.loads(body or b"{}").get("path", ""))))
            if path == "/api/event":  # Blender may have to write a file, that takes a few seconds
                d = json.loads(body or b"{}")
                if d.get("type") in ("replace", "put_original_back"):
                    (own.replace if d["type"] == "replace" else own.put_back)(self.site.p, str(d["asset"]))
                    return self.send(200, {"ok": True})
            if path == "/api/scan":  # may take a moment, nobody else has to wait for it
                f = str(json.loads(body or b"{}")["folder"])
                return self.send(200, {**known.count(self.site.p, f), "learned": {h: study.learned(self.site.p, {"kind": "match", "folder": f, "how": h}) for h in ("quick", "full")}})
            with self.site.lock:
                self.send(200, self.act(path, body) or {"ok": True})
        except (Refused, blender.NoBlender, TimeoutError) as e:
            self.send(409, {"error": str(e)})
        except (ValueError, KeyError, TypeError, AttributeError):
            self.send(400, {"error": "Something is missing in this request."})
        except OSError as e:
            self.send(500, {"error": "Couldn't write the file: %s" % (e.strerror or e)})

    def act(self, path, body):
        s, p = self.site, self.site.p
        if path == "/api/refs":
            ext = next((x for k, x in IMAGE.items() if body.startswith(k)), None)
            if not ext or ext == ".webp" and body[8:12] != b"WEBP":
                raise Refused("Only PNG, JPG and WebP images work.")
            kind, _, ident = unquote(self.headers.get("X-For", "")).partition(":")
            if kind and kind not in refs.KINDS:
                raise Refused("Unknown use of an image.")
            os.makedirs(p.path("refs"), exist_ok=True)
            asked = unquote(self.headers.get("X-Name", "image"))
            name = store.slug(os.path.splitext(os.path.basename(asked))[0], {os.path.splitext(f)[0] for f in os.listdir(p.path("refs"))}) + ext
            with open(p.path("refs", name), "wb") as f:
                f.write(body)
            refs.add(p, name, kind or "project", ident, p.config()["current"], self.headers.get("X-Use", ""))
            return {"name": name}
        d = json.loads(body or b"{}")
        if path == "/api/event":
            extra = {}
            if d.get("text"):
                extra["text"] = str(d["text"]).strip()[:4000]
            if d.get("build") is not None:
                extra["build"] = int(d["build"])
            if d.get("pins"):
                extra["pins"] = [{**{k: round(float(q[k]), 4) for k in "xyz"}, "n": int(q["n"]), "note": str(q.get("note", "")).strip()[:500],
                                  **{k: [round(float(v), 4) for v in q[k]][:3] for k in ("cam", "tar") if q.get(k)}} for q in d["pins"][:50]]
            asset = str(d["asset"])
            if asset.startswith("own:"):  # the first wish for a model the user had before
                if d["type"] != "change":
                    raise Refused("Ask for a change first, then this model is on the list.")
                asset = own.adopt(p, asset[4:], extra.get("text", ""), extra.get("pins", []))
                s.shots(asset)
            done = work.decide(p, d["type"], asset, **extra)
            if d["type"] == "approve":
                s.write_files()
            return {"n": done["n"] if done else 0, "asset": asset}
        if path == "/api/open-model":
            s.look_at(str(d["model"]))
            return None
        if path == "/api/group":
            return work.set_group(p, str(d["asset"]), d["group"])
        if path == "/api/group-name":
            return work.rename_group(p, str(d["from"]), d["to"])
        if path == "/api/ref":
            if d.get("remove"):
                refs.remove(p, d["image"])
            else:
                refs.edit(p, d["image"], **{k: v for k, v in d.items() if k in ("use", "kind", "id", "list", "follow", "fact", "text", "differs", "missing")})
                r = refs.load(p).get(d["image"], {})
                kind = refs.edges(r.get("facts", []))
                if "fact" in d and kind and r.get("use") == "style" and style.edges(p):
                    style.set_edges(p, kind)  # corrected on the image, the guide follows
            return None
        if path == "/api/style":
            if "color" in d:
                style.set_color(p, int(d["color"]), str(d["hex"]))
            elif "edges" in d:
                style.set_edges(p, str(d["edges"]))
            elif d.get("add") == "signature":
                style.add_signature(p)
            else:
                style.set_section(p, int(d["section"]), str(d["text"])[:8000])
            store.write_json(p.path("work", "style.json"), {"t": time.time()})
            return None
        if path == "/api/settings":
            p.configure(**d, **({"leave": False} if "format" in d and d["format"] != p.config()["format"] else {}))
            if "format" in d:
                s.write_files(True)  # only what was promised. For assets approved before, the page asks
            if "blender" in d:
                return s.look_for_blender()
            return None
        if path == "/api/missing":
            if not d["make"]:
                p.configure(leave=True)
                return None
            n = work.order(p)
            s.write_files()
            return {"n": n}
        if path == "/api/limit":
            return limits.change(p, d["asset"], limit=d["limit"])
        if path == "/api/clash":
            clash.settle(p, str(d["key"]), str(d["take"]))
            store.write_json(p.path("work", "style.json"), {"t": time.time()})
            return None
        if path == "/api/lines":
            text = limits.set_lines(p, str(d["lines"]), d.get("asset"))
            if text:
                work.decide(p, "change", d["asset"], text=text)
            if not d.get("asset"):
                store.write_json(p.path("work", "style.json"), {"t": time.time()})
            return {"again": bool(text)}
        if path == "/api/study":
            study.answer(p, str(d["answer"]))
            return None
        if path == "/api/pause":
            return {"on": p.pause(bool(d["on"]))["on"]}
        if path == "/api/blender":
            return s.look_for_blender()
        if path == "/api/setup":
            if d.get("drop"):
                asked = study.setup(p)
                study.drop(p)
                if os.path.exists(p.path("work", "setup.json")):
                    os.remove(p.path("work", "setup.json"))
                refs.drop_drafts(p)
                refs.drop_unchosen(p, asked)
                return None
            return study.ask(p, d)
        if path == "/api/list":
            return {"list": work.approve_list(p, d.get("title", ""), d["rows"], d.get("use", ""), d.get("look"), bool(d.get("add")))}
        if path == "/api/open-folder":
            folder = os.path.dirname(work.target(p, "x"))
            if d.get("model"):  # where a model of the user lies
                n = next((n for n in known.names(p) if n["id"] == d["model"]), None)
                if n is None or not os.path.isdir(os.path.dirname(n["file"])):
                    raise Refused("This folder isn't there any more.")
                folder = os.path.dirname(n["file"])
            os.makedirs(folder, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder])
            return None
        raise Refused("Unknown request.")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # on Windows this would let two servers share a port


def running(p):
    """Address of the page if its server runs for this project already, and whether a browser shows it."""
    d = store.read_json(p.path("work", "server.json"), {}) or {}
    if not d.get("port"):
        return None, False
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % d["port"], timeout=2) as r:
            a = json.load(r)
            if a.get("root") == p.root:
                return "http://127.0.0.1:%d" % d["port"], bool(a.get("open"))
    except (OSError, ValueError):
        pass
    return None, False


def usual_ports(p):
    """Every project keeps its own port, so a page that is still open finds its server again."""
    d = store.read_json(p.path("work", "server.json"), {}) or {}
    first = int(hashlib.md5(p.root.encode()).hexdigest(), 16) % len(PORTS)
    turned = [*PORTS[first:], *PORTS[:first]]
    return ([d["port"]] if d.get("port") in PORTS else []) + turned


def make(root, ports=None):
    site = Site(root)
    ports = ports or usual_ports(site.p)
    handler = type("PageHandler", (Handler,), {"site": site})
    for port in ports:
        try:
            srv = Server(("127.0.0.1", port), handler)
            break
        except OSError:
            continue
    else:
        raise Refused("No free port between %d and %d." % (min(ports), max(ports)))
    site.port = srv.server_address[1]
    return srv, site


def serve(root, on_ready=None):
    srv, site = make(root)
    store.write_json(site.p.path("work", "server.json"), {"port": site.port, "pid": os.getpid()})
    if on_ready:
        threading.Thread(target=on_ready, args=("http://127.0.0.1:%d" % site.port, site.open), daemon=True).start()
    if site.p.config()["current"]:
        try:
            work.tidy(site.p)
        except (Refused, OSError):
            pass
    srv.serve_forever()
