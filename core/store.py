"""Everything Propyard remembers about a project.

Whatever happens is appended as one line to work/<list>/events.jsonl. The state of
every asset is worked out from those lines, so there is nothing that can drift apart.
"""
import contextlib
import json
import os
import re
import statistics
import threading
import time
import unicodedata

FOLDER = ".asset-review"
STEPS = ("write", "build", "photo", "check")
# Seconds per step until this project has times of its own
FIRST_GUESS = {"new": {"write": 240, "build": 15, "photo": 40, "check": 60},
               "rework": {"write": 120, "build": 15, "photo": 40, "check": 60}}
INK = ("none", "inner", "all")  # comic lines: without, only creases and cracks, also around the outline
DEFAULTS = {"theme": "light", "color": "#f4b93b", "byStatus": True, "hist": True, "cards": True, "tests": True, "fit": True, "kit": True, "inside": True,
            "max": 3, "agents": 3, "triSmall": 0, "triMedium": 0, "triFigure": 0, "classes": [], "texture": 2048, "far": [], "lines": "", "format": "both", "leave": False, "height": 1.8, "target": "assets", "keepOld": False,
            "blender": "", "photo": [2560, 1440], "look": {}, "use": "", "current": ""}
# What the page may change, and what counts as valid
def far_ok(v):
    """Shares of the triangles for simpler versions, the largest first."""
    return isinstance(v, list) and len(v) <= 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) and .01 <= x <= .95 for x in v) and v == sorted(v, reverse=True)


def classes_ok(v):
    """The project's own size classes, with their own limits."""
    return isinstance(v, list) and len(v) <= 12 and all(isinstance(c, dict) and set(c) <= {"id", "name", "note", "limit", "texture", "far"} and re.fullmatch(r"[a-z0-9-]{1,40}", str(c.get("id", "")))
        and isinstance(c.get("name"), str) and 0 < len(c["name"].strip()) <= 60 and isinstance(c.get("note", ""), str) and len(c.get("note", "")) <= 120
        and whole(c.get("limit"), 50, 5000000) and c.get("texture", 2048) in TEXTURES and far_ok(c.get("far", [])) for c in v) and len({c["id"] for c in v}) == len(v)


TEXTURES = (512, 1024, 2048, 4096, 8192)
RULES = {"theme": lambda v: v in ("light", "dark", "auto"), "color": lambda v: isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v),
         **{k: lambda v: isinstance(v, bool) for k in ("byStatus", "hist", "cards", "leave", "keepOld", "tests", "fit", "kit", "inside")},
         **{k: lambda v: v == 0 and v is not False or whole(v, 50, 5000000) for k in ("triSmall", "triMedium", "triFigure")},
         "classes": classes_ok, "far": far_ok, "texture": lambda v: v in TEXTURES,
         "lines": lambda v: v in ("", *INK), "format": lambda v: v in ("glb", "fbx", "both"), "max": lambda v: whole(v, 1, 20), "agents": lambda v: whole(v, 1, 8),
         "height": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and .2 <= v <= 10,
         "target": lambda v: isinstance(v, str) and 0 < len(v.strip()) < 300, "blender": lambda v: isinstance(v, str) and len(v) < 500,
         "use": lambda v: v in ("", "models", "small", "world"), "look": lambda v: isinstance(v, dict),
         "photo": lambda v: isinstance(v, list) and len(v) == 2 and all(whole(x, 320, 4096) for x in v), "current": lambda v: isinstance(v, str)}
FROM_USER = ("approve", "undo", "change", "restart", "retry", "use_last", "remove", "put_back", "question", "note", "decided", "keep_style")
FROM_CLAUDE = ("start", "step", "build", "photos", "failed", "submit", "checked", "answer", "asked", "fit")
FROM_US = ("adopt",)  # a model the user had before becomes an asset, see own.py
TRIES = 3


def whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


class Refused(Exception):
    """The request makes no sense in the current state. The text is meant for people."""


# ---------- files ----------

