"""The style guide before the list, from the user's models, images or words: how far it is and what was found, so that the page can show it live."""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import time

import store
from store import Refused

STEPS = ("read", "compare", "guide", "list", "done")


# ---------- one folder for each folder of models, so that going back to an earlier one costs nothing ----------

def key(p, where, full):
    """A name for what is learned from these places, the same every time."""
    places = [os.path.normcase(os.path.normpath(os.path.join(p.root, os.path.expanduser(w.strip().strip('"'))))) for w in ([where] if isinstance(where, str) else where)]
    return "%s-%s" % (store.slug(os.path.basename(places[-1]) or "models")[:24], hashlib.md5(json.dumps([places, bool(full)]).encode()).hexdigest()[:8])


def current(p):
    return (store.read_json(p.path("work", "_known", "current.json"), {}) or {}).get("key", "")


def base(p, k=None):
    """Where the models that were read and what was learned from them are kept."""
    k = current(p) if k is None else k
    return p.path("work", "_known", k) if k else p.path("work", "_known")  # list names never start with _


def point(p, k):
    os.makedirs(base(p, k), exist_ok=True)
    store.write_json(p.path("work", "_known", "current.json"), {"key": k})


def here(p):
    """The place that belongs to the look the user chose on the page, otherwise the one of the models that were read last."""
    look = setup(p).get("look") or {}
    return base(p, of(p, look)) if given(look) else base(p)


def path(p, at=None):
    return os.path.join(at or here(p), "study.json")


def draft(p, at=None):
    """The style guide while the user is still answering the first questions. It counts once the list is approved."""
    return os.path.join(at or here(p), "STYLE.md")


def load(p, at=None):
    return store.read_json(path(p, at))


def _change(p, fn, at=None):
    with store.lock(path(p, at) + ".lock"):
        d = load(p, at)
        if d is None:
            raise Refused("Nothing is being studied. For models start with: known \"<folder>\".")
        d["t"] = time.time()
        fn(d)
        store.write_json(path(p, at), d)
        return d


def _step(d, step):
    if STEPS.index(step) > STEPS.index(d["step"]):
        d.update(step=step, since=time.time())


# ---------- what the user asked for on the page ----------

def setup(p):
    return store.read_json(p.path("work", "setup.json"), {}) or {}


def wanted(p):
    """The look the user chose on the page, if Claude is to learn it from models and isn't done yet."""
    s = setup(p)
    look = s.get("look") or {}
    return look if s.get("request") and not s.get("ready") and look.get("kind") == "match" else None


def given(look):
    """Did the user say enough about the look for a style guide before the list?"""
    look = look or {}
    return bool({"match": str(look.get("folder") or "").strip(), "words": str(look.get("words") or "").strip(), "images": look.get("images")}.get(look.get("kind")))


def of(p, look):
    """The key for a look from the page. A full study that is done answers a quick look, too."""
    if look.get("kind") in ("words", "images"):
        what = " ".join(look["words"].split()) if look["kind"] == "words" else sorted(look["images"])
        return "%s-%s" % (look["kind"], hashlib.md5(json.dumps([look["kind"], what]).encode()).hexdigest()[:8])
    folder = str(look.get("folder") or "")
    full = key(p, folder, True)
    return full if look.get("how") == "full" or _guide(p, full) else key(p, folder, False)


def _guide(p, k):
    """From how many models or images was the guide in this place learned, 1 for words? 0 if there is none yet."""
    at = base(p, k)
    d = load(p, at)
    return max(1, len(d["read"])) if d and d.get("guide") and os.path.isfile(draft(p, at)) else 0


def learned(p, look):
    """From how many models or images was this style learned already? 0 if it wasn't."""
    if not given(look):
        return 0
    return _guide(p, of(p, look))


ASKS = {"list": "suggest_list", "style": "learn_style", "fill": "fill_gaps"}


def event(p, s=None):
    """What Claude gets to hear for the current request."""
    s = s or setup(p)
    out = {"type": ASKS[s.get("ask", "list")], "request": s["request"], **{k: s[k] for k in ("idea", "look", "use", *(["rows"] if s.get("ask") == "fill" else [])) if s.get(k)}}
    if learned(p, s.get("look")):
        out["style_learned"] = draft(p, base(p, of(p, s["look"])))
    elif s.get("ask") != "fill" and given(s.get("look")) and s["look"]["kind"] != "match":
        out["write_the_style_guide_to"] = draft(p, base(p, of(p, s["look"])))
    return out


