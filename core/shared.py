"""The shared kit of a project: materials and helpers that every asset is built from, so the hundredth fits the first.

It lives in the project, in .asset-review/kit/: Python files the build scripts import, pictures of every part, lessons, and links
to helpers and guides the project had before. Propyard knows nothing about the style in there.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import tempfile

import blender
import store
import style
from store import Refused

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "in_blender", "show_kit.py")
FROM = 3         # a list with fewer assets does without
SAME = .012      # pictures that differ less look the same
LESSONS = 60


def index(p):
    return store.read_json(p.path("kit", "kit.json"), {}) or {}


def parts(p):
    return index(p).get("parts", [])


def files(p):
    d = p.path("kit")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".py")) if os.path.isdir(d) else []


def stamp(p):
    h = hashlib.md5()
    for f in files(p):
        with open(f, "rb") as s:
            h.update(os.path.basename(f).encode() + s.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


# ---------- what the project had before ----------

def links(p):
    d = store.read_json(p.path("kit", "links.json"), {}) or {}
    full = lambda x: x if os.path.isabs(x) else os.path.normpath(os.path.join(p.root, x))
    return {k: [full(x) for x in d.get(k, [])] for k in ("folders", "guides")}


def link(p, where, off=False, only=()):
    """A folder with the project's own Blender helpers, or a guide agents have to read. Nothing in there is ever changed."""
    f = os.path.normpath(os.path.join(p.root, os.path.expanduser(where)))
    if not off and not os.path.exists(f):
        raise Refused("There is nothing at %s." % f)
    try:
        inside = os.path.relpath(f, p.root)
        f = f if inside.startswith("..") else inside.replace("\\", "/")
    except ValueError:  # another drive
        pass
    file = p.path("kit", "links.json")
    d = store.read_json(file, {}) or {}
    for k in ("folders", "guides"):
        d[k] = [x for x in d.get(k, []) if x != f]
    d.setdefault("for", {}).pop(f, None)
    if only and not off:
        d["for"][f] = list(only)
    if not off:
        d["folders" if os.path.isdir(os.path.join(p.root, f)) else "guides"].append(f)
    os.makedirs(p.path("kit"), exist_ok=True)
    store.write_json(file, d)
    return d


def shows(p, model=None, names=()):
    """Which parts of the kit a finished model from before shows best: {"known:chair": ["Oak"]}. With a model, notes it."""
    file = p.path("kit", "links.json")
    d = store.read_json(file, {}) or {}
    if model:
        have = {x["name"].lower(): x["name"] for x in parts(p)}
        odd = [n for n in names if n.lower() not in have]
        if odd:
            raise Refused("Not in the shared kit: %s. There is %s." % (", ".join(odd), ", ".join(have.values()) or "nothing yet"))
        d.setdefault("shows", {}).pop(model, None)
        if names:
            d["shows"][model] = [have[n.lower()] for n in names]
        os.makedirs(p.path("kit"), exist_ok=True)
        store.write_json(file, d)
    return d.get("shows", {})


def manual(p):
    """What the kit says about itself: the text at the top of its files."""
    out = []
    for f in files(p):
        try:
            with open(f, encoding="utf-8") as s:
                out.append(ast.get_docstring(ast.parse(s.read())) or "")
        except (SyntaxError, ValueError):
            continue
    return "\n\n".join(t for t in out if t)


def paths(p):
    """Where build scripts find modules, besides the helpers of Propyard."""
    return [p.path("kit"), *links(p)["folders"]] if p.config()["kit"] else []


# ---------- who uses what ----------

def uses(p):
    """Approved assets of all lists for every part: {part: [(list, id, name)]}."""
    out = {}
    for n in p.list_names():
        for a in p.state(n)[0].values():
            if a["status"] == "approved" and store.built(a):
                for x in store.built(a)[-1].get("parts") or []:
                    out.setdefault(x, []).append((n, a["id"], a["name"]))
    return out