def read_json(path, default=None):
    for wait in (0.02, 0.05, 0.1, 0.2, 0):  # Windows refuses for a moment while the file is swapped
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return default
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def write_json(path, data):
    """Writes next to the target and swaps, so a crash never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    for wait in (0.02, 0.05, 0.1, 0.2, 0.5, 0):  # Windows refuses while someone reads the target
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


@contextlib.contextmanager
def lock(path, timeout=15, stale=30):
    """One writer at a time, across processes and operating systems."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    end = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - os.path.getmtime(path) > stale:  # left behind by a crash
                    os.remove(path)
                    continue
            except OSError:
                pass
            if time.monotonic() > end:
                raise TimeoutError("Still locked: " + path)
            time.sleep(0.004)
    try:
        os.close(fd)
        yield
    finally:
        for _ in range(50):
            try:
                os.remove(path)
                break
            except FileNotFoundError:
                break
            except PermissionError:
                time.sleep(0.004)


def slug(name, taken=()):
    text = name.lower().replace("ß", "ss")
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40].strip("-") or "asset"
    if base in ("con", "prn", "aux", "nul") or re.fullmatch(r"(com|lpt)\d", base):
        base += "-asset"  # names Windows keeps for itself
    out, n = base, 2
    while out in taken:
        out, n = "%s-%d" % (base, n), n + 1
    return out


# ---------- events ----------

class Log:
    """Append-only list of events. Several processes may write at the same time."""

    def __init__(self, path):
        self.path, self.offset, self.events = path, 0, []
        self.turn = threading.Lock()  # the server reads for several requests at once

    def refresh(self):
        """Reads what is new and returns all events. A line that is still being written is left for next time."""
        with self.turn:
            self._read()
            return list(self.events)

    def _read(self):
        try:
            size = os.path.getsize(self.path)
        except FileNotFoundError:
            size = 0
        if size < self.offset:
            self.offset, self.events = 0, []
        if size > self.offset:
            with open(self.path, "rb") as f:
                f.seek(self.offset)
                chunk = f.read()
            end = chunk.rfind(b"\n") + 1
            self.offset += end
            for line in chunk[:end].split(b"\n"):
                try:
                    e = json.loads(line)
                    if isinstance(e, dict) and "type" in e:
                        self.events.append(e)
                except ValueError:
                    continue  # empty, or cut off by a crash

    def append(self, type_, asset="", check=None, **data):
        with lock(self.path + ".lock"):
            events = self.refresh()
            if check:
                check(events)
            e = {"n": (events[-1]["n"] if events else 0) + 1, "t": round(time.time(), 2), "type": type_, "asset": asset, **data}
            line = json.dumps(e, ensure_ascii=False).encode() + b"\n"
            with open(self.path, "ab+") as f:
                if f.tell():
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":
                        line = b"\n" + line  # the last writer crashed in the middle of a line
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            return e


# ---------- state ----------

def fresh(asset):
    return {**asset, "status": "planned", "clips": [], "thread": [], "step": "", "since": 0, "kind": "new",
            "fails": 0, "fail": None, "open": "", "points": [], "done": False, "todo": None, "ask": None, "fit": []}


def built(a):
    return [c for c in a["clips"] if c["type"] == "build" and c["end"]]


def delivered(a):
    """Every file Propyard put there for this asset: {file: print}. "before" are those of the last approval that still wait for their successor."""
    ok = a.get("approved") or {}
    return {**ok.get("before", {}), **ok.get("files", {})}


def last(a):
    return a["clips"][-1] if a["clips"] else None


def close(a, t, **more):
    c = last(a)
    if c and c["end"] is None:
        c.update(end=t, **more)


def this_round(a):
    """Builds since the user last decided something."""
    out = []
    for c in a["clips"]:
        out = [] if c["type"] == "you" and c["end"] else out + [c] if c["type"] == "build" and c["end"] else out
    return out


def tests(state, on=True):
    """With long lists Claude builds three assets first. Their ids, as long as they aren't decided."""
    L = [a for a in state.values() if not a.get("origin")]  # models the user had before are no test pieces
    if not on or len(L) < 8:
        return []
    first, groups = [], set()
    for a in L:
        if a["group"] not in groups:
            groups.add(a["group"])
            first.append(a["id"])
    first = (first + [a["id"] for a in L if a["id"] not in first])[:3]
    open_ = [i for i in first if state[i]["status"] not in ("approved", "removed")]
    started = any(a["id"] not in first and a["status"] not in ("planned", "removed") for a in L)
    return [] if started or not open_ else first


