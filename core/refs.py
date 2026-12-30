"""Reference images: what they are for, and what Claude has read from them."""
import os
import re
import time

import store
from store import Refused

USES = {"template": "Build this shape.", "detail": "Copy only this part or surface.", "style": "Take the look, not the shape.", "sign": "The recurring mark of the project, the signature. Copy it exactly."}
VIEWS = ("Front", "Front right", "Right", "Back", "Back left", "Left", "Top", "Close")
KINDS = ("project", "list", "group", "asset", "draft")  # draft: put on a row of a list that isn't approved yet


def file(p):
    return p.path("refs", "refs.json")


def load(p):
    return store.read_json(file(p), {}) or {}


def change(p, name, fn):
    with store.lock(p.path("work", "refs.lock")):
        d = load(p)
        if name not in d:
            raise Refused("There is no image called %s." % name)
        out = fn(d[name], d)
        store.write_json(file(p), d)
        return out


def add(p, name, kind="project", ident="", list_="", use=""):
    if kind not in KINDS or use and use not in USES:
        raise Refused("Unknown use of an image.")
    with store.lock(p.path("work", "refs.lock")):
        d = load(p)
        d[name] = {"kind": kind, "id": ident, "list": "" if kind == "project" else list_, "use": use or ("template" if kind in ("asset", "draft") else "style"),
                   "title": "", "views": [], "facts": [], "differs": "", "missing": "", "follow": "", "added": time.time(), "read": 0, "touched": 0}
        store.write_json(file(p), d)


def attach(p, pairs, list_):
    """The list is approved: images from its rows now belong to their assets, forgotten ones go."""
    for name, asset in pairs:
        if name in load(p):
            change(p, name, lambda r, d: r.update(kind="asset", id=asset, list=list_, added=time.time()))
    drop_drafts(p)


def drop_drafts(p):
    for name in [n for n, r in load(p).items() if r["kind"] == "draft"]:
        remove(p, name)


def drop_unchosen(p, setup):
    """The first questions are over: images uploaded for a look the user didn't take in the end go, otherwise they would still count as style images."""
    asked, look = setup.get("look") or {}, p.config()["look"] or {}
    chosen = {*((look.get("images") or []) if look.get("kind") == "images" else []), *(look.get("signImages") or [])}
    d = load(p)
    for name in {*((setup.get("keep") or {}).get("imgs") or []), *(asked.get("images") or []), *(asked.get("signImages") or [])} - chosen:
        if name in d and d[name]["kind"] == "project":
            remove(p, name)


def remove(p, name):
    def fn(r, d):
        del d[name]
    change(p, name, fn)
    try:
        os.remove(p.path("refs", os.path.basename(name)))
    except OSError:
        pass


# Triangles for the shape of a small thing, a piece of furniture, a figure. Curves cost a lot, flat facets nearly nothing.
BUDGET = {"Faceted": {"world": (500, 1500, 4000), "small": (1000, 3000, 8000), "models": (3000, 8000, 20000)},
          "Mixed": {"world": (1500, 4000, 12000), "small": (3000, 8000, 25000), "models": (10000, 25000, 60000)},
          "Round": {"world": (4000, 10000, 30000), "small": (10000, 25000, 60000), "models": (25000, 60000, 120000)}}


def edges(facts):
    """Round, Mixed or Faceted: the first word of the entry "Edges". None if it is missing."""
    for f in facts:
        if str(f[0]).strip().lower() == "edges":
            word = re.split(r"\W+", str(f[1]).strip())[0].capitalize()
            return word if word in BUDGET else None
    return None


