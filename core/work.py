"""The steps between list and finished model: build, hand over, deliver, wait for the user."""
import contextlib
import filecmp
import hashlib
import json
import os
import re
import shutil
import tempfile
import time

import blender
import clash
import known
import limits
import own
import refs
import shared
import store
import study
import style
from store import Refused

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "in_blender", "run_build.py")
KEEP = ("photo-", "levels", "thumb", "sheet", "check", "ref", "beside")


def go_on(p):
    """The user can stop the work on the page. Then nothing new starts."""
    if p.pauses()["on"]:
        raise Refused("The user paused the work. Don't start anything else and don't wait for it: end now with one line per asset about where you stopped. You will be asked to go on later.")


def script_for(p, a):
    """One script per asset, or one for its whole group."""
    names = [a["id"], a.get("script") or store.slug(a["group"])]
    for n in names:
        f = p.path("scripts", n + ".py")
        if os.path.isfile(f):
            return f
    raise Refused("There is no script yet. Write %s with a function build(asset)." % os.path.relpath(p.path("scripts", names[1] + ".py"), p.root))


def original(p, a):
    """The model the user had before, for kit.original() in the script."""
    return {"original": os.path.join(p.folder(a["id"], 1), "model.glb")} if a.get("origin") else {}


def begin(p, asset):
    """Shows on the page that someone works on it, before there is anything to see."""
    go_on(p)
    os.makedirs(p.path("scripts"), exist_ok=True)
    a = p.state()[0].get(asset)
    c = store.last(a) if a else None
    if not (c and c["type"] == "build" and c["end"] is None):
        p.add("start", asset)


def build(p, asset, note="", exe=None):
    """Runs the script once. Returns what the agent needs to know."""
    go_on(p)
    conf, a = p.config(), p.state()[0].get(asset)
    if a is None:
        raise Refused("There is no asset called %s." % asset)
    done = len(store.this_round(a))
    if done >= conf["max"]:
        raise Refused("%s has had %d builds in this round, that is the limit. Hand it in and name what is still open." % (a["name"], done))
    if not a.get("origin"):  # a change to a model of the user doesn't wait for the kit of a list
        shared.ready(p, p.state()[0])
    script = script_for(p, a)
    exe = exe or blender.find(conf["blender"])[0]
    begin(p, asset)
    n = len(store.built(p.state()[0][asset])) + 1
    folder = p.folder(asset, n)
    shutil.rmtree(folder, ignore_errors=True)  # left over from a run that failed
    os.makedirs(folder)
    job = os.path.join(folder, "job.json")
    store.write_json(job, {"script": script, "out": folder, "photo": conf["photo"], "kit": shared.paths(p), **limits.spec(p, a), **original(p, a), "lines": limits.lines(p, a)[0],
                           "asset": {k: a[k] for k in ("id", "name", "group", "desc", "size")}})
    out = {"asset": asset, "build": n}

    def line(text):
        for mark in ("BUILD", "PHOTOS", "WRONG"):
            if text.startswith("@@%s@@" % mark):
                d = json.loads(text[len(mark) + 4:])
                if mark == "BUILD":
                    shared.verdict(p, limits.verdict(p, a, d))
                out.update(d)
                if mark == "BUILD":
                    store.write_json(os.path.join(folder, "check.json"), d)
                    p.add("build", asset, note=note, tris=d["tris"], lines=d.get("lines", 0), ink=limits.lines(p, a)[0], outline=d.get("outline", 0), limit=d["limit"], far=d.get("far", []), size=d["size"], materials=d.get("materials", []), parts=d.get("parts", []), new=d.get("new", {}), problems=d["problems"], **({"at": d["at"]} if d.get("at") else {}))
                elif mark == "PHOTOS":
                    p.add("photos", asset, count=d["count"])
    with blender.slot(p.path("work", "slots"), conf["agents"]):
        p.add("step", asset, step="build")
        code, lines = blender.run(exe, SCRIPT, [job], on_line=line)
    os.remove(job)
    if "tris" not in out:
        text = out.get("text") or ("Blender took longer than 15 minutes and was stopped." if code is None else "Blender stopped without a reason.")
        log = out.get("log") or ("" if "text" in out else "\n".join(lines[-12:]))
        p.add("failed", asset, text=text, log=log)
        shutil.rmtree(folder, ignore_errors=True)
        s = p.state()[0][asset]
        return {"asset": asset, "failed": text, "log": log, "stopped": s["status"] == "failed", "tries": s["fails"]}
    if "count" not in out:
        p.add("photos", asset, count=0)
        out["photos_failed"] = out.pop("text", "") or "\n".join(lines[-6:])
    out["size_wanted"] = a["size"]
    out["look_at"] = os.path.join(folder, "sheet.png")
    if os.path.exists(os.path.join(folder, "levels.png")):
        out["look_at_levels"] = os.path.join(folder, "levels.png")
    out["builds_left"] = conf["max"] - done - 1
    return out