def drop_open(a):
    if last(a) and last(a)["end"] is None:
        a["clips"].pop()


def hand_in(a, t):
    a["clips"] += [{"type": "photos", "start": t, "end": t}, {"type": "check", "start": t, "end": None}]
    a.update(status="checking", step="check", since=t)


def allowed(a, e):
    """None if the event fits the state, otherwise the reason."""
    k, s = e["type"], a["status"]
    if k in ("question", "answer", "note"):
        return None if str(e.get("text", "")).strip() else "The text is empty."
    if k == "decided":
        return None if s == "asking" and str(e.get("text", "")).strip() else "There is no open question for this asset."
    if k == "adopt":
        return None if not a["clips"] else "This model is an asset already."
    if k == "put_back":
        return None if s == "removed" else "This asset is on the list already."
    if s == "removed":
        return "This asset was removed from the list."
    if k == "approve":
        if s != "review":
            return "Only a checked build can be approved."
        if e.get("build") not in (None, built(a)[-1]["n"]):
            return "There is a newer build. Look at it before you approve."
    if k == "keep_style" and s != "approved":
        return "Only an approved asset can keep its older style."
    if k == "undo" and s != "approved":
        return "This asset isn't approved."
    if k == "change":
        if s not in ("review", "approved"):
            return "Changes can be requested once Claude has checked the build."
        if not e.get("text", "").strip() and not any(p.get("note", "").strip() for p in e.get("pins", [])):
            return "Write what should change."
    if k == "restart" and not e.get("text", "").strip():
        return "Write what is wrong with the whole approach."
    if k == "restart" and s == "planned":
        return "Nothing has been built yet."
    if k == "retry" and s != "failed":
        return "Nothing to try again."
    if k == "use_last" and (s != "failed" or not built(a)):
        return "There is no finished build to use."
    if s == "asking" and k not in ("remove", "fit", "restart"):
        return "This asset waits for an answer from the user."
    if k == "asked":
        if not str(e.get("text", "")).strip():
            return "The text is empty."
        return None if s in ("planned", "building", "changes") else "Ask before you build, not when the user is looking at it."
    if k == "fit" and not built(a):
        return "There is no build to compare."
    if k == "start" and s == "approved":
        return "This asset is approved. Only the user can reopen it."
    if k == "submit" and (not built(a) or s not in ("building", "changes")):
        return "Build it before handing it in."
    if k == "checked" and s != "checking" and not (s == "review" and e.get("ok")):  # wording may be improved until the user decides
        return "This asset isn't waiting for a check."
    return None


def left_open(e):
    """What a passed check leaves open. Older checks had only a text, newer ones a list that may be empty."""
    return "" if not e["ok"] else "; ".join(e["points"]) if "points" in e else e.get("text", "")


