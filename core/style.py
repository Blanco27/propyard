"""STYLE.md is the only place where the style lives. The page changes it in place, everything it doesn't know stays as it is."""
import os
import re
import time

import store
import study
from store import Refused

MOST = 15  # learned rules
HEADS = ("Look", "Signature", "Palette", "Shape", "Materials", "Triangle budget", "Avoid", "Learned")
COLOR = re.compile(r"([^,;#\n]*?)[ \t]*(#[0-9a-fA-F]{6})\b")


def path(p):
    return p.path("STYLE.md")


def read(p):
    try:
        with open(path(p), encoding="utf-8") as f:
            return f.read().replace("\r\n", "\n")
    except OSError:
        return ""


def write(p, text):
    os.makedirs(p.dir, exist_ok=True)
    tmp = path(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip("\n") + "\n")
    os.replace(tmp, path(p))


def split(text):
    """[title, body] per section, in order. The part before the first heading has an empty title."""
    parts = re.split(r"(?m)^## +(.+?) *\n", text if text.endswith("\n") else text + "\n")
    return [["", parts[0]]] + [[parts[i], parts[i + 1]] for i in range(1, len(parts), 2)]


def join(sections):
    return "".join(("## %s\n" % t if t else "") + b for t, b in sections)


def colors(body):
    out = []
    for m in COLOR.finditer(body):
        name = re.sub(r"^[\s\-*:.]+|[\s\-*:(]+$", "", m[1])
        name = re.sub(r"^and\b\s*", "", name, flags=re.I)
        out.append({"name": name[:1].upper() + name[1:], "hex": m[2].lower()})
    return out


def view(p, text=None):
    """What the page shows. Colours are taken out of the text of their section."""
    text = read(p) if text is None else text
    if not text.strip():
        return None
    out, palette = [], []
    for i, (title, body) in enumerate(split(text)):
        if not title:
            body = re.sub(r"(?m)^# .*\n?", "", body).replace("Every agent reads this before building.", "")
            if not body.strip():
                continue
            title = "Look"
        if title.lower().startswith(("palette", "colour", "color")):
            palette = colors(body)
            body = "\n".join(x for x in body.split("\n") if not COLOR.search(x))
        if title.lower() == "shape":
            body = bare(body)
        out.append({"i": i, "title": title, "text": body.strip()})
    return {"sections": out, "colors": palette}


EDGES = ("Faceted", "Mixed", "Round")
FIRST = re.compile(r"\A(\s*(?:[-*]\s+)?)(faceted|mixed|round)\b", re.I)


def edges(p):
    """How round the shapes are: the first word of the first point under Shape. None if the guide doesn't say."""
    m = FIRST.match(next((b for t, b in split(read(p)) if t.lower() == "shape"), ""))
    return m.group(2).capitalize() if m else None


def bare(body):
    """The points under Shape without that word, the page shows it as a button."""
    m = FIRST.match(body)
    if not m:
        return body
    line, _, more = body[m.end():].partition("\n")
    words = line.lstrip(" :,.").strip()
    return ("- %s\n" % (words[0].upper() + words[1:]) if words else "") + more


def set_edges(p, kind):
    """The user picks how round the shapes are. The first point under Shape starts with that word. Empty: Claude decides."""
    if kind and kind not in EDGES:
        raise Refused("Unknown shape.")
    old = edges(p)
    if kind == (old or ""):
        return
    s = split(read(p) or "# Style guide\n\nEvery agent reads this before building.\n\n")
    part = next((x for x in s if x[0].lower() == "shape"), None)
    if not kind:
        part[1] = "\n" + bare(part[1]).strip("\n") + "\n\n"
        return write(p, join(s))
    if part is None:
        at = next((i for i, (t, _) in enumerate(s) if t in ("Materials", "Triangle budget", "Avoid", "Learned")), len(s))
        s[at - 1][1] = s[at - 1][1].rstrip("\n") + "\n\n"
        s.insert(at, ["Shape", "\n- %s\n\n" % kind])
    elif old:
        part[1] = FIRST.sub(lambda m: m.group(1) + kind, part[1], count=1)
    else:
        part[1] = "\n- %s\n%s\n\n" % (kind, part[1].strip())
    write(p, join(s))
    switched(p, "edges", "Shapes are %s now, no longer %s", old and old.lower(), kind.lower())


def switched(p, key, text, old, new):
    """The user switched the look with a button. Approved assets count as older style, there and back again is no change."""
    if old and any(a["status"] == "approved" for n in p.list_names() for a in p.state(n)[0].values()):
        log = changes(p)
        first = log.pop()["was"] if log and log[-1].get("key") == key else old  # clicking through the choices is one change
        if first != new:
            log.append({"t": round(time.time(), 2), "text": text % (new, first), "key": key, "was": first})
        store.write_json(p.path("style-changes.json"), log)


def set_section(p, i, text):
    s = split(read(p))
    if not 0 <= i < len(s):
        raise Refused("The style guide changed in the meantime. Reload the page.")
    title, body = s[i]
    text = text.strip()
    if title.lower() == "shape" and edges(p) and not FIRST.match(text):  # keep the choice, the page doesn't show the word
        words = text.lstrip("-* ")
        text = "- %s%s" % (edges(p), ": " + words[0].lower() + words[1:] if words else "")
    if title.lower().startswith(("palette", "colour", "color")):
        text = "\n".join(x for x in body.strip().split("\n") if COLOR.search(x)) + ("\n\n" + text if text else "")
    if not title:
        head = [x for x in body.split("\n") if x.startswith("# ") or x == "Every agent reads this before building."]
        text = "\n\n".join(head + [text])
        s[i][1] = text + "\n\n"
    else:
        s[i][1] = "\n" + text + "\n\n"
    write(p, join(s))