def check(p, given):
    """Raises Refused if Claude works on something the user doesn't want any more."""
    s = setup(p)
    n = s.get("request")
    if given is None and (not n or s.get("ready")) or n and given == n:
        return
    if not n or s.get("ready"):
        raise Refused("Request %d is over and nothing else is wanted right now. Stop what you do for it and run wait." % given)
    now = "The user wants this now: " + json.dumps(event(p, s), ensure_ascii=False)
    raise Refused(("Add --request %d. " % n if given is None else "Request %d is over, the user changed the answers. Stop what you do for it. " % given) + now)


def _number(p):
    """Never the same number twice, also after the first questions were cancelled."""
    f = p.path("work", "requests.json")
    n = (store.read_json(f, {}) or {}).get("last", 0) + 1
    store.write_json(f, {"last": n})
    return n


def edit(p):
    """Page and Claude both write the answers, one after the other."""
    os.makedirs(p.path("work"), exist_ok=True)
    return store.lock(p.path("work", "setup.lock"))


def ask(p, d):
    """The page sends the answers. want: list, style (the list stays), fill, or stop (nothing is needed any more).
    The same question twice is one request, so going back and forth disturbs nothing."""
    with edit(p):
        old = setup(p)
        new = {**old, **{k: d[k] for k in ("step", "seen", "idea", "paste", "text", "look", "use", "quick", "add", "want", "title", "keep") if k in d}}
        want, look = d.get("want"), new.get("look") or {}
        if "rows" in d and (want or old.get("ready") and d.get("told") == old.get("asked")):
            new["rows"] = d["rows"]  # changes in the list, but never over a newer one from Claude
        done = learned(p, look)
        if want in ASKS or want == "stop":
            sign = [want, *(new.get(k) for k in ("idea", "text", "quick", "add")), {k: look.get(k) for k in ("kind", "folder", "how", "words", "images")}]
            if done and look["kind"] == "match":
                point(p, of(p, look))
            if want == "stop" or want == "style" and done:
                if not old.get("ready"):
                    new.update(request=_number(p), asked=time.time())
                new.update(ready=True, want="")
            elif want == "fill" or d.get("fresh") or old.get("for") != sign or not old.get("asked"):
                new.update(ask=want, asked=time.time(), ready=False, request=_number(p))
                if want != "fill" and not done and given(look) and look["kind"] != "match":
                    _start(p, look)
            elif old.get("ready"):
                new["want"] = ""  # Claude finished while the user was looking at something else
            new["for"] = sign
        store.write_json(p.path("work", "setup.json"), new)
        return {"ready": bool(new.get("ready")), "learned": done, "asked": new.get("asked", 0)}


def _unread(look, d):
    return [n for n in look["images"] if n in d and not d[n]["read"]]


def _start(p, look):
    """Words and images have nothing to read in with Blender, so this begins with the order itself."""
    import refs
    at, images = base(p, of(p, look)), list(look.get("images") or []) if look["kind"] == "images" else []
    os.makedirs(at, exist_ok=True)
    begin(p, images, len(images), False, "", at)
    left = _unread(look, refs.load(p)) if images else []
    _change(p, lambda d: (d.update(read=[n for n in images if n not in left]), _step(d, "compare" if left else "guide")), at)


def image_read(p):
    """Claude wrote down what one of the style images shows."""
    import refs
    look = setup(p).get("look") or {}
    if look.get("kind") == "images" and given(look) and load(p):
        left = _unread(look, refs.load(p))
        _change(p, lambda d: (d.update(read=[n for n in d["models"] if n not in left]), None if left else _step(d, "guide")))


def learning(p):
    """Is Claude to write a style guide for the current order?"""
    s = setup(p)
    return bool(s.get("request") and not s.get("ready") and s.get("ask") != "fill" and given(s.get("look")))


def shown(p):
    """What the page shows of the learning: only what belongs to the folder the user chose."""
    return load(p)


def drop(p):
    """The user cancelled the first questions: nothing that was learned for them stays."""
    if setup(p).get("request") and not p.list_names():
        shutil.rmtree(p.path("work", "_known"), ignore_errors=True)


# ---------- learning ----------

def begin(p, models, found, full, folder="", at=None):
    now = time.time()
    store.write_json(path(p, at), {"id": "%d" % (now * 1000), "folder": folder, "full": bool(full), "found": found, "models": models, "read": [], "kinds": [], "step": "read", "began": now, "since": now, "t": now})


def read_one(p, name, at=None):
    _change(p, lambda d: d["read"].append(name), at)


def reading_done(p, at=None, read=None):
    def fn(d):
        if read is not None:
            d["read"] = read
        _step(d, "compare")
    _change(p, fn, at)