def apply(a, e):
    """Moves one asset on by one event."""
    k, t, c = e["type"], e["t"], last(a)
    talk = {"n": e["n"], "t": t, "kind": k, "text": e.get("text", ""), "pins": e.get("pins", [])}
    if k == "adopt":  # its original is build 1 and counts as approved
        a["clips"].append({"type": "build", "n": 1, "own": True, "start": t, "end": t, "note": "", "tris": e["tris"], "size": e["size"], "materials": e.get("materials", []), "problems": [], "photos": 0, **({"at": e["at"]} if e.get("at") else {})})
        a.update(status="approved", since=t)
    elif k == "photos" and e.get("build"):  # taken later, while work on the next build may be going on
        for b in built(a):
            if b["n"] == e["build"]:
                b["photos"] = e.get("count", 0)
    elif k == "start":
        if a["status"] not in ("building", "changes"):
            a["status"] = "building"
        drop_open(a)
        a["clips"].append({"type": "build", "n": len(built(a)) + 1, "start": t, "end": None, "note": ""})
        a.update(step="write", since=t, todo=None, fail=None)
    elif k == "step":
        if e["step"] == "test" or a["step"] == "test":  # a quick check in between belongs to shaping, its clock goes on
            a.update(step=e["step"])
        else:
            a.update(step=e["step"], since=t)
    elif k == "build":
        if not c or c["type"] != "build" or c["end"]:
            c = {"type": "build", "n": len(built(a)) + 1, "start": t}
            a["clips"].append(c)
        c.update(end=t, note=e.get("note", ""), tris=e.get("tris", 0), lines=e.get("lines"), ink=e.get("ink"), outline=e.get("outline", 0), limit=e.get("limit"), far=e.get("far", []), size=e.get("size"), materials=e.get("materials", []), parts=e.get("parts", []), new=e.get("new", {}), problems=e.get("problems", []), photos=0, rework=a["kind"] == "rework", **({"at": e["at"]} if e.get("at") else {}))
        a.update(fails=0, fail=None, step="photo", since=t)
        if a["status"] not in ("building", "changes"):
            a["status"] = "building"
    elif k == "photos":
        if built(a):
            built(a)[-1]["photos"] = e.get("count", 0)
        a.update(step="write", since=t)
    elif k == "failed":
        a["fails"] += 1
        a["fail"] = {"text": e.get("text", ""), "log": e.get("log", "")}
        a.update(step="write", since=t)
        if a["fails"] >= TRIES:
            a.update(was=a["status"], status="failed", step="")
    elif k == "submit":
        drop_open(a)
        hand_in(a, t)
    elif k == "checked" and a["status"] == "review":
        c = next((c for c in reversed(a["clips"]) if c["type"] == "check"), None)
        if c:
            c["open"] = left_open(e)
        a.update(open=e.get("text", ""), points=e.get("points", []), done="points" in e and not e["points"])
    elif k == "checked":
        close(a, t, ok=e["ok"], open=left_open(e))
        if e["ok"]:
            a["clips"].append({"type": "you", "start": t, "end": None})
            a.update(status="review", step="", open=e.get("text", ""), points=e.get("points", []), done="points" in e and not e["points"])
        else:
            a["thread"].append({**talk, "who": "claude", "kind": "change"})
            a.update(status="changes", kind="rework", step="write", since=t)
    elif k == "approve":
        close(a, t, verdict="approved")
        a.update(status="approved", step="", todo=None)
    elif k == "keep_style":
        a["kept"] = t
    elif k == "undo":
        c.update(end=None)
        c.pop("verdict", None)
        a["status"] = "review"
    elif k == "asked":
        drop_open(a)
        a.update(asked_in=a["status"], status="asking", step="", ask={"n": e["n"], "text": e["text"], "options": e.get("options", [])})
        a["thread"].append({**talk, "who": "claude"})
    elif k == "decided":
        a["thread"].append({**talk, "who": "you"})
        a.update(status=a.pop("asked_in", "planned"), ask=None, todo=e, since=t)
    elif k == "fit":
        one = {"material": e["material"], "with": e["with"], "ok": e["ok"], "note": e.get("text", ""), "build": built(a)[-1]["n"]}
        a["fit"] = [f for f in a["fit"] if f["build"] == one["build"] and f["material"] != one["material"]] + [one]
    elif k in ("change", "restart"):
        a["ask"] = None
        a["thread"].append({**talk, "who": "you"})
        if c and c["type"] != "you":
            drop_open(a)
        if not last(a) or last(a)["type"] != "you":
            a["clips"].append({"type": "you", "start": t, "end": None})
        last(a).update(end=t, verdict="changes" if k == "change" else "restart")
        a.update(status="changes" if k == "change" else "building", kind="rework" if k == "change" else "new",
                 step="", since=t, open="", points=[], done=False, fails=0, fail=None, todo=e)
    elif k == "retry":
        if e.get("text", "").strip() or e.get("pins"):
            a["thread"].append({**talk, "who": "you", "kind": "change"})
        a.update(status=a.pop("was", "building"), fails=0, fail=None, step="", since=t, todo=e)
    elif k == "use_last":
        drop_open(a)
        a.update(fails=0, fail=None, todo=e)
        hand_in(a, t)
    elif k == "remove":
        a.update(before=a["status"], status="removed", todo=e)
    elif k == "put_back":
        a.update(status=a.pop("before", "planned"), todo=e)
    elif k in ("question", "answer", "note"):
        a["thread"].append({**talk, "who": "claude" if k == "answer" else "you"})


