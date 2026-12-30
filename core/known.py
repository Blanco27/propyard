"""Models the user has already. Propyard reads them, keeps small copies and measures new assets against them."""
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import blender
import store
import study
from store import Refused

MOST = 24  # read right away from folders. All others are known by name and read when someone needs them
KINDS = (".glb", ".gltf", ".fbx", ".obj", ".blend")
SKIP = {"node_modules", "library", "temp", ".git", store.FOLDER}
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "in_blender")
sys.path.append(HERE)
import known_names  # noqa: E402


def folder(p, *parts):
    return os.path.join(study.base(p), *parts)


def index(p):
    return store.read_json(folder(p, "index.json"), []) or []


def names(p):
    """Every model that was found, also the ones nobody has read yet: [{id, name, file}]."""
    return store.read_json(folder(p, "all.json"), []) or [{k: i[k] for k in ("id", "name", "file") if k in i} for i in index(p)]


def where(p, f):
    """A file, written so that the same one is always the same text."""
    return os.path.normcase(os.path.normpath(os.path.join(p.root, f)))


def name_all(p, files, at):
    """Every file with its id. A model keeps the id it had, also when others of the same name join it: assets and guides refer to it."""
    ids = {}  # {id: file}
    for n in p.list_names():
        for a in p.list(n)["assets"]:
            if a.get("origin"):
                ids.setdefault(a["origin"]["known"], where(p, a["origin"]["file"]))
    mine, here = {f: i for i, f in ids.items()}, {where(p, f) for f in files}
    for n in store.read_json(os.path.join(at, "all.json"), []) or []:
        f = where(p, n["file"])
        if f in here and f not in mine and n["id"] not in ids:
            ids[n["id"]] = f
            mine[f] = n["id"]
    out, taken = [], set(ids)
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        i = mine.get(where(p, f)) or store.slug(name, taken)
        taken.add(i)
        out.append({"id": i, "name": name.replace("_", " "), "file": f})
    return out


def models(p):
    """The user's own models for the asset list, without the ones Propyard delivered itself: [{id, name, size, tris}], size only if it was read."""
    made = {where(p, f) for n in p.list_names() for a in p.state(n)[0].values() for f in [*store.delivered(a), *([a["origin"]["file"]] if a.get("origin") else [])]}
    have, root = {i["id"]: i for i in index(p)}, p.root + os.sep

    def row(n):
        i, f = have.get(n["id"], {}), n["file"]
        out = {"id": n["id"], "name": n["name"], "file": f[len(root):].replace(os.sep, "/") if f.startswith(root) else f}
        if i.get("stamp"):
            out["bytes"] = i["stamp"][0]
        return {**out, **{k: i[k] for k in (("failed",) if "failed" in i else ("size", "tris", "state", "t", "loses")) if i.get(k)}}
    return [row(n) for n in names(p) if where(p, n["file"]) not in made]


def search(p, words):
    """Models whose name has one of the words in it."""
    words = [w.lower() for w in words]
    have = {i["id"] for i in index(p) if "failed" not in i}
    return [{**n, "read": n["id"] in have} for n in names(p) if any(w in n["name"].lower() or w in n["id"] for w in words)]


def find(root, until=None):
    """until: stop looking at this time, for a quick count while the user is still typing."""
    out = []
    for d, sub, files in os.walk(root):
        if until and time.monotonic() > until:
            break
        sub[:] = sorted(s for s in sub if s.lower() not in SKIP and not s.startswith("."))
        out += [os.path.join(d, f) for f in sorted(files) if f.lower().endswith(KINDS)]
    best = {}  # the same model in several formats counts once
    for f in out:
        k = os.path.splitext(f)[0].lower()
        if k not in best or KINDS.index(os.path.splitext(f)[1].lower()) < KINDS.index(os.path.splitext(best[k])[1].lower()):
            best[k] = f
    return list(best.values())