def templates(p, a):
    """The template images of an asset with the direction each one shows."""
    d = refs.load(p)
    return [{"image": p.path("refs", n), "box": v.get("box"), "mirror": v.get("mirror"), "view": refs.VIEWS.index(v["view"])}
            for n in refs.of(p, a, d) if d[n]["use"] == "template" for v in d[n]["views"]]


def trial(p, asset, exe=None, views=(), baked=False):
    """Only the check and a quick picture. Doesn't count as a build."""
    go_on(p)
    a = p.state()[0].get(asset)
    if a is None:
        raise Refused("There is no asset called %s." % asset)
    if not a.get("origin"):  # a change to a model of the user doesn't wait for the kit of a list
        shared.ready(p, p.state()[0])
    conf, script, out = p.config(), script_for(p, a), {"asset": asset}
    folder = tempfile.mkdtemp(prefix="try-", dir=p.path("work"))
    c = store.last(a)
    seen = c and c["type"] == "build" and c["end"] is None and a["step"] == "write"

    def line(text):
        for mark in ("BUILD", "WRONG", "NOTE"):
            if text.startswith("@@%s@@" % mark):
                out.update(json.loads(text[len(mark) + 4:]))
    try:
        store.write_json(os.path.join(folder, "job.json"), {"script": script, "out": folder, "photo": conf["photo"], "kit": shared.paths(p), "try": True, "baked": baked, "texture": limits.spec(p, a)["texture"], **original(p, a), "lines": limits.lines(p, a)[0], "views": list(views), "pairs": templates(p, a), "asset": {k: a[k] for k in ("id", "name", "group", "desc", "size")}})
        with blender.slot(p.path("work", "slots"), conf["agents"]):
            if seen:
                p.add("step", asset, step="test")
            blender.run(exe or blender.find(conf["blender"])[0], SCRIPT, [os.path.join(folder, "job.json")], on_line=line)
        if os.path.isfile(os.path.join(folder, "look.png")):
            os.makedirs(p.path("work", "try"), exist_ok=True)
            os.replace(os.path.join(folder, "look.png"), p.path("work", "try", asset + ".png"))
            out["look_at"] = p.path("work", "try", asset + ".png")
    finally:
        if seen:
            p.add("step", asset, step="write")
        shutil.rmtree(folder, ignore_errors=True)
    if "tris" not in out:
        out["failed"] = out.pop("text", "Blender stopped without a reason.")
    else:
        shared.verdict(p, limits.verdict(p, a, out))
        out["size_wanted"] = a["size"]
    return out


# ---------- finished models ----------

def target(p, asset):
    t = os.path.expanduser(p.config()["target"])
    return os.path.join(t if os.path.isabs(t) else os.path.join(p.root, t), asset + ".glb")


def print_of(f):
    with open(f, "rb") as h:
        return hashlib.sha1(h.read()).hexdigest()


def remove(p, f, was):
    """Deletes a delivered file, unless someone changed it since."""
    f = f if os.path.isabs(f) else os.path.join(p.root, f)
    if os.path.isfile(f) and print_of(f) == was:
        os.remove(f)


def clear(p, files):
    """Removes files of the last approval that nothing took the place of. Returns those another program holds open, for the next time."""
    held = {}
    for f, was in files.items():
        try:
            remove(p, f, was)
        except OSError:
            held[f] = was
    return held