def needs_claude(a):
    """What the user is still waiting for on this asset, as events."""
    out = [a["todo"]] if a["todo"] and a["todo"]["type"] in ("change", "restart", "retry", "use_last", "decided") and a["status"] not in ("removed", "review", "approved") else []
    answered = max((m["n"] for m in a["thread"] if m["kind"] == "answer"), default=0)
    return out + [m for m in a["thread"] if m["kind"] == "question" and m["n"] > answered]


def typical(events, breaks=()):
    """Median seconds per step, taken from what this project has built so far. breaks: [[from, to]] when work was paused."""
    def took(x, y):
        return y - x - sum(max(0, min(y, y if b is None else b) - max(x, a)) for a, b in breaks)
    times = {k: {s: [] for s in STEPS} for k in FIRST_GUESS}
    now = {}
    kind = {}
    for e in events:
        a, k = e["asset"], e["type"]
        if k == "step" and e.get("step") in ("test", "write"):
            continue
        if k in ("change", "restart"):
            kind[a] = "rework" if k == "change" else "new"
        nxt = {"start": "write", "step": e.get("step"), "build": "photo", "photos": "write", "submit": "check"}.get(k)
        if a in now and k in ("step", "build", "photos", "submit", "checked"):
            step, t = now[a]
            dt = took(t, e["t"])
            quick = step == "write" and dt < 15  # written before it was announced, that says nothing
            if dt < 3600 and not quick:
                times[kind.get(a, "new")][step].append(dt)
        if nxt:
            now[a] = (nxt, e["t"])
        elif k in ("checked", "failed", "change", "restart", "remove", "retry"):
            now.pop(a, None)
    # Three first guesses count as experience too, so one odd run doesn't throw the bar off
    return {k: {s: round(statistics.median(v[-20:] + [FIRST_GUESS[k][s]] * max(0, 3 - len(v))), 1) for s, v in d.items()} for k, d in times.items()}


# ---------- project ----------