def view(p):
    if not p.config()["kit"]:
        return []
    u = uses(p) if parts(p) else {}
    return [{"id": x["id"], "name": x["name"], "use": x["use"], "v": x["v"], "assets": [a[2] for a in u.get(x["name"], [])]} for x in parts(p)]


def missing(p, state):
    """Materials that came up in approved assets and belong into the kit now."""
    have = {x["name"].lower() for x in parts(p)}
    out = {}
    for a in state.values():
        if a["status"] == "approved" and store.built(a):
            new = [n for n in store.built(a)[-1].get("new") or {} if n.lower() not in have]
            if new:
                out[a["id"]] = new
    return out


def wanted(p, state):
    """Does this list still need its kit before anyone builds?"""
    return p.config()["kit"] and not parts(p) and sum(a["status"] != "removed" for a in state.values()) >= FROM


def ready(p, state):
    """Raises Refused if building now would give assets that don't match."""
    if not p.config()["kit"]:
        return
    if wanted(p, state):
        raise Refused("Write the shared kit first: materials in %s, then the command kit. See \"The shared kit\" in the skill." % p.path("kit", "parts.py"))
    if files(p) and stamp(p) != index(p).get("stamp"):
        raise Refused("The shared kit was changed but not checked. That is up to the lead: run the command kit. Agents wait or go on with something else.")


def verdict(p, out):
    """Every material comes from the kit, or the agent says why it can't."""
    own = out.pop("own", None)
    if own and p.config()["kit"] and parts(p):
        out["problems"] = [*out.get("problems", []), "Not from the shared kit: %s. Use %s. If nothing there fits, keep the material and mark it: kit.new(material, \"why\")." % (", ".join(own[:8]), ", ".join(x["name"] for x in parts(p)[:20]))]
    return out


# ---------- making it ----------

def show(p, changed="", exe=None):
    """Runs every part once, takes its picture and notes what there is. Parts in approved assets must keep their look."""
    if not files(p):
        raise Refused("There is no kit yet. Write %s first." % p.path("kit", "parts.py"))
    old, lines, out = {x["name"]: x for x in parts(p)}, [], {}
    os.makedirs(p.path("work"), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="kit-", dir=p.path("work"))

    def line(t):
        if t.startswith("@@KIT@@"):
            out.update(json.loads(t[7:]))
        elif t.startswith("@@WRONG@@"):
            out["wrong"] = json.loads(t[9:])["text"]
    try:
        now = stamp(p)
        job = os.path.join(tmp, "job.json")
        store.write_json(job, {"kit": paths(p), "modules": [os.path.basename(f)[:-3] for f in files(p) if not os.path.basename(f).startswith("_")],
                               "out": tmp, "old": {x["name"]: p.path("kit", x["id"] + ".webp") for x in old.values()}})
        with blender.slot(p.path("work", "slots"), p.config()["agents"]):
            code, lines = blender.run(exe or blender.find(p.config()["blender"])[0], SCRIPT, [job], timeout=600, on_line=line)
        if "wrong" in out or "parts" not in out:
            raise Refused(out.get("wrong") or "Blender stopped without a reason.\n" + "\n".join(lines[-8:]))
        fixed = uses(p)
        moved = [x["name"] for x in out["parts"] if x["name"] in fixed and x["name"] in old and x["diff"] > SAME]
        gone = [n for n in old if n in fixed and n not in {x["name"] for x in out["parts"]}]
        if (moved or gone) and not changed.strip():
            keep = p.path("work", "kit-new")
            shutil.rmtree(keep, ignore_errors=True)
            shutil.copytree(tmp, keep)
            raise Refused("Approved assets use these parts, so their look is fixed: %s. Nothing was saved. Undo the change, or add a new part next to the old one. Only if the user wants the new look: kit --changed \"<what looks different>\". New pictures: %s, old ones: %s" % (
                ", ".join(moved + ["%s (gone)" % n for n in gone]), keep, p.path("kit")))
        taken, done = set(), []
        for x in out["parts"]:
            i = store.slug(x["name"], taken)
            taken.add(i)
            o = old.get(x["name"])
            # As long as nothing approved uses a part, small changes show too
            same = o and o["id"] == i and x["diff"] <= (SAME if x["name"] in fixed else SAME / 20) and os.path.exists(p.path("kit", i + ".webp"))
            if not same:
                os.replace(os.path.join(tmp, x["file"]), p.path("kit", i + ".webp"))
            done.append({"id": i, "name": x["name"], "use": x["use"], "call": x["call"], "v": o["v"] if same else (o["v"] + 1 if o else 1)})
        for o in old.values():
            if o["id"] not in taken and os.path.exists(p.path("kit", o["id"] + ".webp")):
                os.remove(p.path("kit", o["id"] + ".webp"))
        if os.path.exists(os.path.join(tmp, "all.png")):
            os.replace(os.path.join(tmp, "all.png"), p.path("kit", "all.png"))
        store.write_json(p.path("kit", "kit.json"), {"stamp": now, "parts": done})
        if moved or gone:
            style.changed(p, changed)
        return {"parts": [x["name"] for x in done], "look_at": p.path("kit", "all.png"), **({"changed": moved + gone} if moved or gone else {})}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- what went wrong once ----------