def free_name(p, a, endings, sources=None):
    """Where the files go: the name of the asset, with a number if files of that name are there that aren't ours."""
    folder, mine = os.path.dirname(target(p, a["id"])), store.delivered(a)
    os.makedirs(folder, exist_ok=True)

    def ours(f):
        if (sources or {}).get(f) and filecmp.cmp(sources[f], os.path.join(folder, f), shallow=False):
            return True
        old = a.get("approved") and not mine and f.endswith(".glb")  # approved before the files were noted
        return old and f.startswith(name) or mine.get(short(p, os.path.join(folder, f))) == print_of(os.path.join(folder, f))
    name, i, there = a["id"], 2, [f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))]
    while not all(ours(f) for f in there if re.fullmatch(re.escape(name) + "(?:%s)" % endings, f, re.I)):  # Chair.glb and chair.glb are one file on Windows
        name, i = "%s-%d" % (a["id"], i), i + 1
    return os.path.join(folder, name)


def place(p, base, sources):
    """Copies files to the user's folder and returns what is needed to know them again. sources: {ending after the name: file}"""
    for e in sources:  # all or none: with one of them in use, the others would be replaced and nobody would know them again
        if os.path.isfile(base + e):
            open(base + e, "r+b").close()
    for e, f in sources.items():
        shutil.copyfile(f, base + e)
    return {short(p, base + e): print_of(f) for e, f in sources.items()}


def short(p, f):
    return os.path.relpath(f, p.root).replace(os.sep, "/") if f.startswith(p.root + os.sep) else f


def deliver(p, asset):
    """Puts the approved model where the user wants it and notes it in the list. FBX takes a moment and follows, see to_fbx."""
    a = p.state()[0][asset]
    n, want = store.built(a)[-1]["n"], p.config()["format"]
    glb = glbs(p, asset, n)
    os.makedirs(os.path.dirname(target(p, asset)), exist_ok=True)  # an FBX comes later, a missing drive should show now
    files = place(p, glb_name(p, a, glb), glb) if want != "fbx" else {}
    left = {f: was for f, was in store.delivered(a).items() if f not in files}
    wait = {f: was for f, was in left.items() if want == "fbx" or want == "both" and not f.endswith(".glb")}  # stay until the new FBX is there
    before = {**wait, **clear(p, {f: was for f, was in left.items() if f not in wait})}
    mark(p, asset, {"build": n, "date": time.strftime("%Y-%m-%d"), "file": next(iter(files), short(p, target(p, asset)[:-4] + ".fbx")), "files": files, **({"before": before} if before else {}), **({"fbx": "waiting"} if want != "glb" else {})})


def in_list(p, name):
    """The same project with another list in front, without switching it for the user."""
    q = store.Project(p.root)
    q.config = lambda: {**store.Project.config(q), "current": name}
    return q


def approved(p):
    """Everything with an approved build, in all lists: [(list, asset, its note)]."""
    return [(n, a["id"], a["approved"]) for n in p.list_names() for a in p.state(n)[0].values() if a["status"] == "approved" and a.get("approved")]


def no_fbx(p):
    """Approved assets without an FBX, although the format wants one: [(list, asset)]."""
    return [] if p.config()["format"] == "glb" else [(n, i) for n, i, ok in approved(p) if ok.get("fbx") != "done"]


def to_come(p, failed=False):
    """Files that were promised and aren't there yet: [(list, asset, "glb" or "fbx")]. failed: also those where it went wrong."""
    want = p.config()["format"]
    states = ("waiting", "failed") if failed else ("waiting",)
    return [(n, i, k) for n, i, ok in approved(p) for k in ("glb", "fbx") if want in (k, "both") and ok.get(k) in states]


def missing(p):
    """Approved before the user chose another format: {"glb": [(list, asset)], "fbx": [...]}. Made only if the user says so, it can be thousands of files."""
    want, out = p.config()["format"], {}
    for n, i, ok in approved(p):
        files = ok.get("files") or [ok["file"]]
        for k in ("glb", "fbx"):
            if want in (k, "both") and not ok.get(k) and not any(f.lower().endswith("." + k) for f in files):
                out.setdefault(k, []).append((n, i))
    return out


def order(p):
    """The user wants the missing files after all. They are made in the background, also after a restart."""
    todo = {k: set(L) for k, L in missing(p).items()}
    with store.lock(p.path("work", "list.lock")):
        for n in {n for L in todo.values() for n, _ in L}:
            f = p.path("lists", n + ".json")
            data = store.read_json(f)
            for r in data["assets"]:
                for k, L in todo.items():
                    if (n, r["id"]) in L and r.get("approved"):
                        r["approved"][k] = "waiting"
            store.write_json(f, data)
    return sum(len(L) for L in todo.values())