class Project:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.dir = os.path.join(self.root, FOLDER)
        self.logs = {}

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    @property
    def new(self):
        return not os.path.exists(self.path("config.json"))

    def config(self):
        return {**DEFAULTS, **(read_json(self.path("config.json"), {}) or {})}

    def configure(self, **changes):
        unknown = set(changes) - set(DEFAULTS)
        if unknown:
            raise Refused("Unknown setting: " + ", ".join(sorted(unknown)))
        for k, v in changes.items():
            if not RULES[k](v):
                raise Refused("%s can't be %r." % (k, v))
        with lock(self.path("work", "config.lock")):
            c = read_json(self.path("config.json"), {}) or {}
            c.update(changes)
            write_json(self.path("config.json"), c)
            keep_out = self.path(".gitignore")
            if not os.path.exists(keep_out):
                with open(keep_out, "w", encoding="utf-8", newline="\n") as f:
                    f.write("work/\n")
        return self.config()

    # lists
    def list_names(self):
        d = self.path("lists")
        return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []

    def list(self, name=None):
        name = name or self.config()["current"]
        d = read_json(self.path("lists", name + ".json")) if name and re.fullmatch(r"[a-z0-9-]+", name) else None
        if d is None:
            raise Refused("There is no list yet." if not name else "There is no list called %s." % name)
        return {**d, "id": name}

    def save_list(self, title, rows, name=None, add=False):
        """New list, or the same list with changed rows. Checks every row first. add: the rows join the ones that are there."""
        with lock(self.path("work", "list.lock")):  # nobody notes something in the list between reading and writing it
            if add:
                d = self.list(name)
                title, rows = d["title"], d["assets"] + [{**r, "id": None} for r in rows]
            name = self._save_list(title, rows, name)
        self.configure(current=name)
        return name

    def _save_list(self, title, rows, name):
        assets, taken = [], set()
        for r in rows:
            label, size = str(r.get("name", "")).strip(), r.get("size") or []
            if not label or not str(r.get("desc", "")).strip() and not r.get("origin"):
                raise Refused("Every asset needs a name and a description.")
            if len(size) != 3 or not all(isinstance(x, (int, float)) and 0.001 <= x <= 1000 for x in size):
                raise Refused("%s needs a size: width, depth and height in metres." % label)
            key = r.get("id") if re.fullmatch(r"[a-z0-9-]+", str(r.get("id") or "")) and r.get("id") not in taken else slug(label, taken)
            taken.add(key)
            assets.append({"id": key, "name": label, "group": str(r.get("group", "")).strip() or "Assets",
                           "desc": str(r.get("desc", "")).strip(), "size": [round(float(x), 3) for x in size], "refs": list(r.get("refs", [])),
                           **{k: r[k] for k in ("approved", "limit", "kindof", "uses", "idea", "sign", "lines", "origin", "script", "sorted") if r.get(k)}})
        if not assets:
            raise Refused("The list is empty.")
        name = name or slug(title, self.list_names())
        old = read_json(self.path("lists", name + ".json"), {}) or {}
        write_json(self.path("lists", name + ".json"), {"title": title.strip() or "Assets", **({"groups": old["groups"]} if old.get("groups") else {}), "assets": assets})
        return name

    def edit_asset(self, asset, name=None, **new):
        """Changes single values of an asset in its list. None removes them."""
        with lock(self.path("work", "list.lock")):
            d = self.list(name)
            row = next((a for a in d["assets"] if a["id"] == asset), None)
            if row is None:
                raise Refused("There is no asset called %s." % asset)
            for k, v in new.items():
                row.pop(k, None) if v is None else row.update({k: v})
            write_json(self.path("lists", d.pop("id") + ".json"), d)

    # events
    def log(self, name=None):
        name = name or self.config()["current"]
        return self.logs.setdefault(name, Log(self.path("work", name, "events.jsonl")))

    def state(self, name=None):
        d = self.list(name)
        events = self.log(d["id"]).refresh()
        return self._reduce(d, events), events

    @staticmethod
    def _reduce(d, events):
        out = {a["id"]: fresh(a) for a in d["assets"]}
        for e in events:
            a = out.get(e["asset"])
            if a and allowed(a, e) is None:
                apply(a, e)
        return out

    def add(self, type_, asset, name=None, **data):
        """Records an event, or raises Refused if it doesn't fit."""
        if type_ not in FROM_USER + FROM_CLAUDE + FROM_US:
            raise Refused("Unknown event: " + str(type_))
        d = self.list(name)

        def check(events):
            a = self._reduce(d, events).get(asset)
            if a is None:
                raise Refused("There is no asset called %s." % asset)
            why = allowed(a, {"type": type_, **data})
            if why:
                raise Refused(why)
        return self.log(d["id"]).append(type_, asset, check=check, **data)

    def folder(self, asset, build=None, name=None):
        d = self.path("work", name or self.config()["current"], asset, "builds")
        return os.path.join(d, "%04d" % build) if build else d

    # pause
    def pauses(self):
        """{"on": bool, "t": last change, "spans": [[from, to], ...]}"""
        return {"on": False, "t": 0, "spans": [], **(read_json(self.path("work", "pause.json"), {}) or {})}

    def pause(self, on):
        with lock(self.path("work", "pause.lock")):
            d = self.pauses()
            if d["on"] == bool(on):
                return d
            now = time.time()
            if on:
                d["spans"] = d["spans"][-19:] + [[now, None]]
            else:
                d["spans"][-1][1] = now
            d.update(on=bool(on), t=now)
            write_json(self.path("work", "pause.json"), d)
            return d

    # is Claude there?
    def beat(self, busy=0):
        """Sign of life. busy: seconds Claude may stay silent while it works on something."""
        now = time.time()
        write_json(self.path("work", "claude.json"), {"t": now, "until": now + busy})

    def listening(self):
        d = read_json(self.path("work", "claude.json"), {}) or {}
        return time.time() < max(d.get("t", 0) + 30, d.get("until", 0))
