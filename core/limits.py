"""How many triangles a model may have. The user sets numbers, otherwise they follow from the shapes in the images.

The limit counts the shape alone. Comic lines, glass and glow layers come on top and may add as many again.
"""
import math
import re

import known
import refs
import store
import study
import style
from store import Refused

KINDS = ("small", "medium", "figure")
SETTING = {"small": "triSmall", "medium": "triMedium", "figure": "triFigure"}


def edges(p):
    """Round, Mixed or Faceted for the whole list, and where that comes from: guide, images, words or nothing."""
    if style.edges(p):  # the first word under Shape, the user can switch it
        return style.edges(p), "guide"
    d = refs.load(p)
    here = p.config()["current"]
    for use in ("style", "template"):
        found = [refs.edges(r["facts"]) for r in d.values() if r["use"] == use and r.get("list") in ("", None, here)]
        found = [e for e in found if e]
        if found:
            return max(refs.BUDGET, key=found.count), "images"
    words = " ".join(t for h, t in style.split(style.read(p)) if h in ("", "Look", "Shape")).lower()
    if re.search(r"low.?poly|facet|angular", words):
        return "Faceted", "words"
    if re.search(r"\b(round|soft|smooth|clay|plump)", words):
        return "Round", "words"
    return "Mixed", ""


def _models(p):
    """Size and triangles of the user's models, if the new assets are to match them."""
    if (p.config()["look"] or {}).get("kind") != "match" or study.unused(p):
        return []
    return [(max(i["size"]), i["tris"]) for i in known.index(p) if i.get("tris") and max(i["size"]) > 0]