def glbs(p, asset, n):
    return {".glb": os.path.join(p.folder(asset, n), "model.glb"), **{"_LOD%d.glb" % i: f for i, f in simpler(p, asset, n)}}


def glb_name(p, a, glb):
    return free_name(p, a, r"(?:_LOD\d)?\.glb", {a["id"] + e: f for e, f in glb.items()})


def to_glb(p, asset):
    """The GLB of an asset that was approved while only FBX was wanted."""
    a = p.state()[0][asset]
    ok = a.get("approved")
    if a["status"] != "approved" or not ok or ok.get("glb") != "waiting":
        return
    glb = glbs(p, asset, ok["build"])
    try:
        files = place(p, glb_name(p, a, glb), glb)
    except OSError as e:
        hold(p, a, e, "glb")
    a = p.state()[0][asset]
    now = a.get("approved")
    if a["status"] != "approved" or not now or now["build"] != ok["build"]:  # taken back or changed in the meantime
        clear(p, files)
        return
    mark(p, asset, {**{k: v for k, v in now.items() if k not in ("glb", "held", "why")}, "file": next(iter(files)), "files": {**now.get("files", {}), **files}})


class Held(Refused):
    """A file can't be written right now: another program has the old one open, or the folder is away. Worth another try."""


def in_use(base):
    """Raises OSError if one of the files that are about to be replaced can't be written."""
    folder, name = os.path.split(base)
    for f in os.listdir(folder):
        if re.fullmatch(re.escape(name) + r"(?:\.fbx|_\w+\.png)", f, re.I) and os.path.isfile(os.path.join(folder, f)):
            open(os.path.join(folder, f), "r+b").close()


def hold(p, a, e, kind="fbx"):
    """Notes why the file has to wait, for the page. The old one stays until then."""
    now, name = a["approved"], os.path.basename(e.filename or "") or "The file"
    if isinstance(e, PermissionError):
        held, why = kind.upper() + " file is in use", "%s is open in another program or write-protected. Propyard tries again on its own." % name
    else:
        held, why = kind.upper() + " can't be written", "The %s couldn't be written to %s: %s. Propyard tries again on its own." % (kind.upper(), os.path.dirname(target(p, a["id"])), e.strerror or e)
    if now.get("why") != why:
        mark(p, a["id"], {**now, kind: "waiting", "held": held, "why": why})
    raise Held("%s: %s" % (a["name"], why))


def to_fbx(p, asset, exe=None):
    """Turns the approved build into an FBX with its pictures and puts it next to the others."""
    a = p.state()[0][asset]
    ok = a.get("approved")
    if a["status"] != "approved" or not ok:
        raise Refused("%s isn't approved, so there is nothing to export." % a["name"])
    try:
        base = free_name(p, a, r"\.fbx|_\w+\.png")
        in_use(base)  # before Blender starts, so trying again costs nothing
    except OSError as e:
        hold(p, a, e)
    out = tempfile.mkdtemp(prefix="fbx-", dir=p.path("work"))
    name = os.path.basename(base)  # known before the export, the FBX names its pictures
    try:
        store.write_json(os.path.join(out, "job.json"), {"name": name, "out": out, "models": [os.path.join(p.folder(asset, ok["build"]), "model.glb"), *(f for _, f in simpler(p, asset, ok["build"]))]})
        with blender.slot(p.path("work", "slots"), p.config()["agents"]):
            code, lines = blender.run(exe or blender.find(p.config()["blender"])[0], os.path.join(os.path.dirname(SCRIPT), "export_fbx.py"), [os.path.join(out, "job.json")], timeout=300)
        made = {f[len(name):]: os.path.join(out, f) for f in sorted(os.listdir(out)) if f.startswith(name) and f.endswith((".fbx", ".png"))}
        a = p.state()[0][asset]
        now = a.get("approved")
        if a["status"] != "approved" or not now or now["build"] != ok["build"]:
            return []  # taken back or changed in the meantime
        if ".fbx" not in made:
            mark(p, asset, {**{k: v for k, v in now.items() if k != "held"}, "fbx": "failed", "why": ("\n".join(lines[-3:]) or "Blender stopped without a reason.")[:400]})
            raise Refused("The FBX of %s couldn't be written:\n%s" % (a["name"], "\n".join(lines[-6:])))
        try:
            in_use(base)
            files = place(p, base, made)
        except OSError as e:
            hold(p, a, e)
        before = clear(p, {f: was for f, was in now.get("before", {}).items() if f not in files})
        now = {**{k: v for k, v in now.items() if k not in ("why", "held", "before")}, **({"before": before} if before else {})}
        mark(p, asset, {**now, "fbx": "done", "files": {**now.get("files", {}), **files}, **({"file": next(f for f in files if f.endswith(".fbx"))} if not any(f.endswith(".glb") for f in now.get("files", {})) else {})})
        return sorted(files)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def simpler(p, asset, n):
    """The versions for the distance: [(1, file), (2, file)]."""
    return [(i, f) for i in range(1, 4) if os.path.isfile(f := os.path.join(p.folder(asset, n), "model-%d.glb" % i))]


