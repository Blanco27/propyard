#!/usr/bin/env python3
"""Propyard: the one command Claude uses. python propyard.py <command> --help"""
import argparse
import json
import os
import re
import shlex
import shutil
import sys
import time

if sys.version_info < (3, 9):
    sys.exit("Propyard needs Python 3.9 or newer, this is %d.%d." % sys.version_info[:2])
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender  # noqa: E402
import clash  # noqa: E402
import study as study_  # noqa: E402
import known as known_models  # noqa: E402
import limits  # noqa: E402
import own  # noqa: E402
import refs  # noqa: E402
import shared
import store  # noqa: E402
import style  # noqa: E402
import work  # noqa: E402

BUSY = 900  # Claude may think this long before the page says it isn't running


def find_root(start):
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, store.FOLDER)):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.abspath(start)
        d = up


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=1))


def doctor(p, a):
    out = {"python": "%d.%d" % sys.version_info[:2], "project": p.root, "first_start": p.new}
    try:
        exe, v = blender.find(p.config()["blender"])
        out["blender"] = "%d.%d.%d" % v
        out["blender_path"] = exe
    except blender.NoBlender as e:
        out["problem"] = str(e)
    show(out)
    return 1 if "problem" in out else 0


def serve(p, a):
    import server
    import webbrowser
    url, shown = server.running(p)

    def ready(u, is_open):
        print(u, flush=True)
        # A page from last time connects again by itself. Give it a moment before opening another one.
        end = time.monotonic() + 5
        while a.open and not is_open():
            if time.monotonic() > end:
                if not os.environ.get("PROPYARD_NO_BROWSER"):  # tests must never open the user's browser
                    webbrowser.open(u)
                return
            time.sleep(.2)
        if a.open:
            print("The page is already open in the browser.", flush=True)
    if url:
        return ready(url, lambda: shown)
    p.beat(120)  # time to start waiting
    server.serve(p.root, ready)


def suggest(p, a):
    with open(a.file, encoding="utf-8") as f:
        rows = json.load(f)
    rows = rows["assets"] if isinstance(rows, dict) else rows
    if a.add and not any(f.endswith(".json") for f in (os.listdir(p.path("lists")) if os.path.isdir(p.path("lists")) else [])):
        raise store.Refused("There is no list yet that these could join. Leave out --add.")
    with study_.edit(p):
        _suggest(p, a, rows)
    study_.finish(p)


def _suggest(p, a, rows):
    study_.check(p, a.request)
    s = study_.setup(p)
    if s.get("ask") == "style" and not s.get("ready"):
        raise store.Refused("The list stays as the user has it, only the style was asked for. End with study --guide.")
    if study_.learning(p) and s["look"]["kind"] != "match" and not study_.learned(p, s["look"]):
        raise store.Refused("The user sees the style guide above the list. Write it to %s first, then study --guide, then suggest." % study_.draft(p))
    if a.signature and not style.has_sign(p):  # Claude found a mark on the images, the user can still change it
        s["look"] = {**(s.get("look") or {}), "sign": " ".join(a.signature.split())[:400]}
        store.write_json(p.path("work", "setup.json"), s)
    for i, r in enumerate(rows if isinstance(rows, list) else [None], 1):
        who = "Asset %d" % i + (" (%s)" % r["name"] if isinstance(r, dict) and r.get("name") else "")
        gone = [k for k in ("name", "desc", "size") if not r.get(k)] if isinstance(r, dict) else ["name", "desc", "size"]
        if gone:
            raise store.Refused("%s has no %s. Every asset looks like {\"name\": \"Chair\", \"desc\": \"...\", \"size\": [width, depth, height in metres], \"group\": \"Furniture\"}." % (who, " and no ".join(gone)))
        if not isinstance(r["size"], list) or len(r["size"]) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in r["size"]):
            raise store.Refused("%s needs a size of three numbers: width, depth and height in metres." % who)
    odd = sorted({str(r["kind"]) for r in rows if r.get("kind") and r["kind"] not in limits.kinds(p)})
    if odd:
        raise store.Refused("Unknown kind: %s. Use one of: %s." % (", ".join(odd), ", ".join(limits.kinds(p))))
    clean = [{"name": str(r["name"]), "desc": str(r["desc"]), "size": [float(x) for x in r["size"]], "group": str(r.get("group", "")), **({"kindof": r["kind"]} if r.get("kind") in limits.kinds(p) else {}), **({"uses": [str(x) for x in r["uses"]]} if isinstance(r.get("uses"), list) else {}), **({"sign": True} if r.get("sign") is True and style.has_sign(p) else {})} for r in rows]
    had = s.get("rows") or []
    for i, r in enumerate(clean):  # images the user put on a row stay there
        same = next((o for o in had if o.get("name", "").strip() == r["name"].strip()), had[i] if len(had) == len(clean) else {})
        if same.get("imgs"):
            r["imgs"] = same["imgs"]
    if not s.get("want") and not s.get("step"):  # the list began in the chat, the page goes straight to it
        s.update(chat=True, step=3, seen=3, quick=True, asked=time.time())
    if a.add:
        s["add"] = True
    s.update(rows=clean, ready=True, title=a.title or s.get("title") or "Assets", want="")
    store.write_json(p.path("work", "setup.json"), s)
    print("%d assets are on the page. The user approves the list there, wait for it." % len(clean) + (" %d of them carry the signature. Before this list it was %d of %d." % (sum(bool(r.get("sign")) for r in clean), *style.signed(p)) if style.has_sign(p) else ""))