def set_color(p, n, value):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise Refused("This is not a colour.")
    s = split(read(p))
    for part in s:
        if part[0].lower().startswith(("palette", "colour", "color")):
            found = list(COLOR.finditer(part[1]))
            if n < len(found):
                a, b = found[n].span(2)
                part[1] = part[1][:a] + value + part[1][b:]
                return write(p, join(s))
    raise Refused("The style guide changed in the meantime. Reload the page.")


def signature(p, text=None):
    """The rules for the recurring mark, empty if the project has none."""
    return next((b.strip() for t, b in split(read(p) if text is None else text) if t.lower() == "signature"), "")


def _file(f):
    with open(f, encoding="utf-8") as h:
        return h.read()


def has_sign(p):
    """Is there a mark, in the style guide or in the first answers on the page?"""
    look = study.setup(p).get("look") or {}
    return bool(signature(p) or study.learned(p, look) and signature(p, _file(study.draft(p, study.base(p, study.of(p, look))))) or str(look.get("sign") or "").strip() or look.get("signImages"))


def signed(p):
    """How many assets of all lists carry the mark, and how many there are."""
    rows = [a for n in p.list_names() for a in p.state(n)[0].values() if a["status"] != "removed"]
    return sum(bool(a.get("sign")) for a in rows), len(rows)


def add_signature(p):
    """An empty place for a recurring mark. Most projects do without."""
    s = split(read(p) or "# Style guide\n\nEvery agent reads this before building.\n\n")
    if any(t.lower() == "signature" for t, _ in s):
        return
    at = next((i for i, (t, _) in enumerate(s) if t in ("Avoid", "Learned")), len(s))
    s[at - 1][1] = s[at - 1][1].rstrip("\n") + "\n\n"
    s.insert(at, ["Signature", "\n"])
    write(p, join(s))


def add_shape(p, text):
    """One more point under Shape, for a kind of thing the guide said nothing about."""
    text = " ".join(text.split()).lstrip("-* ")
    if not text:
        raise Refused("The rule is empty.")
    s = split(read(p) or "# Style guide\n\nEvery agent reads this before building.\n\n")
    for part in s:
        if part[0].lower() == "shape":
            part[1] = "\n" + (part[1].strip() + "\n" if part[1].strip() else "") + "- " + text + "\n\n"
            break
    else:
        at = next((i for i, (t, _) in enumerate(s) if t in ("Materials", "Triangle budget", "Avoid", "Learned")), len(s))
        s[at - 1][1] = s[at - 1][1].rstrip("\n") + "\n\n"
        s.insert(at, ["Shape", "\n- " + text + "\n\n"])
    write(p, join(s))


def rules(p):
    for title, body in split(read(p)):
        if title == "Learned":
            return [x[2:].strip() for x in body.split("\n") if x.startswith("- ")]
    return []


def learn(p, rule, name=""):
    rule = " ".join(rule.split())
    if not rule:
        raise Refused("The rule is empty.")
    have = rules(p)
    if len(have) >= MOST:
        raise Refused("There are %d learned rules already. Merge similar ones in STYLE.md first." % len(have))
    line = "- %s%s\n" % (rule, " (from %s)" % name if name else "")
    s = split(read(p) or "# Style guide\n\nEvery agent reads this before building.\n\n")
    for part in s:
        if part[0] == "Learned":
            part[1] = "\n" + (part[1].strip() + "\n" if part[1].strip() else "") + line + "\n"
            break
    else:
        s[-1][1] = s[-1][1].rstrip("\n") + "\n\n"
        s.append(["Learned", "\n" + line])
    write(p, join(s))


def marks(look):
    """The mark the user named on the page, as points for the style guide."""
    m = [str(look.get("sign") or "").strip()] + ["The mark is on the image `.asset-review/refs/%s`" % os.path.basename(str(n)) for n in look.get("signImages") or []]
    return "".join("- %s\n" % x for x in m if x)


def first(look):
    kind = look.get("kind")
    body = {"words": look.get("words", ""), "match": "Match the models in `%s`." % look.get("folder", ""),
            "images": "Colours, shapes and surfaces come from the style images.",
            "later": "Not decided yet. Suggest one style with the first builds and keep to it."}.get(kind, "")
    sign = marks(look)
    return "# Style guide\n\nEvery agent reads this before building.\n\n## Look\n\n%s\n%s" % (body.strip(), "\n## Signature\n\n" + sign if sign else "")


# ---------- the style moves on while assets are approved already ----------

def changes(p):
    return store.read_json(p.path("style-changes.json"), []) or []


def changed(p, text):
    """Notes that the look changed. Everything approved before counts as older style until the user decides."""
    if not text.strip():
        raise Refused("Say in one short sentence what looks different now.")
    store.write_json(p.path("style-changes.json"), changes(p) + [{"t": round(time.time(), 2), "text": text.strip()[:300]}])


def older(a, log):
    """What changed since an approved asset was built, approved or kept, whatever came last."""
    if a["status"] != "approved":
        return []
    t = max([c["end"] for c in a["clips"] if c["end"]] + [a.get("kept", 0)])
    return [c["text"] for c in log if c["t"] > t]