def kinds(p, rows):
    """The models sorted by what they are: [{name, models}]."""
    def fn(d):
        have, seen = set(d["read"]), set()
        out, given_ = [], [[(i[6:] if i.startswith("known:") else i).lower() for i in r["models"]] for r in rows]
        single = {i for r in given_ for i in r if "*" not in i}
        for r, ids in zip(rows, given_):
            # patterns like "brickwall*" take what is not named anywhere and not taken by a kind before
            ids = list(dict.fromkeys(m for i in ids for m in ([m for m in d["read"] if m not in single and m not in seen and fnmatch.fnmatchcase(m, i)] if "*" in i else [i])))
            odd = [i for i in ids if i not in have]
            if odd:
                raise Refused("These models weren't read: %s." % ", ".join(odd[:8]))
            twice = [i for i in ids if i in seen]
            if twice:
                raise Refused("In two kinds at once: %s." % ", ".join(twice[:8]))
            seen.update(ids)
            if not str(r["name"]).strip() or not ids:
                raise Refused("Every kind needs a name and models.")
            out.append({"name": " ".join(str(r["name"]).split())[:40], "models": ids})
        if not 1 <= len(out) <= 6:
            raise Refused("Sort them into two to six kinds.")
        left = [i for i in d["read"] if i not in seen]
        if left:
            raise Refused("%d models are in no kind yet: %s." % (len(left), ", ".join(left[:12])))
        d["kinds"] = out
        _step(d, "compare")
    return _change(p, fn)


def note(p, kind, colors, rule):
    """What Claude found out about one kind, or about all models in a quick look."""
    odd = [c for c in colors if not re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    if odd or not 1 <= len(colors) <= 8:
        raise Refused("Name one to eight colours like #c98f55.")
    rule = " ".join(rule.split())
    if len(rule) > 160:
        raise Refused("The rule has %d characters, the page has room for 160. The style guide has room for more." % len(rule))

    def fn(d):
        if not d["kinds"]:
            d["kinds"] = [{"name": "", "models": list(d["read"])}]
        k = next((k for k in d["kinds"] if k["name"].lower() == (kind or "").strip().lower()), None)
        if k is None:
            raise Refused("There is no kind called %s. There are: %s." % (kind or "(none)", ", ".join(k["name"] for k in d["kinds"])))
        k.update(colors=colors, rule=rule)
        if all("rule" in k for k in d["kinds"]):
            _step(d, "guide")
    return _change(p, fn)


def guide_done(p):
    """The style guide is written. If only the style was asked for, that is all."""
    if setup(p).get("request") and not os.path.isfile(draft(p)):
        raise Refused("There is no %s yet." % draft(p))

    def fn(d):
        d["guide"] = True
        _step(d, "list")
    d = _change(p, fn)
    with edit(p):
        s = setup(p)
        if s.get("ask") == "style" and learning(p):
            s.update(ready=True, want="")
            store.write_json(p.path("work", "setup.json"), s)
    return d


def question(p, text, options):
    if not 2 <= len(options) <= 4:
        raise Refused("Name two to four answers with --options.")
    return _change(p, lambda d: d.update(ask={"text": " ".join(text.split())[:300], "options": [o.strip()[:80] for o in options], "t": time.time()}))


def answer(p, choice):
    def fn(d):
        a = d.get("ask")
        if not a or choice not in a["options"]:
            raise Refused("This question is answered already.")
        d["waited"] = d.get("waited", 0) + time.time() - a["t"]
        d["answer"] = {"question": a["text"], "answer": choice, "t": time.time()}
        d["since"] += time.time() - a["t"]
        del d["ask"]
    return _change(p, fn)


def finish(p):
    if load(p):
        _change(p, lambda d: _step(d, "done"))


def settle(p, look):
    """The list is approved. Returns the style guide the user saw above it, or "" if there was none for this look."""
    match = look.get("kind") == "match"
    text = ""
    if learned(p, look):
        if match:
            point(p, of(p, look))
        with open(draft(p, base(p, of(p, look))), encoding="utf-8") as f:
            text = f.read()
    if not match and os.path.exists(os.path.join(base(p), "index.json")):
        store.write_json(os.path.join(base(p), "unused.json"), {"look": look.get("kind")})  # the user's models, but no example for the style
    keep, top = current(p), p.path("work", "_known")
    for d in os.listdir(top) if os.path.isdir(top) else []:
        q = os.path.join(top, d)
        if d not in (keep, "current.json") and (keep or os.path.exists(os.path.join(q, "study.json"))):
            shutil.rmtree(q, ignore_errors=True) if os.path.isdir(q) else os.remove(q)
    return text


def unused(p):
    """The models are there, but the user chose another look than theirs."""
    return os.path.exists(os.path.join(base(p), "unused.json"))