def count(p, where, seconds=2.5):
    """How many models are in a folder? {found, more}: more if there wasn't enough time to look everywhere."""
    w = os.path.normpath(os.path.join(p.root, os.path.expanduser(where.strip().strip('"'))))
    if not where.strip() or not os.path.isdir(w):
        return {"found": None}
    end = time.monotonic() + seconds
    return {"found": len(find(w, end)), "more": time.monotonic() > end, "quick": MOST}


NOT_MINE = {"packages", "packagecache", "build", "builds", "dist", "obj", "bin", "temp", "tmp", "backup", "backups", "archive", "samples", "examples", "tests", "test", "vendor", "third_party", "thirdparty", "plugins"}


def guess(p, seconds=6):
    """The folder where the project keeps its models, relative to the project, or "" if there is no clear answer."""
    end, inside = time.monotonic() + seconds, {}
    for d, sub, files in os.walk(p.root):
        if time.monotonic() > end:
            return ""
        sub[:] = [s for s in sub if s.lower() not in SKIP | NOT_MINE and not s.startswith(".")]
        n = len({os.path.splitext(f)[0].lower() for f in files if f.lower().endswith(KINDS)})
        while n and len(d) > len(p.root):
            inside[d] = inside.get(d, 0) + n
            d = os.path.dirname(d)
    top = {d: n for d, n in inside.items() if os.path.dirname(d) == p.root}
    total, best = sum(top.values()), ""
    while total >= 3:  # go down as long as one folder holds nearly everything
        d = next((d for d, n in inside.items() if os.path.dirname(d) == (best or p.root) and n >= .8 * total), None)
        if d is None:
            break
        best = d
    return os.path.relpath(best, p.root).replace(os.sep, "/") if best else ""


def drives():
    return ["%s:\\" % c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir("%s:\\" % c)] if os.name == "nt" else ["/"]


def browse(p, where="", seconds=1.5):
    """One folder for the chooser on the page: its folders with the number of models in them. "/" on Windows lists the drives."""
    if where == "/" and os.name == "nt":
        return {"path": "/", "name": "This computer", "use": "", "up": None, "found": 0, "folders": [{"name": d, "path": d, "found": None} for d in drives()]}
    w = os.path.normpath(os.path.join(p.root, os.path.expanduser(where)))
    if not os.path.isdir(w):
        w = p.root
    end, out = time.monotonic() + seconds, []
    try:
        names = sorted((e for e in os.scandir(w) if e.is_dir() and not e.name.startswith((".", "$")) and e.name.lower() not in SKIP), key=lambda e: e.name.lower())
    except OSError:
        raise Refused("This folder can't be opened.")
    for e in names:
        late = time.monotonic() > end
        n = None if late else len(find(e.path, min(end, time.monotonic() + .4)))
        out.append({"name": e.name, "path": e.path, "found": n if n or not late and time.monotonic() < end else None})
    root, inside = os.path.normcase(p.root), os.path.normcase(w)
    within = inside == root or inside.startswith(root.rstrip(os.sep) + os.sep)
    up = os.path.dirname(w)
    here = len({os.path.splitext(f)[0].lower() for f in os.listdir(w) if f.lower().endswith(KINDS)})
    return {"path": w, "name": os.path.basename(w) or w, "use": os.path.relpath(w, p.root).replace(os.sep, "/") if within else w, "within": within,
            "up": up if up != w else ("/" if os.name == "nt" else None), "here": here, "found": here + sum(f["found"] or 0 for f in out), "more": any(f["found"] is None for f in out), "folders": out}


