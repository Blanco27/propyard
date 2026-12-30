"""The user's own models as assets: open one, change a copy, and put the new version in the place of the original if the user wants that."""
import os
import shutil
import tempfile
import time

import blender
import known
import limits
import store
import work
from store import Refused

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "in_blender")
WRITES = (".glb", ".fbx")  # what can be put in the place of an original


def entry(p, kid):
    return next((i for i in known.index(p) if i["id"] == kid), None)


def stamp(f):
    try:
        s = os.stat(f)
        return [s.st_size, int(s.st_mtime)]
    except OSError:
        return None


def note(p, kid, new):
    """Changes what is known about one model."""
    with store.lock(p.path("work", "known.lock")):
        store.write_json(known.folder(p, "index.json"), [i for i in known.index(p) if i["id"] != kid] + [new])


def look(p, kid, exe=None):
    """The user opens a model: read it now if nobody has yet, or again if the file is another one than back then."""
    n, have = next((n for n in known.names(p) if n["id"] == kid), None), entry(p, kid)
    if n is None:
        raise Refused("There is no model called %s." % kid)
    now, good = stamp(n["file"]), have is not None and "failed" not in have
    if now is None:
        if not good:
            note(p, kid, {**n, "failed": "The file isn't there any more: %s" % work.short(p, n["file"])})
        elif have.get("state") != "gone":
            note(p, kid, {**have, "state": "gone"})
        return
    was = have and (have.get("stamp") or next((s[1:] for s in store.read_json(known.folder(p, "files.json"), []) or [] if s[0] == n["file"]), None))
    if good and was == now and os.path.isfile(known.folder(p, kid, "model.glb")):
        if have.get("state") == "gone":
            note(p, kid, {k: v for k, v in have.items() if k != "state"})
        return
    tmp = tempfile.mkdtemp(prefix="open-", dir=p.path("work"))
    try:
        out = known._read(p, [n], exe or blender.find(p.config()["blender"])[0], tmp, slots=("slots-page", 1))[0]  # never waits for the agents
        if "failed" in out:
            note(p, kid, {**have, "stamp": now, "state": "broken"} if good else out)
            return
        shutil.rmtree(known.folder(p, kid), ignore_errors=True)
        shutil.move(os.path.join(tmp, kid), known.folder(p, kid))
        note(p, kid, {**out, **({"state": "changed"} if good else {})})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def adopt(p, kid, text="", pins=()):
    """The first wish turns a model into an asset. Its original is build 1, the file of the user isn't touched. Returns the id of the asset."""
    if not text.strip() and not any(q.get("note", "").strip() for q in pins):
        raise Refused("Write what should change.")
    d, k = p.list(), entry(p, kid)
    there = next((a["id"] for a in d["assets"] if k and a.get("origin") and known.where(p, a["origin"]["file"]) == known.where(p, k["file"])), None)  # the file counts, ids moved in older versions
    if there:
        return there
    if k is None or "failed" in k or not os.path.isfile(known.folder(p, kid, "model.glb")):
        raise Refused("This model hasn't been opened yet.")
    now = stamp(k["file"])
    if now and k.get("stamp") and now != k["stamp"]:
        raise Refused("The file changed a moment ago. Open the model again to see how it looks now.")
    base = p.path("work", d["id"])
    asset = store.slug(k["name"], {a["id"] for a in d["assets"]} | (set(os.listdir(base)) if os.path.isdir(base) else set()))
    row = {"id": asset, "name": k["name"], "group": group_for(p, k), "desc": "", "size": k["size"], "refs": [],
           "origin": {"known": kid, "file": work.short(p, k["file"]), "bytes": (now or k.get("stamp") or [0])[0], "stamp": now, "was": work.print_of(k["file"]) if now else "", "t": k.get("t", 0),
                      "scale": k.get("scale", 1), "loses": k.get("loses", []), "state": k.get("state", "") if now else "gone"}}
    if k["tris"] > limits.of(p, row):  # what the user made themselves is allowed to them
        row["limit"] = -(-k["tris"] // 500) * 500
    f = p.folder(asset, 1)
    os.makedirs(f)
    for n in ("model.glb", "thumb.webp"):
        shutil.copyfile(known.folder(p, kid, n), os.path.join(f, n))
    with store.lock(p.path("work", "list.lock")):
        data = store.read_json(p.path("lists", d["id"] + ".json"))
        data["assets"].append(row)
        store.write_json(p.path("lists", d["id"] + ".json"), data)
    p.add("adopt", asset, tris=k["tris"], size=k["size"], materials=k.get("materials", []), **({"at": k["at"]} if k.get("at") else {}))
    return asset


def group_for(p, k):
    """A first guess where it belongs: like the asset it resembles most. Claude or the user can change it."""
    state = {i: a for i, a in p.state()[0].items() if not home(a)}
    if not state:
        return "Assets"
    like = known.nearest(p, {"id": "", "group": "", "size": k["size"], "clips": [{"type": "build", "end": 1, "materials": k.get("materials", [])}]}, state, None)
    best = next((o["id"] for o in like if o["id"] in state), None)
    return state[best]["group"] if best else next(iter(state.values()))["group"]


def home(a):
    """Still a model of the user. Once its original is replaced it is an asset like the others."""
    return bool(a.get("origin")) and not a["origin"].get("replaced")


def shots(p, asset, exe=None):
    """The eight photos of the original and a list of its pieces, for the page and for the agent."""
    f = p.folder(asset, 1)
    done = lambda: os.path.isfile(os.path.join(f, "pieces.json"))
    if done():
        return
    with blender.slot(p.path("work", "slots-page"), 1):
        if done():
            return
        job = os.path.join(f, "job.json")
        store.write_json(job, {"model": os.path.join(f, "model.glb"), "out": f, "photo": p.config()["photo"]})
        code, lines = blender.run(exe or blender.find(p.config()["blender"])[0], os.path.join(HERE, "own_model.py"), [job], timeout=600)
        os.remove(job)
        if not done():
            raise Refused("Blender couldn't photograph the original:\n" + "\n".join(lines[-6:]))
        if asset in p.state()[0]:
            p.add("photos", asset, count=8, build=1)


# ---------- the original ----------

def whole(p, f):
    return f if os.path.isabs(f) else os.path.join(p.root, f)


def save(p, asset, **new):
    o = p.state()[0][asset]["origin"]
    p.edit_asset(asset, origin={k: v for k, v in {**o, **new}.items() if v is not None})


def watch(p, asset):
    """Has the file of the user changed, or is it gone? The page looks when an asset is opened."""
    a = p.state()[0].get(asset)
    if not a or not a.get("origin"):
        return
    o = a["origin"]
    f, r = whole(p, o["file"]), o.get("replaced")
    if not os.path.isfile(f):
        s = "gone"
    elif r:
        s = "" if stamp(f) == r.get("stamp") or work.print_of(f) == r["print"] else "changed"
    else:
        s = "" if stamp(f) == o.get("stamp") or work.print_of(f) == o["was"] else "changed"
    if s != o.get("state", ""):
        save(p, asset, state=s)


def put(source, f):
    """The new content is complete before the old one goes."""
    tmp = f + ".propyard-new"
    try:
        shutil.copyfile(source, tmp)
        os.replace(tmp, f)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def keep(p, asset, f):
    """A copy of a file of the user, checked before anything happens to the file itself."""
    d = p.path("originals", asset)
    os.makedirs(d, exist_ok=True)
    name, i = os.path.basename(f), 2
    while os.path.exists(os.path.join(d, name)):
        name, i = "%d-%s" % (i, os.path.basename(f)), i + 1
    shutil.copy2(f, os.path.join(d, name))
    if work.print_of(os.path.join(d, name)) != work.print_of(f):
        raise Refused("The copy of your original couldn't be checked, so nothing was replaced.")
    return os.path.join(d, name)


def replace(p, asset, exe=None):
    """Puts the approved build in the place of the original, under the same name. A copy of the original stays."""
    a = p.state()[0].get(asset)
    if not a or not a.get("origin"):
        raise Refused("This asset has no original.")
    o, ok = a["origin"], a.get("approved")
    if a["status"] != "approved" or not ok:
        raise Refused("Only an approved version can replace the original.")
    f, ext, r = whole(p, o["file"]), os.path.splitext(o["file"])[1].lower(), o.get("replaced")
    if ext not in WRITES:
        raise Refused("Propyard can't write %s files, so your original stays." % ext)
    if not os.path.isfile(f):
        raise Refused("%s isn't there any more, so there is nothing to replace." % o["file"])
    if r and r["build"] == ok["build"]:
        return
    model, tmp = os.path.join(p.folder(asset, ok["build"]), "model.glb"), tempfile.mkdtemp(prefix="replace-", dir=p.path("work"))
    try:
        name, extra = os.path.splitext(os.path.basename(f))[0], []
        if ext == ".fbx" or abs(o.get("scale", 1) - 1) > 1e-6:  # back to the size the file had
            store.write_json(os.path.join(tmp, "job.json"), {"name": name, "out": tmp, "models": [model], "scale": 1 / o.get("scale", 1), "as": ext[1:]})
            with blender.slot(p.path("work", "slots-page"), 1):
                code, lines = blender.run(exe or blender.find(p.config()["blender"])[0], os.path.join(HERE, "export_fbx.py"), [os.path.join(tmp, "job.json")], timeout=300)
            model = os.path.join(tmp, name + ext)
            if not os.path.isfile(model):
                raise Refused("Blender couldn't write the new version, so your original stays:\n" + "\n".join(lines[-4:]))
            extra = [n for n in sorted(os.listdir(tmp)) if n.endswith(".png")]
        saved = dict(r["saved"]) if r else {}  # {file of the user: its copy}
        folder = os.path.dirname(f)
        for t in [f, *(os.path.join(folder, n) for n in extra)]:
            ours = r and work.short(p, t) in r["files"] and os.path.isfile(t) and work.print_of(t) == r["files"][work.short(p, t)]
            if os.path.isfile(t) and not ours:  # also when somebody changed it since the last time
                c = keep(p, asset, t)
                saved.setdefault(work.short(p, t), work.short(p, c))
        files = {}
        for n in extra:  # the pictures first: a model without them would look wrong
            put(os.path.join(tmp, n), os.path.join(folder, n))
            files[work.short(p, os.path.join(folder, n))] = work.print_of(os.path.join(folder, n))
        put(model, f)
        files[work.short(p, f)] = work.print_of(f)
        files = {**(r["files"] if r else {}), **files}
        save(p, asset, state="", replaced={"build": ok["build"], "t": time.time(), "print": files[work.short(p, f)], "stamp": stamp(f), "files": files, "saved": saved, "copy": saved[work.short(p, f)]})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def put_back(p, asset):
    """The original returns to its place. What came with the new version goes, unless somebody changed it since."""
    a = p.state()[0].get(asset)
    r = ((a or {}).get("origin") or {}).get("replaced")
    if not r:
        raise Refused("The original is in its place already.")
    f = whole(p, a["origin"]["file"])
    if os.path.isfile(f) and work.print_of(f) != r["print"]:
        raise Refused("%s was changed after it was replaced, so it stays. Your original is in %s." % (a["origin"]["file"], r["copy"]))
    if not os.path.isfile(whole(p, r["copy"])):
        raise Refused("The copy of your original isn't there any more: %s" % r["copy"])
    os.makedirs(os.path.dirname(f), exist_ok=True)
    for t, was in r["files"].items():
        t = whole(p, t)
        c = r["saved"].get(work.short(p, t))
        if t != f and os.path.isfile(t) and work.print_of(t) != was:
            continue
        if c and os.path.isfile(whole(p, c)):
            put(whole(p, c), t)
            shutil.copystat(whole(p, c), t)  # exactly as it was, with its date
        elif t != f and os.path.isfile(t):
            os.remove(t)
    save(p, asset, state="", stamp=stamp(f), was=work.print_of(f), replaced=None)


def drop(p, asset):
    """The user doesn't want the change any more: everything is as it was, and the model is one of theirs again."""
    if p.state()[0][asset]["origin"].get("replaced"):
        put_back(p, asset)
    work.take_back(p, asset)
    p.add("remove", asset)
    d = p.list()
    with store.lock(p.path("work", "list.lock")):
        f = p.path("lists", d["id"] + ".json")
        data = store.read_json(f)
        data["assets"] = [a for a in data["assets"] if a["id"] != asset]
        store.write_json(f, data)