INSIDE = {True: "Openings: whatever stands open or can be looked into gets an inside with something to see, unless the user says otherwise for an asset.",
          False: "Openings: the user wants insides plain. Clean, closed surfaces where one can look in, no furniture and no things, unless they ask for it for an asset."}


GUIDE = "Look first whether the style guide says how such things are shaped (plants, cloth, animals, stone ...), see New kinds of things in the skill. Then run covers, with --rule for what was missing."


def covers(p, a):
    work.covers(p, a.rule or [])
    print("%s Agents can start." % ("Added to the style guide under Shape." if a.rule else "The style guide stays as it is."))


def python():
    """What agents write to run this command. A plain name where it leads to the Python that runs now, many Macs have no "python"."""
    same = lambda n: (w := shutil.which(n)) and os.path.realpath(w) == os.path.realpath(sys.executable or "")
    if os.name == "nt" or same("python"):  # on Windows it is always called python, and PowerShell wouldn't run a path in quotes
        return "python"
    return "python3" if same("python3") or not sys.executable else shlex.quote(sys.executable)


def brief(p, a):
    """Everything a build agent needs, nothing it has to look up."""
    state = p.state()[0]
    mine = [x for x in state.values() if store.slug(x["group"]) == store.slug(a.group) and (x["status"] in ("planned", "building", "changes"))]
    if a.only:
        mine = [x for x in mine if x["id"] in a.only]
    if not mine:
        raise store.Refused("There is nothing to build in the group %s." % a.group)
    if not all(x.get("origin") for x in mine):
        shared.ready(p, state)
        if work.guide_open(p, state):
            raise store.Refused("New assets joined finished ones. " + GUIDE)
    me = "%s \"%s\" --root \"%s\"" % (python(), os.path.abspath(__file__), p.root)
    guide = p.path("STYLE.md")
    before = all(x.get("origin") for x in mine)  # only models the user had, each has a script of its own
    out = ["# Your assets", "", *([] if before else ["Script: `%s` with `def build(asset)`" % p.path("scripts", store.slug(a.group) + ".py")]), "Command: `%s`" % me, "Builds per asset in this round: at most %d%s" % (p.config()["max"], "".join(", %s has %d left" % (x["id"], max(0, p.config()["max"] - len(store.this_round(x)))) for x in mine if store.this_round(x))), "The person the user compares sizes with is %.2f m tall." % p.config()["height"], *([] if before else [INSIDE[p.config()["inside"]]]), ""]
    images = refs.load(p)
    for x in mine:
        out.append("- **%s** (id `%s`), width %g, depth %g, height %g m%s: %s" % (x["name"], x["id"], *x["size"], " before the change" if x.get("origin") else "", x["desc"]))
        out.append("  - Triangles: at most {:,} for the shape. Lines from kit.outline and layers from kit.shell and kit.glass are counted apart and may add as many again. Everything else belongs to the shape, also kit.draw.".format(limits.of(p, x)))
        if x.get("origin"):
            out += from_before(p, x)
        elif x.get("script"):
            out.append("  - Script of its own: `%s`, it was in another group when it was built" % p.path("scripts", x["script"] + ".py"))
        sp = limits.spec(p, x)
        out.append("  - Painted patterns are baked into one picture of %d pixels.%s" % (sp["texture"], " %d simpler versions for the distance are made from your model, look at `levels.png`: nothing may tear or vanish that shapes the outline." % len(sp["far"]) if sp["far"] else ""))
        old = store.built(x)[-1] if store.built(x) else {}
        if old.get("lines") is not None and old["tris"] - old["lines"] > limits.of(p, x) * 1.02:
            out.append("  - The last build has {:,}, so it has to get lighter. Save where nobody sees it.".format(old["tris"] - old["lines"]))
        if style.signature(p):
            out.append("  - Signature: %s" % ("yes, this asset carries the mark, see the style guide." if x.get("sign") else "none on this one, even if it would suit. The lead gave it to others."))
        out.append("  - Comic lines: %s" % {"none": "none. Shape, colour steps and real gaps have to carry the look, `kit.outline` and dark lines from `kit.draw` are left out.", "inner": "inner lines only (creases, cracks, plates). No line around the outline, `kit.outline` is left out.",
                                            "all": "all, around the outline with `kit.outline` and inside with `kit.draw`."}[limits.lines(p, x)[0]])
        if x.get("idea"):
            out.append("  - Special about it: %s" % x["idea"])
        fresh = max((i for i, m in enumerate(x["thread"]) if m["kind"] == "restart"), default=0)
        for i, m in enumerate(x["thread"]):
            if i < fresh and m["who"] != "you":
                continue  # what the lead said about builds that are thrown away. The user's wishes stay
            if m["kind"] in ("change", "restart", "note") and m["text"]:
                out.append("  - %s: %s" % ("User" if m["who"] == "you" else "Lead", m["text"].replace("\n", "\n    ")))
            at = next((c["at"] for c in reversed(store.built(x)) if c.get("at") and c["end"] <= m["t"]), [0, 0, 0]) if x.get("origin") else [0, 0, 0]
            for q in m["pins"]:
                out.append("  - Spot %d at x %.2f, y %.2f, z %.2f m (Blender axes): %s" % (q["n"], q["x"] + at[0], at[1] - q["z"], q["y"] + at[2], q["note"]))
        for r in refs.of(p, x, images):
            out += refs.text(p, r, images[r])
    out.append("")
    if os.path.exists(guide):
        with open(guide, encoding="utf-8") as f:
            out.append(f.read().strip())
    if clash.text(p):
        out += ["", "# Images and style guide differ", "", *clash.text(p)]
    out += shared.text(p, mine)
    ok = {o["id"]: o for x in mine for o in known_models.nearest(p, x, state, 4)}
    if ok:
        out += ["", "# Finished models, yours should fit next to them", ""]
        for o in list(ok.values())[:6]:
            f = os.path.dirname(o["model"])
            pic = next((os.path.join(f, n) for n in ("sheet.png", "photo.webp") if os.path.exists(os.path.join(f, n))), "")
            out.append("- %s (`%s`)%s, %s m, materials: %s. Picture: `%s`" % (o["name"], o["id"], " for %s" % ", ".join(o["shares"]) if o["shares"] else "", " x ".join("%g" % s for s in o["size"]), ", ".join(o["materials"][:16]) + (" and %d more" % (len(o["materials"]) - 16) if len(o["materials"]) > 16 else "") or "unknown", pic))
    rest = len(known_models.names(p)) - len(known_models.index(p))
    if rest > 0:
        out += ["", "The project has %d more models. If one of them is closer to yours, find it with `known --find <word>` and look at it with `known --add <id>`. `compare <id> --with known:<id>` works with all of them." % rest]
    print("\n".join(out))