def free_to_go(p, a):
    """Raises OSError if a delivered file can't be removed, before the first one is. Windows doesn't let go of a file that is open somewhere."""
    for f, was in store.delivered(a).items():
        f = f if os.path.isabs(f) else os.path.join(p.root, f)
        if os.name == "nt" and os.path.isfile(f) and print_of(f) == was:
            open(f, "r+b").close()


@contextlib.contextmanager
def files_first(a, still):
    try:
        yield
    except OSError as e:
        raise Refused("%s %s, %s couldn't be changed: %s. Close the program that has it open and try again." % (a["name"], still, os.path.basename(e.filename or "") or "its file", e.strerror or e))


def take_back(p, asset):
    """Undo: the delivered file goes, unless someone changed it since."""
    a = p.state()[0][asset]
    ok = a.get("approved")
    if ok and "files" in ok:
        for f, was in store.delivered(a).items():
            remove(p, f, was)
        mark(p, asset, None)
    elif ok:
        f = ok["file"] if os.path.isabs(ok["file"]) else os.path.join(p.root, ok["file"])
        src = os.path.join(p.folder(asset, ok["build"]), "model.glb")
        if os.path.isfile(f) and os.path.isfile(src) and filecmp.cmp(src, f, shallow=False):
            os.remove(f)
            for i, src in simpler(p, asset, ok["build"]):
                f2 = "%s_LOD%d.glb" % (f[:-4], i)
                if os.path.isfile(f2) and filecmp.cmp(src, f2, shallow=False):
                    os.remove(f2)
        mark(p, asset, None)


def mark(p, asset, ok):
    d = p.list()
    with store.lock(p.path("work", "list.lock")):
        f = p.path("lists", d["id"] + ".json")
        data = store.read_json(f)
        for r in data["assets"]:
            if r["id"] == asset:
                r.pop("approved", None)
                if ok:
                    r["approved"] = ok
        store.write_json(f, data)


def tidy(p, age=3600):
    """Old models of approved assets take a lot of space. Pictures and the approved build stay."""
    if p.config()["keepOld"]:
        return 0
    gone, now = 0, time.time()
    for a in p.state()[0].values():
        b = store.built(a)
        if a["status"] != "approved" or now - store.last(a)["end"] < age:
            continue
        for c in b[:-1]:
            if c.get("own"):
                continue  # the original is what everything is compared with
            d = p.folder(a["id"], c["n"])
            for f in os.listdir(d) if os.path.isdir(d) else []:
                if not f.startswith(KEEP):
                    os.remove(os.path.join(d, f))
                    gone += 1
    return gone


# ---------- comparing ----------

def style_partners(p, a, state=None):
    """Finished models that show today's style. New assets are held against one of them."""
    state, log = state or p.state()[0], style.changes(p)
    return [o for o in known.nearest(p, a, state, None) if o["id"].startswith("known:") or not style.older(state[o["id"]], log)]


def style_checked(p, a):
    """Raises Refused if nobody has compared the style of the newest build with a finished model, although there is one."""
    if not p.config()["fit"] or a["status"] != "checking":
        return
    n = store.built(a)[-1]["n"]
    if any(f["material"].lower() == "style" and f["build"] == n for f in a["fit"]):
        return
    others = style_partners(p, a)
    if others:
        i, o = a["id"], others[0]["id"]
        raise Refused("Compare the style with a finished asset first, also if they share no material: compare %s --with %s, look at the picture, then fit %s Style %s ok|off \"<colours, lines, level of detail>\" --shapes \"<how large and how regular are the faces, how wide the edges, on both>\". If it is off because the style guide moved on, say so." % (i, o, i, o))


