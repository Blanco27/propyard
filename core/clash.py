"""Where the style images and the style guide say different things. Agents get both, so the user has to know and choose."""
import re

import limits
import refs
import store
import style
from store import Refused


def file(p):
    return p.path("clashes.json")


def load(p):
    return {"noted": [], "kept": [], "taken": [], **(store.read_json(file(p), {}) or {})}


def style_images(p):
    here = p.config()["current"]
    return {n: r for n, r in refs.load(p).items() if r["use"] == "style" and r["read"] and (r["kind"] == "project" or r["list"] == here)}


def found(p):
    """All open and settled ones: about, what the images show, what the guide says. settled: the user wants the guide."""
    images, out = style_images(p), []
    seen = [e for e in (refs.edges(r["facts"]) for r in images.values()) if e]
    says = style.edges(p)
    if seen and says:
        most = max(refs.BUDGET, key=seen.count)
        if most != says:
            out.append({"key": "shape %s %s" % (most, says), "about": "Shape", "images": "%s shapes" % most, "guide": says, "take": most})
    inked = any(limits.said("\n".join(str(f[1]) for f in r["facts"])) == "all" for r in images.values())
    if inked and (p.config()["lines"] or not limits.matching(p) and limits.guide_says(p)) == "none":
        out.append({"key": "lines", "about": "Comic lines", "images": "Dark comic lines", "guide": "None", "take": "all"})
    d = load(p)
    out += [{**n, "key": "note " + store.slug(n["about"] + " " + n["images"] + " " + n["guide"])} for n in d["noted"]]
    return [{**c, "settled": c["key"] in d["kept"]} for c in out]


def note(p, about, images, guide):
    """Claude found one that no rule can see, like a colour or a surface."""
    about, images, guide = (" ".join(t.split())[:160] for t in (about, images, guide))
    if not (about and images and guide):
        raise Refused("Say what it is about, what the images show and what the guide says.")
    with store.lock(p.path("work", "clash.lock")):
        d = load(p)
        d["noted"] = [n for n in d["noted"] if n["about"].lower() != about.lower()] + [{"about": about, "images": images, "guide": guide}]
        store.write_json(file(p), d)


def settle(p, key, take):
    """The user decides. guide: agents follow the guide. images: the guide is changed, by Claude if it is more than a switch."""
    c = next((c for c in found(p) if c["key"] == key), None)
    if c is None or take not in ("guide", "images"):
        raise Refused("This changed in the meantime. Reload the page.")
    with store.lock(p.path("work", "clash.lock")):
        d = load(p)
        if take == "guide":
            d["kept"] = sorted({*d["kept"], key})
        elif c["about"] == "Shape" and "take" in c:
            style.set_edges(p, c["take"])
        elif c["key"] == "lines":
            limits.set_lines(p, c["take"])
        else:
            d["noted"] = [n for n in d["noted"] if n["about"] != c["about"]]
            d["taken"] = [t for t in d["taken"] if t["about"] != c["about"]] + [{k: c[k] for k in ("about", "images", "guide")}]
        store.write_json(file(p), d)


def handed_over(p):
    """What Claude has to change in the guide. Told once."""
    if not load(p)["taken"]:
        return []
    with store.lock(p.path("work", "clash.lock")):
        d = load(p)
        taken, d["taken"] = d["taken"], []
        store.write_json(file(p), d)
    return taken


def text(p):
    """For the task of a build agent: which side counts."""
    return ["- %s: the style images show %s, the style guide says %s. **Follow the style guide.**" % (c["about"], re.sub(r"^[A-Z](?=[a-z])", lambda m: m.group().lower(), c["images"]), c["guide"]) for c in found(p)]