def lessons(p):
    try:
        with open(p.path("kit", "LESSONS.md"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def lesson(p, topic, text):
    topic, text = " ".join(topic.split())[:60], " ".join(text.split())[:400]
    if not topic or not text:
        raise Refused("A lesson needs a topic and a text.")
    have = lessons(p) or "# Lessons\n\nWhat went wrong once, and what solved it.\n"
    if len(re.findall(r"(?m)^- ", have)) >= LESSONS:
        raise Refused("There are %d lessons already. Merge similar ones in %s first." % (LESSONS, p.path("kit", "LESSONS.md")))
    m = re.search(r"(?mi)^## %s *$" % re.escape(topic), have)
    if m:
        have = have[:m.end()] + "\n- " + text + have[m.end():]
    else:
        have = have.rstrip("\n") + "\n\n## %s\n- %s\n" % (topic, text)
    os.makedirs(p.path("kit"), exist_ok=True)
    with open(p.path("kit", "LESSONS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(have)


def guides(p, assets):
    """Guides these assets need. Without a word about parts every guide counts."""
    d = store.read_json(p.path("kit", "links.json"), {}) or {}
    uses_ = {str(u).lower() for a in assets for u in ((store.built(a)[-1].get("parts") if store.built(a) else None) or a.get("uses") or [])}
    only = d.get("for", {})
    return [full for full, raw in zip(links(p)["guides"], d.get("guides", [])) if raw not in only or not uses_ or uses_ & {x.lower() for x in only[raw]}]


def text(p, assets=()):
    """The kit as part of a task."""
    if not p.config()["kit"]:
        return []
    out, u, li = [], uses(p), links(p)
    if parts(p):
        out += ["", "# Shared kit, build with it", "",
                "Every material comes from here, also in small parts. Same material means same call, never a look-alike of your own. Picture of all parts: `%s`" % p.path("kit", "all.png"), ""]
        if manual(p):
            out += [manual(p), ""]
        for x in parts(p):
            best = u.get(x["name"], [])[-2:]
            out.append("- `%s` %s%s%s" % (x["call"], x["name"], ": " + x["use"] if x["use"] else "", ". Seen in the approved %s" % " and ".join(b[2] for b in best) if best else ""))
        out += ["", "If nothing fits, make the material yourself and mark it with `kit.new(material, \"why\")`. Don't change the kit. Name helpers that would be worth sharing in your report."]
    if li["folders"]:
        out += ["", "The project's own helpers can be imported too, read them before you write your own: " + ", ".join("`%s`" % x for x in li["folders"])]
    if g := guides(p, assets):
        out += ["", "# Read these before you build", "", "Long guides: read the headings first, then the sections about your materials and kind of asset.", "", *["- `%s`" % x for x in g]]
    if lessons(p):
        out += ["", re.sub(r"(?m)^#", "##", lessons(p)).replace("## Lessons", "# Lessons", 1).strip()]
    return out