def spread(files, n):
    """n files from all subfolders and all file sizes, so that no kind of thing is missing. The same ones every time."""
    if n >= len(files):
        return list(files)
    dirs = {}
    for f in files:
        dirs.setdefault(os.path.dirname(f), []).append(f)
    groups = sorted(dirs.items())
    if len(groups) > n:
        groups = [groups[i * len(groups) // n] for i in range(n)]
    share = {d: 1 for d, _ in groups} if n else {}
    while sum(share.values()) < n:  # the next one goes to the folder with the fewest picks for its size
        d, _ = max(((d, l) for d, l in groups if share[d] < len(l)), key=lambda x: len(x[1]) / (share[x[0]] + 1))
        share[d] += 1
    out = []
    for d, l in groups[:n]:
        l = sorted(l, key=lambda f: (os.path.getsize(f), f))
        out += [l[(2 * i + 1) * len(l) // (2 * share[d])] for i in range(share[d])]
    return sorted(out, key=files.index)


def read(p, where, exe=None, full=False):
    files, named = [], []  # single files are always read, folders fill up to MOST
    for w in [where] if isinstance(where, str) else where:
        w = os.path.normpath(os.path.join(p.root, os.path.expanduser(w.strip().strip('"'))))  # Windows copies a path with quotes
        got = find(w) if os.path.isdir(w) else [w] if w.lower().endswith(KINDS) and os.path.isfile(w) else None
        if got is None:
            raise Refused("There is no folder %s." % w)
        if not got:
            raise Refused("There are no models in %s. Propyard reads %s." % (w, ", ".join(KINDS)))
        files += [f for f in got if f not in files]
        named += [f for f in got if not os.path.isdir(w) and f not in named]
    total = len(files)
    look = study.wanted(p)
    live = look is not None
    k = study.of(p, look) if live else study.key(p, where, full)
    at, stamp = study.base(p, k), [[f, os.path.getsize(f), int(os.path.getmtime(f))] for f in files]
    d = study.load(p, at)
    if d and d["step"] == "read" and time.time() - d["t"] < 60:
        study.point(p, k)
        raise Refused("These models are being read already. Wait until the running known is done.")
    every = name_all(p, files, at)
    if stamp == store.read_json(os.path.join(at, "files.json")) and every == (store.read_json(os.path.join(at, "all.json")) or every):  # read before, and nothing changed since
        study.point(p, k)
        out = index(p)
        if live and not d:
            good = [i["id"] for i in out if "failed" not in i]
            study.begin(p, good, total, full, look["folder"])
            study.reading_done(p, read=good)
        return out, total
    exe = exe or blender.find(p.config()["blender"])[0]
    rest = [n for n in every if n["file"] not in named]
    room = len(rest) if full else min(len(rest), max(0, MOST - len(named)))
    picked = set(spread([n["file"] for n in rest], room))
    first = [n for n in every if n["file"] in named] + [n for n in rest if n["file"] in picked]
    shutil.rmtree(at, ignore_errors=True)
    study.point(p, k)
    if live:
        study.begin(p, [n["id"] for n in first], total, full, look["folder"])

    def still():
        now = study.wanted(p) if live else None
        if study.current(p) != k or live and (now is None or study.of(p, now) != k):
            raise Refused("The user chose something else in the meantime, so reading stopped. Run wait.")
    try:
        out = _read(p, first, exe, at, (lambda i: study.read_one(p, i, at)) if live else None, still)
        still()
    except Refused:
        if os.path.exists(study.path(p, at)):
            os.remove(study.path(p, at))
        raise
    store.write_json(os.path.join(at, "all.json"), every)
    store.write_json(os.path.join(at, "index.json"), out)
    store.write_json(os.path.join(at, "files.json"), stamp)
    _pictures(p, exe)
    if live:
        study.reading_done(p, at)
    return out, total


def more(p, ids, exe=None):
    """Reads further models that so far were known by name only. Agents ask for them while others build."""
    ids = [(i[6:] if i.startswith("known:") else i).lower() for i in ids]
    every, have = {n["id"]: n for n in names(p)}, {i["id"] for i in index(p) if "failed" not in i}
    odd = [i for i in ids if i not in every]
    if odd:
        raise Refused("There is no model called %s. Search with: known --find <word>." % ", ".join(odd))
    todo = [every[i] for i in dict.fromkeys(ids) if i not in have]
    if todo:
        out = _read(p, todo, exe or blender.find(p.config()["blender"])[0], folder(p))
        with store.lock(p.path("work", "known.lock")):
            fresh = {o["id"] for o in out}
            store.write_json(folder(p, "index.json"), [i for i in index(p) if i["id"] not in fresh] + out)
    return [i for i in index(p) if i["id"] in ids]


PICTURES = (".png", ".jpg", ".jpeg", ".tga", ".webp", ".tif", ".tiff", ".bmp", ".psd")


def pictures(files, root, seconds=10):
    """Engines keep pictures in folders of their own, then the model file doesn't find them: {folder of the model: {plain name: picture}}, looked for beside the model and one folder up, but never above the project."""
    end, seen, out = time.monotonic() + seconds, {}, {}
    for d in sorted({os.path.dirname(f) for f in files}):
        up = d if os.path.normcase(d) == os.path.normcase(root) or os.path.dirname(os.path.dirname(d)) == os.path.dirname(d) else os.path.dirname(d)
        if up not in seen:
            seen[up] = {}
            for at, sub, names_ in os.walk(up):
                if time.monotonic() > end:
                    break
                sub[:] = sorted(s for s in sub if s.lower() not in SKIP and not s.startswith("."))
                for n in sorted(names_):
                    stem, ext = os.path.splitext(n)
                    if ext.lower() in PICTURES:
                        k, colours = known_names.plain(stem)
                        if colours:
                            seen[up].setdefault(k, os.path.join(at, n))
        out[d] = seen[up]
    return out


def _read(p, jobs, exe, at, on_done=None, still=None, slots=None):
    conf = p.config()
    around = pictures([j["file"] for j in jobs if j["file"].lower().endswith((".fbx", ".obj"))], p.root)

    def one(job):
        name, f = job["id"], job["file"]
        if still:
            still()
        out = os.path.join(at, name)
        os.makedirs(out, exist_ok=True)
        store.write_json(os.path.join(out, "job.json"), {"file": f, "out": out, "pictures": around.get(os.path.dirname(f), {})})
        info = {**job, "t": round(time.time()), "stamp": [os.path.getsize(f), int(os.path.getmtime(f))] if os.path.isfile(f) else None}

        def line(t):
            if t.startswith("@@MODEL@@"):
                info.update(store.json.loads(t[9:]))
        with blender.slot(p.path("work", slots[0] if slots else "slots"), slots[1] if slots else conf["agents"]):
            code, lines = blender.run(exe, os.path.join(HERE, "read_model.py"), [os.path.join(out, "job.json")], timeout=300, on_line=line)
        if "tris" not in info and code is not None:  # with much going on at once Blender fails now and then
            code, lines = blender.run(exe, os.path.join(HERE, "read_model.py"), [os.path.join(out, "job.json")], timeout=300, on_line=line)
            if "tris" in info:
                info.pop("text", None)
        if "tris" not in info:
            info["failed"] = info.get("text") or ("It took longer than 5 minutes." if code is None else "Blender can't read this file.")
            shutil.rmtree(out, ignore_errors=True)
        else:
            if os.path.exists(os.path.join(out, "job.json")):
                os.remove(os.path.join(out, "job.json"))
            if on_done:
                on_done(name)
        return info
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, jobs))


SHEET = 48


def sheets(p):
    """The overview pictures and the models on them, six in a row: [{picture, models}]."""
    good = [i["id"] for i in index(p) if "failed" not in i]
    parts = [good[i:i + SHEET] for i in range(0, len(good), SHEET)]
    return [{"picture": folder(p, "all.png" if len(parts) == 1 else "all-%d.png" % (k + 1)), "models": m} for k, m in enumerate(parts)]


def measure(p, ids, exe=None):
    """Real sizes and colours of models: known ones by id, or files."""
    every, todo = {n["id"]: n["file"] for n in names(p)}, {}
    for i in ids:
        i = i[6:] if i.startswith("known:") else i
        f = every.get(i.lower()) or os.path.normpath(os.path.join(p.root, i))
        if not os.path.isfile(f):
            raise Refused("There is no model called %s. Search with: known --find <word>." % i)
        todo[i.lower() if i.lower() in every else i] = f
    if len(todo) > 12:
        raise Refused("At most twelve at once.")
    at = os.path.join(folder(p), "measure-%d.json" % os.getpid())
    store.write_json(at, {"models": todo})
    out = {}

    def line(t):
        if t.startswith("@@MEASURED@@"):
            out.update(store.json.loads(t[12:])["models"])
    try:
        with blender.slot(p.path("work", "slots"), p.config()["agents"]):
            blender.run(exe or blender.find(p.config()["blender"])[0], os.path.join(HERE, "measure.py"), [at], timeout=600, on_line=line)
    finally:
        os.remove(at)
    if not out:
        raise Refused("Blender couldn't measure these models. Try fewer at once.")
    return out


def _pictures(p, exe):
    todo = [{"pictures": [os.path.join(folder(p, i), "thumb.webp") for i in s["models"]], "names": s["models"], "out": s["picture"]} for s in sheets(p)]
    if todo:
        store.write_json(folder(p, "job.json"), {"sheets": todo})
        blender.run(exe, os.path.join(HERE, "compare.py"), [folder(p, "job.json")], timeout=600)


SMALL_WORDS = set("the and for with from into onto its one two three four has have are not but out top low old new large small that this each over under without where which".split())


def _terms(text):
    """The words of a name or a sentence, BrickWallB and brick-wall-b read the same."""
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[a-z]{3,}", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(text)).lower())} - SMALL_WORDS


def _praised(p, words):
    """{id: how well it suits}: models the style guide names as an example, in the lines about what this asset is or is made of."""
    out = {}
    try:
        with open(p.path("STYLE.md"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        ids = re.findall(r"known:([a-z0-9-]+)", line)
        topic = _terms(line.lstrip("- *").split(":")[0])
        if ids and topic & words:
            for i in ids:
                out["known:" + i] = out.get("known:" + i, 0) + 1
    return out


def nearest(p, asset, state, most=6):
    """Finished models that suit a comparison: same group, same materials, similar thing, similar size. most=None: all of them."""
    def words(names):
        return {w for n in names or [] for w in store.slug(re.sub(r" rough .*", "", n)).split("-") if len(w) > 2 and not w.isdigit()}
    mine = store.built(asset)
    here = words(mine[-1].get("materials")) if mine else set()
    used = set((mine[-1].get("parts") if mine else None) or asset.get("uses") or [])
    shows = (store.read_json(p.path("kit", "links.json"), {}) or {}).get("shows", {})
    big, out = sorted(asset["size"]), []
    about = _terms(asset.get("name", "")) | _terms(asset.get("desc", "")) | {t for n in used for t in _terms(n)}
    praised = _praised(p, about) if about else {}
    for a in state.values():
        if a["status"] == "approved" and a["id"] != asset["id"]:
            b = store.built(a)[-1]
            out.append({"id": a["id"], "name": a["name"], "size": b["size"], "materials": b.get("materials", []), "parts": b.get("parts") or [], "same": a["group"] == asset["group"], "model": os.path.join(p.folder(a["id"], b["n"]), "model.glb")})
    for k in [] if study.unused(p) else index(p):
        if "failed" not in k:
            out.append({"id": "known:" + k["id"], "name": k["name"], "size": k["size"], "materials": k.get("materials", []), "parts": shows.get("known:" + k["id"], []), "same": False, "model": folder(p, k["id"], "model.glb")})
    for o in out:
        near = [min(x, y) / max(x, y, 1e-6) for x, y in zip(sorted(o["size"]), big)]  # all three sides: a table is as wide as a hut, but not as high
        o["shares"] = sorted(used & set(o.pop("parts", [])))
        o["score"] = 4 * len(o["shares"]) + 3 * len(here & words(o["materials"])) + 2 * o.pop("same") + 2 * min(2, len(about & _terms(o["name"]))) + 2 * min(2, praised.get(o["id"], 0)) + 2 * sum(near) / max(1, len(near))
    return sorted(out, key=lambda o: -o["score"])[:most]