def compare(p, asset, others=(), exe=None):
    """Pictures for Claude's check: next to the reference image, and next to models that are finished."""
    state = p.state()[0]
    a = state.get(asset)
    if a is None or not store.built(a):
        raise Refused("There is no build to compare.")
    late = [o for o in others if o.startswith("known:") and o[6:] not in {k["id"] for k in known.index(p)}]
    if late:
        known.more(p, late, exe)
    folder = p.folder(asset, store.built(a)[-1]["n"])
    pairs = [{**q, "photo": os.path.join(folder, "photo-%d.webp" % q["view"])} for q in templates(p, a)]
    models, near = [], {o["id"]: o for o in known.nearest(p, a, state, None)}
    for x in state.values():  # in a first list nothing is approved yet, then they are compared with each other
        if x["id"] != asset and store.built(x):
            near.setdefault(x["id"], {"model": os.path.join(p.folder(x["id"], store.built(x)[-1]["n"]), "model.glb")})
    for o in others:
        if o not in near:
            raise Refused("%s." % ("Write known:%s, it is a model of the project" % o if "known:" + o in near else "%s can't be compared with itself. Without --with a changed model is put next to its original" % o if o == asset else "%s has no model yet, so it can't serve as a comparison" % o))
        models.append(near[o]["model"])
    old = not others and a.get("origin") and store.built(a)[-1]["n"] > 1  # a changed model stands next to what it was
    if old:
        models.append(os.path.join(p.folder(asset, 1), "model.glb"))
    if not pairs and not models:
        raise Refused("Nothing to compare with: no template image with a known view, and no finished model was named.")
    job = os.path.join(folder, "compare.json")
    out = {"ref": os.path.join(folder, "ref.png"), "beside": os.path.join(folder, "beside.png")}
    store.write_json(job, {**out, "pairs": pairs, "models": [os.path.join(folder, "model.glb")] + models if models else [], "around": bool(old)})
    with blender.slot(p.path("work", "slots"), p.config()["agents"]):
        code, lines = blender.run(exe or blender.find(p.config()["blender"])[0], os.path.join(os.path.dirname(SCRIPT), "compare.py"), [job], timeout=300)
    os.remove(job)
    if not code and others:
        store.write_json(os.path.join(folder, "beside.json"), sorted({*(store.read_json(os.path.join(folder, "beside.json"), []) or []), *others}))
    if code:
        raise Refused("Blender couldn't put them next to each other:\n" + "\n".join(lines[-6:]))
    return {**({"next_to_image": out["ref"]} if pairs else {}), **({"next_to_models": out["beside"], "from_left": [asset, "the original"], "rows": "From the front, from behind, from above. Seen from behind, left and right are swapped. Nothing may differ but what the user asked for."} if old else {"next_to_models": out["beside"], "from_left": [asset, *others], "bottom_row": "All equally large: compare how regular the faces are, the edges and how much detail there is. In the rows above, in real size, no asset should have much larger faces than the others."} if models else {})}


# ---------- user decisions ----------

def decide(p, type_, asset, **data):
    """A decision from the page, with everything that follows from it."""
    if type_ not in store.FROM_USER:
        raise Refused("Unknown decision: " + str(type_))
    if type_ == "undo":
        a = p.state()[0].get(asset)
        if a and store.built(a) and not store.allowed(a, {"type": type_}):  # first the files: if one can't go, nothing has happened
            with files_first(a, "is still approved"):
                free_to_go(p, a)
                if (a.get("origin") or {}).get("replaced", {}).get("build") == store.built(a)[-1]["n"]:
                    own.put_back(p, asset)
                take_back(p, asset)
        return p.add(type_, asset)
    if type_ == "remove" and p.state()[0].get(asset, {}).get("origin"):
        a = p.state()[0][asset]
        with files_first(a, "stays on the list"):
            free_to_go(p, a)
            return own.drop(p, asset)
    if type_ == "approve" and (a := p.state()[0].get(asset)) and not store.allowed(a, {"type": type_, **data}):
        try:
            deliver(p, asset)  # first the file: an approval without one would never be made up for
        except OSError as e:
            raise Refused("%s isn't approved yet, its file couldn't be written to %s: %s. Try again when the folder is there and no other program has the file open." % (a["name"], os.path.dirname(target(p, asset)), e.strerror or e))
    return p.add(type_, asset, **data)