def from_before(p, x):
    """What an agent has to know about a model the user had before."""
    own.shots(p, x["id"])
    f, o = p.folder(x["id"], 1), x["origin"]
    rows = store.read_json(os.path.join(f, "pieces.json"), []) or []
    out = ["  - **This is a model the user had before.** Script: `%s` with `def build(asset)`, only for this asset%s. See \"A model the user had before\" in your instructions. Change the original, unless the lead says to build it new" % ((s := p.path("scripts", x["id"] + ".py")), "" if os.path.exists(s) else ". It doesn't exist yet, create it"),
           "  - Photos of the original, look at them first: `%s`" % os.path.join(f, "sheet.png"),
           "  - `kit.original()` opens it in %d pieces, exactly where they are in the user's file%s:" % (len(rows), ", the largest %d" % 40 if len(rows) > 40 else "")]
    out += ["    - %s: %d triangles, x %g to %g, y %g to %g, z %g to %g" % (r["name"], r["tris"], *(v for i in range(3) for v in (r["from"][i], r["to"][i]))) + (", " + ", ".join(r["materials"]) if r.get("materials") else "") for r in rows[:40]]
    return out + (["    - All of them: `%s`" % os.path.join(f, "pieces.json")] if len(rows) > 40 else []) + (["  - The user's file also has %s. They aren't part of your work." % ", ".join(o["loses"])] if o.get("loses") else [])