def save_brief(p, name, b):
    """What Claude read from the image. Texts the user corrected are kept."""
    facts = [[str(k).strip(), str(v).strip()] for k, v in b.get("facts", []) if str(v).strip()]
    if not facts:
        raise Refused("The description of the image needs at least one entry in facts.")
    views = []
    for v in b.get("views", []):
        v = {"view": v} if isinstance(v, str) else dict(v)
        if v.get("view") not in VIEWS:
            raise Refused("Unknown view %s. Use one of: %s." % (v.get("view"), ", ".join(VIEWS)))
        box = v.get("box")
        if box is not None and not (len(box) == 4 and all(0 <= x <= 1 for x in box) and box[2] > .02 and box[3] > .02):
            raise Refused("box is left, top, width and height as shares of the image, from 0 to 1.")
        views.append({"view": v["view"], **({"box": box} if box else {}), **({"mirror": True} if v.get("mirror") else {})})

    def fn(r, d):
        mine = {f[0]: f for f in r["facts"] if len(f) > 2}
        r.update(title=str(b.get("title", "")).strip()[:80], views=views, facts=[mine.pop(f[0], f) for f in facts] + list(mine.values()), missing=str(b.get("missing", "")).strip(), read=time.time())
        if not r.get("differs_edited"):
            r["differs"] = str(b.get("differs", "")).strip()
    change(p, name, fn)


def edit(p, name, **c):
    """A change by the user on the page."""
    def fn(r, d):
        if "use" in c:
            if c["use"] not in USES:
                raise Refused("Unknown use of an image.")
            r["use"] = c["use"]
        if "kind" in c:
            if c["kind"] not in KINDS:
                raise Refused("Unknown use of an image.")
            r.update(kind=c["kind"], id=c.get("id", ""), list=c.get("list", ""))
        if "follow" in c:
            r["follow"] = "image" if c["follow"] == "image" else "text"
        if "fact" in c:
            i, text = int(c["fact"]), str(c["text"]).strip()[:2000]
            if not 0 <= i < len(r["facts"]) or not text:
                raise Refused("This text changed in the meantime. Reload the page.")
            r["facts"][i] = [r["facts"][i][0], text, "user"]
        for k in ("differs", "missing"):
            if k in c:
                r[k] = str(c[k]).strip()[:2000]
                r[k + "_edited"] = True
        r["touched"] = time.time()
    change(p, name, fn)


def of(p, asset, d=None, list_=None):
    """Images that count for an asset. The most specific level wins, separately for shape and look."""
    d = load(p) if d is None else d
    here = list_ or p.config()["current"]
    mine = []
    for name, r in d.items():
        if r["use"] == "sign" or r["kind"] != "project" and r["list"] != here:
            continue
        level = {"asset": 3 * (r["id"] == asset["id"]), "group": 2 * (r["id"] == store.slug(asset["group"])), "list": 1, "project": .5, "draft": 0}[r["kind"]]
        if level:
            mine.append((level, name, r))
    out = []
    for look in (False, True):
        some = [m for m in mine if (m[2]["use"] == "style") == look]
        top = max((m[0] for m in some), default=0)
        out += [m[1] for m in some if m[0] == top]
    return out + [n for n, r in d.items() if r["use"] == "sign" and asset.get("sign")]


def regroup(p, list_, old, new):
    """A group has another name now. Its images stay with it."""
    with store.lock(p.path("work", "refs.lock")):
        d = load(p)
        mine = [r for r in d.values() if r["kind"] == "group" and r["list"] == list_ and r["id"] == old]
        for r in mine:
            r["id"] = new
        if mine and old != new:
            store.write_json(file(p), d)


def text(p, name, r):
    """The image as part of a task."""
    out = ["  - Image `%s`: **%s** %s" % (p.path("refs", name), r["use"], USES[r["use"]])]
    for f in r["facts"]:
        out.append("    - %s%s%s" % (f[0] + ": " if f[0] else "", f[1], " **(corrected by the user, this counts)**" if len(f) > 2 else ""))
    if r["differs"]:
        out.append("    - Differs from the description: %s Follow the %s." % (r["differs"], "image" if r["follow"] == "image" else "description"))
    if r["missing"]:
        out.append("    - Not shown, decide yourself: " + r["missing"])
    return out