def inbox(p, again=False):
    """What Claude has to react to and hasn't been told yet. again: tell it everything that is still open."""
    seen_file = p.path("work", "seen.json")
    seen = store.read_json(seen_file, {}) or {}
    out, stop = [], p.pauses()
    if stop["t"] > seen.get("pause", 0) or again and stop["on"]:
        out.append({"type": "pause" if stop["on"] else "resume"})
        again = again or not stop["on"]  # everything that is open, so nothing gets lost over the break
    told = seen.get(p.config()["current"], 0)  # approvals and the like are told once, whatever else is said again
    if again:
        seen = {k: seen[k] for k in ("briefs", "style") if k in seen}
    seen["pause"] = stop["t"]
    s = study.setup(p)
    if s.get("want") in study.ASKS and s.get("request", 0) > seen.get("request", 0):
        out.append(study.event(p, s))
        seen["request"] = s["request"]
    learning = study.load(p) or {}
    said = learning.get("answer") if learning.get("step") != "done" else None
    if said and said["t"] > seen.get("study", 0):
        out.append({"type": "study_answer", **{k: said[k] for k in ("question", "answer")}})
        seen["study"] = said["t"]
    d = refs.load(p)
    todo = [n for n, r in d.items() if r["kind"] != "draft" and not r["read"] and r["added"] > seen.get("images", 0)]
    if todo:
        out.append({"type": "read_images", "images": todo})
        seen["images"] = max(r["added"] for r in d.values())
    todo = [n for n, r in d.items() if r["touched"] > seen.get("briefs", 0)]
    if todo:
        out.append({"type": "brief_changed", "images": todo})
        seen["briefs"] = max(r["touched"] for r in d.values())
    touched = (store.read_json(p.path("work", "style.json"), {}) or {}).get("t", 0)
    if touched > seen.get("style", 0):
        taken = clash.handed_over(p)
        out.append({"type": "style_changed", **({"follow_the_images": taken} if taken else {})})
        seen["style"] = touched
    name = p.config()["current"]
    if name:
        state, events = p.state()
        upto = seen.get(name, 0)
        for a in state.values():
            for m in store.needs_claude(a):
                if m["n"] > upto:
                    out.append({"type": m.get("type") or m["kind"], "asset": a["id"], "name": a["name"], "text": m.get("text", ""), **({"person_height": p.config()["height"]} if m.get("kind") == "question" else {}),
                                **({"spots": m["pins"]} if m.get("pins") else {}), **({"build": store.built(a)[-1]["n"]} if store.built(a) else {}), **({"own_model": a["origin"]["file"], "group": a["group"]} if a.get("origin") else {}), "n": m["n"]})
        quiet = [e for e in events if e["n"] > told and e["type"] in ("approve", "undo", "remove", "put_back", "note", "list")]
        out += [{"type": e["type"], **({"asset": e["asset"]} if e["asset"] else {}), **({"text": e["text"]} if e.get("text") else {}), "n": e["n"]} for e in quiet]
        if again and not stop["on"] and any(a["status"] in ("planned", "building", "changes", "checking") for a in state.values()):
            out.append({"type": "continue", "planned": [a["id"] for a in state.values() if a["status"] == "planned"],
                        "unfinished": [a["id"] for a in state.values() if a["status"] in ("building", "changes")],
                        "to_check": [a["id"] for a in state.values() if a["status"] == "checking"]})
        out.sort(key=lambda e: e.get("n", 0))
        if state and all(a["status"] in ("approved", "removed") for a in state.values()) and any(e["type"] == "approve" for e in out):
            out.append({"type": "all_approved"})
        first = store.tests({k: {**a, "status": "planned"} for k, a in state.items()}, p.config()["tests"])
        if first and any(e["type"] == "approve" and e["asset"] in first for e in out) and all(state[i]["status"] in ("approved", "removed") for i in first) and any(a["status"] == "planned" for a in state.values()):
            out.append({"type": "tests_done", "learn_from": first})
        if events:
            seen[name] = max(upto, events[-1]["n"])
    if out:
        store.write_json(seen_file, seen)
    return out


# ---------- groups ----------