def group(p, a):
    work.set_group(p, a.id, a.name, by="claude")
    print("%s belongs to %s." % (a.id, p.state()[0][a.id]["group"]))


def begin(p, a):
    if a.idea and len(a.ids) > 1:
        raise store.Refused("What is special belongs to one asset: begin <id> --idea \"...\".")
    if a.idea is not None:
        p.edit_asset(a.ids[0], idea=" ".join(a.idea.split())[:240])
    for i in a.ids:
        work.begin(p, i)
    print("The page shows that work on %s has started." % ", ".join(a.ids))


def build(p, a):
    p.beat(BUSY)
    from concurrent.futures import ThreadPoolExecutor

    def one(i):
        try:
            return work.build(store.Project(p.root), i, a.note or "")
        except (store.Refused, blender.NoBlender, TimeoutError) as e:
            return {"asset": i, "refused": str(e)}
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(one, a.ids))
    show(out)
    p.beat(BUSY)
    return 0 if all("tris" in o for o in out) else 1


def try_(p, a):
    """Size and mesh check only. No photos, doesn't count as a build."""
    views = []
    for v in a.look or []:
        n = [float(x) for x in re.findall(r"-?\d*\.?\d+", v)]
        if len(n) != 6:
            raise store.Refused("A look needs six numbers: where the eye is and what it looks at, like \"0,-1.2,1.5 > 0,0,0.4\".")
        views.append([n[:3], n[3:]])
    show([work.trial(p, i, views=views, baked=a.baked) for i in a.ids])


def kind(p, a):
    limits.change(p, a.id, kindof=a.kind)
    print("{}: at most {:,} triangles for the shape.".format(a.id, limits.of(p, p.state()[0][a.id])))


def submit(p, a):
    p.add("submit", a.id)
    print("%s is handed in. Claude checks it next." % a.id)


def check(p, a):
    s = p.state()[0].get(a.id)
    if a.verdict == "back" and s and s["status"] == "checking" and len(store.this_round(s)) >= p.config()["max"]:
        raise store.Refused("%s has used all %d builds the user allows, so it can't go back. Show it to them: check %s ok --open \"<point>\" \"<point>\". They decide whether it gets another round." % (s["name"], p.config()["max"], a.id))
    if a.verdict == "ok" and s:
        work.style_checked(p, s)
    points = [x.strip() for x in a.points or [] if x.strip()]
    if len(points) > 3:
        raise store.Refused("At most three points. Name only what the user sees at first glance or what goes against their wishes, the most visible ones first.")
    if points and a.verdict == "back":
        raise store.Refused("--open goes with ok. For back, say in the text what is wrong.")
    p.add("checked", a.id, ok=a.verdict == "ok", text=a.text or "", **({"points": points} if a.verdict == "ok" else {}))
    print("%s: %s" % (a.id, "the user decides next." if a.verdict == "ok" else "goes back to the agent."))
    if a.verdict == "back" and not a.text:
        print("Say what is wrong, the agent and the user both read it.")


def images(p, a):
    """Images Claude hasn't read yet, with what they are for."""
    d = refs.load(p)
    here = p.state()[0] if p.config()["current"] else {}
    todo = [{"image": n, "file": p.path("refs", n), "use": r["use"], "for": r["kind"] + (" " + r["id"] if r["id"] else ""), **({"description": here[r["id"]]["desc"]} if r["id"] in here else {})}
            for n, r in d.items() if r["kind"] != "draft" and (a.all or not r["read"])]
    show(todo)


def read(p, a):
    with open(a.file, encoding="utf-8") as f:
        b = json.load(f)
    use = refs.load(p).get(a.image, {}).get("use")
    if use in ("template", "style") and not refs.edges(b.get("facts", [])):
        raise store.Refused('Say whether the shapes are round or angular: add ["Edges", "Round, ..."] to facts. The first word is Round, Mixed or Faceted, then what you see: outlines, tips, corners. Look at the outline of the largest shapes, not at the small details.')
    refs.save_brief(p, a.image, b)
    study_.image_read(p)
    print("The page shows what you read from %s." % a.image)
    now = refs.edges(refs.load(p)[a.image]["facts"])  # a correction by the user wins
    if use in ("template", "style") and now:
        print("For STYLE.md, Shape: %s. The triangle limits follow from it, unless the user set their own." % now.lower())


def learn(p, a):
    s = p.state()[0]
    style.learn(p, a.rule, s[a.id]["name"] if a.id in s else "")
    print("Added to the style guide.")