def like(models, size):
    """As many triangles as the richer ones among the models of about this size have."""
    near = sorted(models, key=lambda m: abs(math.log(m[0] / max(size, .01))))[:max(5, len(models) // 12)]
    n = sorted(t for _, t in near)[int(.75 * (len(near) - 1) + .5)]
    return max(200, int(math.ceil(n / 100) * 100))


def table(p):
    """For the page: the numbers in force, the suggestion, and what the numbers mean for this use."""
    conf = p.config()
    kind, why = edges(p)
    if conf["classes"]:
        now = {c["id"]: c["limit"] for c in conf["classes"]}
        return {"edges": kind, "from": "own", "suggested": now, "now": now, "scale": {}, "lines": lines(p)[0], "linesFrom": lines(p)[1]}
    row, models = refs.BUDGET[kind][conf["use"] or "small"], _models(p)
    if len(models) >= 5:
        row, why = (like(models, .25), like(models, 1.2), max(row[2], like(models, 1.8))), "models"
    return {"edges": kind, "from": why, "suggested": dict(zip(KINDS, row)),
            "lines": lines(p)[0], "linesFrom": lines(p)[1],
            "now": {k: conf[SETTING[k]] or n for k, n in zip(KINDS, row)},
            "scale": {k: [refs.BUDGET[e][conf["use"] or "small"][i] for e in ("Faceted", "Mixed", "Round")] for i, k in enumerate(KINDS)}}


COMIC = re.compile(r"\b(comics?|cartoons?|toon|hand-drawn|(?P<lines>line ?art|inked|(?:(?:dark|black|bold|thick|ink|comic) )+(?:out)?lines?))\b", re.I)
OUTLINE = re.compile(r"\b(?:outlines?|line ?art|(?:(?:dark|black|bold|thick|ink|comic) )+lines?|(?<=no )lines|(?<=without )lines|(?<=any )lines)\b", re.I)
NOT = re.compile(r"\b(no|not|never|none|nor|neither|without|avoid|free of|instead of|rather than|\w+n['’]t)\b", re.I)
TURN = re.compile(r"[.,;:!?()\n]|\b(?:but|and|with|only|just)\b", re.I)  # what was denied before doesn't count any more
SAID = {"none": "without lines", "inner": "with inner lines only", "all": "with all lines"}


def said(text):
    """What words say about comic lines: all, none, or nothing. "No outlines" counts more than "cartoon", which is only a style."""
    denied = lambda m: bool(NOT.search(TURN.split(text[:m.start()])[-1]))
    wanted = [m for m in COMIC.finditer(text) if not denied(m)]
    if any(m["lines"] for m in wanted):
        return "all"
    return "none" if any(denied(m) for m in OUTLINE.finditer(text)) else "all" if wanted else ""


def guide_says(p):
    return said("\n".join(t for h, t in style.split(style.read(p)) if h in ("", "Look", "Shape", "Materials")))


def matching(p):
    """The new assets are to look like the user's models, already chosen or still being learned."""
    return ((study.setup(p).get("look") or {}).get("kind") or (p.config()["look"] or {}).get("kind")) == "match"


def lines(p, a=None):
    """Comic lines: none, inner or all, and who decided. The asset wins, then the project, then what images and words say."""
    if a and a.get("lines"):
        return a["lines"], "asset"
    own = p.config()["lines"]
    if own:
        return own, "project"
    if matching(p):
        return "none", ""  # lines the user's models don't have would overturn the look, so only the user switches them on
    seen = "\n".join(str(f[1]) for r in refs.load(p).values() if r["use"] in ("style", "template") for f in r["facts"])
    return guide_says(p) or said(seen) or "none", ""


def set_lines(p, kind, asset=None):
    """The user switches the lines, for the project or for one asset. Empty: back to the usual."""
    if kind not in ("", *store.INK):
        raise Refused("Unknown kind of lines.")
    if asset is None:
        old = lines(p)[0]
        p.configure(lines=kind)
        if lines(p)[0] != old:
            style.switched(p, "lines", "Assets are built %s now, no longer %s", SAID[old], SAID[lines(p)[0]])
        return ""
    p.edit_asset(asset, lines=kind or None)
    a = p.state()[0][asset]
    now, b = lines(p, a)[0], (store.built(a) or [{}])[-1]
    if b and a["status"] in ("review", "approved") and now != (b.get("ink") or ("all" if b.get("lines") else "none")):
        return "Build it %s. Nothing else changes." % SAID[now]
    return ""


def kinds(p):
    return tuple(c["id"] for c in p.config()["classes"]) or KINDS


def spec(p, a):
    """Texture size and simpler versions: from the project's own class, otherwise from the settings."""
    conf = p.config()
    c = next((c for c in conf["classes"] if c["id"] == a.get("kindof")), {})
    return {"texture": c.get("texture", conf["texture"]), "far": c.get("far", conf["far"])}


def kind(a, own=()):
    """What Claude said it is, otherwise guessed from the size."""
    if own and own != KINDS:
        return a["kindof"] if a.get("kindof") in own else own[len(own) // 2]
    return a["kindof"] if a.get("kindof") in KINDS else "small" if max(a["size"]) < .35 else "medium"


def of(p, a, t=None):
    if a.get("limit"):
        return a["limit"]
    t = t or table(p)
    k = kind(a, tuple(t["now"]))
    if t["from"] == "models" and k != "figure" and not p.config()[SETTING[k]]:
        return like(_models(p), max(a["size"]))  # a house may have more than a stool, as in the user's models
    return t["now"][k]


def change(p, asset, **new):
    """limit: number or None for the usual one. kindof: small, medium, figure or one of the project's own classes."""
    if new.get("limit") is not None and not store.whole(new["limit"], 50, 5000000):
        raise Refused("The limit has to be between 50 and 5,000,000 triangles.")
    if "kindof" in new and new["kindof"] not in kinds(p):
        raise Refused("Use one of: %s." % ", ".join(kinds(p)))
    p.edit_asset(asset, **new)


def verdict(p, a, out):
    """Adds limit, shape and lines to the answer for the agent, and a problem if the shape has too many."""
    n, lines = of(p, a), out.get("lines", 0)
    shape = out["tris"] - lines
    out.update(shape_tris=shape, limit=n)
    if shape > n * 1.02:
        out["problems"] = [*out.get("problems", []), over(shape, n)]
    if lines > n * 1.02:
        out["problems"] = [*out.get("problems", []), "Lines and layers have {:,} triangles on top, at most {:,} are allowed. Fewer shells, less detail on layers nobody sees up close, no outline on small parts.".format(lines, n)]
    return out


def over(shape, n):
    return "The shape has {:,} triangles, the limit is {:,}.".format(shape, n)