def groups(d):
    """The groups in the order the user sees. They keep it, also when their first asset moves away."""
    out = [g for g in d.get("groups", []) if any(a["group"] == g for a in d["assets"])]
    return out + [g for g in dict.fromkeys(a["group"] for a in d["assets"]) if g not in out]


def regroup(p, move, order=None):
    """move(row): the new group of an asset, or None. A script stays with its asset, whatever the group is called."""
    d, state = p.list(), p.state()[0]
    with store.lock(p.path("work", "list.lock")):
        f = p.path("lists", d["id"] + ".json")
        data = store.read_json(f)
        before = groups(data)
        for r in data["assets"]:
            new = move(r)
            if new and new != r["group"]:
                if state[r["id"]]["status"] != "planned" and store.slug(new) != store.slug(r["group"]):
                    r.setdefault("script", store.slug(r["group"]))
                r["group"] = new
        data["groups"] = order(before) if order else before
        data["groups"] = groups(data)
        store.write_json(f, data)


def spelled(p, name):
    """The name of a group, spelled like the one that is there already."""
    name = " ".join(str(name).split())[:40]
    if not name:
        raise Refused("A group needs a name.")
    return next((g for g in groups(p.list()) if g.casefold() == name.casefold()), name)


def set_group(p, asset, name, by="you"):
    a, name = p.state()[0].get(asset), spelled(p, name)
    if a is None:
        raise Refused("There is no asset called %s." % asset)
    if by != "you" and a.get("sorted") == "you":
        raise Refused("The user put %s into %s, so it stays there." % (a["name"], a["group"]))
    regroup(p, lambda r: name if r["id"] == asset else None)
    p.edit_asset(asset, sorted=by)


def rename_group(p, old, new):
    """If there is a group of that name already, the two become one."""
    d = p.list()
    if old not in groups(d):
        raise Refused("There is no group called %s." % old)
    clean = " ".join(str(new).split())[:40]
    new = clean if clean.casefold() == old.casefold() else spelled(p, new)
    if new == old:
        return
    regroup(p, lambda r: new if r["group"] == old else None, lambda L: list(dict.fromkeys(new if g == old and new not in L else g for g in L)))
    refs.regroup(p, d["id"], store.slug(old), store.slug(new))


# ---------- first start ----------

def guide_open(p, state=None):
    """Assets that joined finished ones, while nobody has looked yet whether the style guide covers them."""
    state = state or p.state()[0]
    return [i for i in (store.read_json(p.path("work", "guide.json"), {}) or {}).get(p.list()["id"], []) if i in state and state[i]["status"] == "planned"]


def covers(p, rules=()):
    """The style guide fits the new assets, with these points added under Shape if something was missing."""
    for t in rules:
        style.add_shape(p, t)
    store.write_json(p.path("work", "guide.json"), {**(store.read_json(p.path("work", "guide.json"), {}) or {}), p.list()["id"]: []})


def approve_list(p, title, rows, use="", look=None, add=False):
    """The user is happy with the list. From here on Claude may build. add: more assets for the current list."""
    here = None
    if add:
        here = p.list()["id"]
    more, learned = {}, False
    if use:
        more["use"] = use
    if look and look.get("kind"):
        more["look"] = look
    name = p.save_list(title, rows, here, add)
    refs.attach(p, [(n, x["id"]) for r, x in zip(rows, p.list(name)["assets"][-len(rows):]) for n in r.get("imgs") or []], name)
    if more:
        p.configure(**more)
    if "look" in more:
        text = study.settle(p, look)  # learned from the user's models already, with this list in mind
        learned = bool(text)
        if text and style.marks(look) and not style.signature(p, text):
            text = text.rstrip() + "\n\n## Signature\n\n" + style.marks(look)
        style.write(p, text or style.first(look))
    p.log(name).append("list", **({"text": "The user decided against the style of their own models. Forget what you learned from them, STYLE.md is what counts."} if "look" in more and study.unused(p) else {}))
    state = p.state()[0]
    new = [a for a in state.values() if a["status"] == "planned" and not store.built(a)]
    if new and not learned and style_partners(p, new[0], state):
        store.write_json(p.path("work", "guide.json"), {**(store.read_json(p.path("work", "guide.json"), {}) or {}), name: [a["id"] for a in new]})
    refs.drop_unchosen(p, study.setup(p))
    with_setup = p.path("work", "setup.json")
    if os.path.exists(with_setup):
        os.remove(with_setup)
    return name