def restyle(p, a):
    style.changed(p, a.text)
    log, s = style.changes(p), p.state()[0]
    old = [x["name"] for x in s.values() if style.older(x, log)]
    print("Noted. %s" % ("The page marks as older style: %s. Don't rebuild them, the user decides." % ", ".join(old) if old else "No approved asset is affected."))


def kit(p, a):
    p.beat(BUSY)
    show(shared.show(p, a.changed or ""))
    p.beat(BUSY)


def shows(p, a):
    if a.id not in p.state()[0] and a.id not in {"known:" + k["id"] for k in known_models.index(p)}:
        raise store.Refused("There is no model called %s. Models from before start with known:." % a.id)
    if a.id.startswith("known:"):
        shared.shows(p, a.id, a.parts)
    else:
        have = {x["name"].lower(): x["name"] for x in shared.parts(p)}
        p.edit_asset(a.id, uses=[have.get(n.lower(), n) for n in a.parts])
    print("Noted.")


def lines(p, a):
    kind = "" if a.kind == "auto" else a.kind
    if kind in ("inner", "all") and limits.matching(p) and not a.user:
        raise store.Refused("The new assets have to look like the user's models, and comic lines would overturn that. Painted cracks and joints are texture, not lines. Only if the user asks for lines, add --user-wants-it.")
    if a.ids:
        for i in a.ids:
            limits.set_lines(p, kind, i)
            print("%s is built %s." % (i, limits.SAID[limits.lines(p, p.state()[0][i])[0]]))
    else:
        limits.set_lines(p, kind)
        print("The project is built %s." % limits.SAID[limits.lines(p)[0]])


def clash_(p, a):
    clash.note(p, a.about, a.images, a.guide)
    print("The user sees it in the style guide and chooses. Until then the guide counts, go on.")


def export(p, a):
    if a.ids:
        todo = [(p.config()["current"], i) for i in a.ids]
    else:
        todo = work.no_fbx(p)
        if p.config()["format"] == "glb":
            raise store.Refused("The user wants GLB files only. Name assets to write their FBX anyway.")
    for n, i in todo:
        if i not in p.state(n)[0]:
            raise store.Refused("There is no asset called %s." % i)
        print("%s: %s" % (i, ", ".join(work.to_fbx(work.in_list(p, n), i))))
    print("%d done." % len(todo))


def sign(p, a):
    if not style.signature(p):
        raise store.Refused("The style guide has no section Signature.")
    for i in a.ids:
        p.edit_asset(i, sign=None if a.off else True)
    print("%d of %d assets carry the signature now." % style.signed(p))


def classes(p, a):
    """The project's own size classes instead of the three simple ones."""
    if a.reset:
        rows = []
    else:
        rows = store.read_json(a.file) if a.file else p.config()["classes"]
        if not isinstance(rows, list):
            raise store.Refused("The file has to hold a list like [{\"name\": \"Small props\", \"note\": \"Cups, tools\", \"limit\": 5000, \"texture\": 1024, \"far\": [0.45, 0.2]}].")
        taken = set()
        for r in rows:
            if isinstance(r, dict) and not r.get("id"):
                r["id"] = store.slug(str(r.get("name", "")), taken)
            taken.add(r.get("id") if isinstance(r, dict) else "")
    if a.file or a.reset:
        p.configure(classes=rows)
    show(p.config()["classes"] or "The three simple classes are in use: small, medium, figure.")


def link(p, a):
    show(shared.link(p, a.path, a.remove, a.parts or ()))


def lesson(p, a):
    shared.lesson(p, a.topic, a.text)
    print("Every agent reads it from now on.")


def known(p, a):
    p.beat(BUSY)
    if a.find:
        got = known_models.search(p, a.find)
        show({"found": len(got), "of": len(known_models.names(p)), "models": [{"id": "known:" + n["id"], "name": n["name"], "read": n["read"]} for n in got[:60]]})
        return 0
    if a.add:
        out = known_models.more(p, a.add)
        show([{**{k: o[k] for k in ("id", "name", "size", "tris", "materials", "note", "failed") if o.get(k)}, "look_at": known_models.folder(p, o["id"], "photo.webp")} for o in out])
        p.beat(BUSY)
        return 0
    if not a.folder:
        raise store.Refused("Name a folder or files, or search with --find <word>.")
    study_.check(p, a.request)
    look = study_.wanted(p)
    full = look.get("how") == "full" if look else a.all  # on the page the user decides that
    out, total = known_models.read(p, a.folder, full=full)
    p.beat(BUSY)
    good = [o for o in out if "failed" not in o]
    bare = [o["id"] for o in good if o.get("bare")]
    sheets = known_models.sheets(p)
    many = len(good) > 2 * known_models.MOST
    if many:  # the ids stand under the pictures, so the long list goes into a file
        sheets = [s["picture"] for s in sheets]
        with open(known_models.folder(p, "models.txt"), "w", encoding="utf-8") as f:
            f.writelines("%s: %s m, %d triangles%s\n" % (o["id"], " x ".join("%g" % x for x in o["size"]), o["tris"], ". " + o["note"] if o.get("note") else "") for o in good)
    show({"read": len(good), "found": total,
          **({"others": "%d more are known by name. Search with known --find <word>, read them with known --add <id>." % (total - len(out))} if total > len(out) else {}),
          **({"no_colours": bare, "about_that": "Blender found no textures or colours for these, they look grey here. Don't take their grey for the style. If it is most of them, ask the user where the textures are."} if bare else {}),
          **({"look_at": sheets[0]["picture"]} if len(sheets) == 1 and not many else {"look_at": sheets}),
          "failed": {o["id"]: o["failed"] for o in out if o.get("failed")},
          **({"models": [{k: o[k] for k in ("id", "name", "size", "tris", "materials", "note") if o.get(k)} for o in good]} if not many else {"models": "%s holds id, size and triangles of each" % known_models.folder(p, "models.txt")}),
          **({"next": "The page shows how far you are. See Learn the style from models in the skill.", "write_the_style_guide_to": study_.draft(p)} if study_.wanted(p) else {}), "photos": known_models.folder(p, "<id>", "photo.webp")})
    p.beat(BUSY)
    return 0 if good else 1


def measure(p, a):
    p.beat(BUSY)
    for k, v in known_models.measure(p, a.ids).items():
        print("%s: %s" % (k, json.dumps(v, ensure_ascii=False)))
    print("Three numbers are a quarter, the middle and three quarters. Colours count the whole surface, so very dark ones are often joints and hidden backs.")
    p.beat(BUSY)


def study(p, a):
    p.beat(BUSY)
    study_.check(p, a.request)
    if a.ask:
        study_.question(p, a.ask, a.options or [])
        print("The question is on the page. Start wait, the answer arrives as study_answer.")
    elif a.kinds:
        with open(a.kinds, encoding="utf-8") as f:
            study_.kinds(p, json.load(f))
        print("The page shows the kinds. Now one after the other: study --kind <name> --colors ... --rule ...")
    elif a.guide:
        study_.guide_done(p)
        print("Noted. Now suggest the list." if study_.setup(p).get("ask") != "style" else "Noted. The list stays as it is, the user goes on with it. Run wait.")
    elif a.colors and a.rule:
        d = study_.note(p, a.kind, a.colors, a.rule)
        left = [k["name"] for k in d["kinds"] if "rule" not in k]
        print("Next: %s." % (", ".join(left) if left else "write the style guide to %s, then study --guide" % study_.draft(p)))
    else:
        raise store.Refused("Use --kinds <file>, --kind <name> --colors --rule, --guide or --ask --options.")


def nearest(p, a):
    s = p.state()[0]
    if a.id not in s:
        raise store.Refused("There is no asset called %s." % a.id)
    log = style.changes(p)
    show([{**{k: v for k, v in o.items() if k not in ("score", "model")}, **({"older_style": True} if o["id"] in s and style.older(s[o["id"]], log) else {})} for o in known_models.nearest(p, s[a.id], s)])


def compare(p, a):
    show(work.compare(p, a.id, a.others or ()))


def fit(p, a):
    near = {o["id"] for o in known_models.nearest(p, p.state()[0].get(a.id) or {"id": a.id, "group": "", "size": [1], "clips": []}, p.state()[0], None)}
    near |= {x["id"] for x in p.state()[0].values() if x["id"] != a.id and store.built(x)}
    if a.other not in near:
        raise store.Refused("%s isn't a finished model. Use an id from the command nearest." % a.other)
    text = a.text.strip()
    if a.material.lower() == "style":
        x = p.state()[0].get(a.id)
        if x and store.built(x) and a.other not in (store.read_json(os.path.join(p.folder(a.id, store.built(x)[-1]["n"]), "beside.json"), []) or []):
            raise store.Refused("There is no picture of the newest build next to %s. Run compare %s --with %s and look at it." % (a.other, a.id, a.other))
        if not (a.shapes or "").strip():
            raise store.Refused("Say with --shapes how the two compare in shape: how large and how regular the faces are, how wide the edges. Same colours alone don't make the same style.")
        text = "%s %s" % (text if text[-1:] in ".!?" or not text else text + ".", a.shapes.strip())
    p.add("fit", a.id, material=a.material, **{"with": a.other}, ok=a.verdict == "ok", text=text.strip())
    print("Noted.")


def ask(p, a):
    p.add("asked", a.id, text=a.text, options=(a.options or [])[:4])
    print("The question is on the page. %s waits until the user answers, go on with the others." % a.id)


def plan(p, a):
    """What to build now."""
    s, _ = p.state()
    first = store.tests(s, p.config()["tests"])
    now = [x for x in s.values() if x["status"] == "planned" and (not first or x["id"] in first)]
    groups, again = {}, {}
    for x in now:
        groups.setdefault(x["group"], []).append(x["id"])
    for x in s.values():
        if any((m.get("type") or m["kind"]) == "restart" for m in store.needs_claude(x)):
            again.setdefault(x["group"], []).append(x["id"])
    show({**({"paused": "The user paused the work. Start nothing."} if p.pauses()["on"] else {}), **({"shared_kit": "Write it before anything is built, see The shared kit."} if shared.wanted(p, s) else {}), **({"style_guide_first": {"assets": new, "do": GUIDE}} if (new := work.guide_open(p, s)) else {}), **({"add_to_kit": more} if (more := shared.missing(p, s)) else {}), "build_now": groups, **({"build_from_scratch": again} if again else {}), **({"test_pieces": first, "waits_for_them": sum(x["status"] == "planned" and x["id"] not in first for x in s.values())} if first else {}),
          **({"signature": "%d of %d assets carry it" % style.signed(p)} if style.signature(p) else {}), "unread_images": [n for n, r in refs.load(p).items() if not r["read"]], "check_against_others": p.config()["fit"], "inside_filled": p.config()["inside"], **({"images_and_guide_differ": differ} if (differ := [{k: c[k] for k in ("about", "images", "guide")} for c in clash.found(p) if not c["settled"]]) else {})})


def answer(p, a):
    p.add("answer", a.id, text=a.text)
    print("The answer is on the page.")


def status(p, a):
    s, events = p.state()
    count = {}
    for x in s.values():
        count.setdefault(x["status"], []).append(x["id"])
    show({"list": p.list()["title"], **count, "waiting_for_you": work_left(s), "typical_seconds": store.typical(events)})


def work_left(s):
    return [{"asset": a["id"], "what": m.get("type") or m["kind"], "text": m.get("text", "")} for a in s.values() for m in store.needs_claude(a)]


def wait(p, a):
    """Ends as soon as the user decided something, so that Claude wakes up."""
    again, end, beat = a.again, time.monotonic() + a.timeout if a.timeout else None, 0
    while True:
        if time.monotonic() > beat:
            p.beat()
            beat = time.monotonic() + 5
        out = work.inbox(p, again)
        again = False
        if out:
            p.beat(BUSY)
            return show(out)
        if end and time.monotonic() > end:
            return show([])
        time.sleep(1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", help="project folder, default: the one you are in")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(fn, text, *args):
        s = sub.add_parser(fn.__name__.rstrip("_"), help=text)
        for names, kw in args:
            s.add_argument(*names.split(), **kw)
        s.set_defaults(fn=fn)
    REQUEST = ("--request", {"type": int, "help": "number of the request this belongs to, if the event has one"})
    ident, ids, text = ("id", {}), ("ids", {"nargs": "+"}), ("text", {"nargs": "?"})
    cmd(doctor, "is everything there that Propyard needs?")
    cmd(serve, "start the page, or print its address", ("--open", {"action": "store_true"}))
    cmd(suggest, "put a suggested list on the page", ("file", {}), ("--title", {}), ("--add", {"action": "store_true", "help": "the assets join the list that is there already"}), ("--signature", {"help": "a recurring mark you found on the user's images"}), REQUEST)
    cmd(brief, "the full task for one build agent", ("group", {}), ("--only", {"nargs": "+"}))
    cmd(begin, "show on the page that work has started", ids, ("--idea", {"help": "what is special about this asset, if anything: one short sentence for the user. Empty removes it"}))
    cmd(build, "run the script, save the build, take photos", ids, ("--note", {}))
    cmd(try_, "run the script and check sizes and mesh, without using up a build", ids, ("--look", {"nargs": "+", "action": "extend", "help": "extra pictures, one or several, eye > target in metres: \"0,-1.2,1.5 > 0,0,0.4\""}), ("--baked", {"action": "store_true", "help": "with the colours as they end up in the finished model, takes longer"}))
    cmd(kind, "say what an asset is, its triangle limit follows from that", ident, ("kind", {"help": "small, medium, figure, or one of the project's own classes"}))
    cmd(group, "the group an asset belongs to, unless the user chose one", ident, ("name", {}))
    cmd(submit, "the agent is done, Claude checks next", ident)
    cmd(check, "Claude's verdict", ident, ("verdict", {"choices": ["ok", "back"]}), text, ("--open", {"dest": "points", "nargs": "+", "help": "what is still open, one text per point"}))
    cmd(answer, "answer a question on the page", ident, ("text", {}))
    cmd(status, "where everything stands")
    cmd(plan, "what to build now, test pieces first")
    cmd(images, "images you haven't read yet", ("--all", {"action": "store_true"}))
    cmd(read, "save what you read from an image", ("image", {}), ("file", {}))
    cmd(learn, "turn feedback into a rule of the style guide", ("rule", {}), ("--from", {"dest": "id", "default": ""}))
    cmd(restyle, "the look changed, mark what was approved before", ("text", {}))
    cmd(kit, "check the shared kit and take its pictures", ("--changed", {"help": "what looks different now, only if the user wants the new look"}))
    cmd(classes, "size classes of the project with triangles, texture size and simpler versions", ("file", {"nargs": "?"}), ("--reset", {"action": "store_true"}))
    cmd(shows, "which parts of the shared kit a finished model shows, or an asset will need", ident, ("parts", {"nargs": "*"}))
    cmd(lines, "comic lines for the project, or for single assets", ("kind", {"choices": [*store.INK, "auto"]}), ("ids", {"nargs": "*"}), ("--user-wants-it", {"dest": "user", "action": "store_true", "help": "needed for lines when the assets match the user's models"}))
    cmd(clash_, "the style images show something else than the style guide says", ("about", {"help": "one or two words, like Wood colour"}), ("--images", {"required": True}), ("--guide", {"required": True}))
    cmd(export, "write the FBX files of approved assets that don't have one yet, or of the named ones", ("ids", {"nargs": "*"}))
    cmd(sign, "these assets carry the signature of the project", ids, ("--off", {"action": "store_true"}))
    cmd(link, "use a folder of helpers or a guide the project has already", ("path", {}), ("--remove", {"action": "store_true"}), ("--for", {"dest": "parts", "nargs": "+", "help": "only assets that use these parts of the kit need to read it"}))
    cmd(lesson, "note what went wrong and what solved it", ("topic", {}), ("text", {}))
    cmd(study, "tell the page what you learn from the user's models", ("--kinds", {"help": "file with [{name, models}], every model that was read in one kind"}), ("--kind", {}), ("--colors", {"nargs": "+"}), ("--rule", {"help": "one or two short sentences the user reads, 160 characters at most"}), ("--guide", {"action": "store_true", "help": "the style guide is written"}), REQUEST, ("--ask", {}), ("--options", {"nargs": "+"}))
    cmd(measure, "sizes of pieces, cut edges, round parts and colours of up to twelve models", ids)
    cmd(known, "read models the user has already, folders or single files", ("folder", {"nargs": "*"}), ("--all", {"action": "store_true", "help": "read every model, not only a selection"}), REQUEST, ("--find", {"nargs": "+", "help": "search all models by name"}), ("--add", {"nargs": "+", "help": "read these too"}))
    cmd(nearest, "finished models that suit a comparison", ident)
    cmd(compare, "put a build next to its image and to finished models", ident, ("--with", {"dest": "others", "nargs": "+"}))
    cmd(fit, "result of a comparison for one material, or for Style", ident, ("material", {}), ("other", {}), ("verdict", {"choices": ["ok", "off"]}), ("text", {}), ("--shapes", {"help": "for Style: size and regularity of the faces and width of the edges, on both"}))
    cmd(covers, "the style guide covers the assets that were added", ("--rule", {"action": "append", "help": "what was missing, starting with the kind of thing: \"Plants: ...\""}))
    cmd(ask, "ask the user before building", ident, ("text", {}), ("--options", {"nargs": "+"}))
    cmd(wait, "wait for the user's next decision", ("--again", {"action": "store_true"}), ("--timeout", {"type": float, "default": 0}))
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    p = store.Project(a.root or find_root(os.getcwd()))
    try:
        return a.fn(p, a) or 0
    except (store.Refused, blender.NoBlender, TimeoutError) as e:
        print(str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
