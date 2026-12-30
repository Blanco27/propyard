"""Fills a project for page tests without waiting for Blender: the example chest serves as every model."""
import os, shutil, sys, time
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."); sys.path.insert(0, os.path.join(R, "core"))
import store, work
root, kind = sys.argv[1:]; p = store.Project(root); S = os.path.join(R, "page", "static")
def rows(names, group="Storage"): return [dict(name=n, desc="A solid wooden chest with iron bands and a brass lock", size=[1.03, .68, .77], group=group) for n in names]
def fake(a, stage=3, note="Lock and rings are in place.", parts=()):
    n = len(store.built(p.state()[0][a])) + 1; f = p.folder(a, n); os.makedirs(f); shutil.copy(os.path.join(S, "example-%d.glb" % stage), os.path.join(f, "model.glb"))
    for x in ["thumb.webp"] + ["photo-%d.webp" % i for i in range(8)]: shutil.copy(os.path.join(S, "figure.webp"), os.path.join(f, x))
    store.write_json(os.path.join(f, "beside.json"), list(p.state()[0]))  # as if it had been compared with every other asset
    p.add("build", a, note=note, tris=9000 + n, size=[1.03, .68, .77], problems=[], parts=list(parts)); p.add("photos", a, count=8)
def pass_(a, text=""): p.add("submit", a); p.add("checked", a, ok=True, text=text)
if kind == "states":
    work.approve_list(p, "Storage room", rows(["Treasure chest", "Travel trunk", "Tool box", "Old crate", "Sea chest", "Small casket", "Coffer", "Strongbox"])); L = list(p.state()[0])
    for a in L[:7]: p.add("start", a)
    fake(L[0], 1, "Rough shape."); fake(L[0]); pass_(L[0]); fake(L[1]); pass_(L[1], "The left ring sits a little too high."); fake(L[2], 2); fake(L[3]); p.add("submit", L[3]); fake(L[4])
    for _ in range(3): p.add("step", L[4], step="build"); p.add("failed", L[4], text="Blender took longer than 15 minutes and was stopped.", log="line 12")
    fake(L[5]); pass_(L[5]); work.decide(p, "change", L[5], text="The lid is too flat."); fake(L[6]); pass_(L[6]); work.decide(p, "approve", L[6])
if kind == "guide":
    work.approve_list(p, "Storage room", rows(["Treasure chest", "Travel trunk", "Tool box"]))
    P = lambda n, t: "".join("- %s number %d\n" % (t, i + 1) for i in range(n))
    with open(p.path("STYLE.md"), "w", encoding="utf-8") as f: f.write("# Style guide\n\n## Look\n\n- An old castle in `models`.\n- Worn but standing.\n\n## Palette\n\n" + "".join("- Tone %d #%02X8050\n" % (i, 40 + i * 8) for i in range(14)) + "\n## Shape\n\n" + P(17, "A rule about the shape that is long enough to need more than a single line in its card,") + "\n## Materials\n\n" + P(12, "Material rule") + "\n## Triangles\n\n" + P(3, "Note") + "\n## Signature\n\n" + P(4, "Mark") + "\n## Avoid\n\n" + P(10, "Bad thing"))
if kind == "made":
    names = ["Oak", "Dark walnut with carvings", "Iron", "Brass", "Rope", "Slate"]
    work.approve_list(p, "Storage room", rows(["Treasure chest", "Travel trunk", "Tool box"])); L = list(p.state()[0]); os.makedirs(p.path("kit"), exist_ok=True)
    for i, n in enumerate(names): shutil.copy(os.path.join(S, "figure.webp"), p.path("kit", "m%d.webp" % i))
    store.write_json(p.path("kit", "kit.json"), {"parts": [{"id": "m%d" % i, "name": n, "use": "for tests", "v": 1} for i, n in enumerate(names)]})
    with open(p.path("STYLE.md"), "a", encoding="utf-8") as f: f.write("\n## Shape\n\n" + "- Thick boards\n" * 25)
    fake(L[0], 1, "Rough shape.", ["Oak"]); fake(L[0], 3, parts=["Oak", names[1], "Slate", "Gone from the kit"]); pass_(L[0]); fake(L[1]); pass_(L[1])
if kind == "sentback":
    work.approve_list(p, "Storage room", rows(["Treasure chest"])); a = "treasure-chest"
    fake(a, 1, "Rough shape."); fake(a, 2, "With bands."); p.add("submit", a); p.add("checked", a, ok=False, text="The lid is flat."); fake(a, 3, "Round lid."); pass_(a)
if kind == "long":
    names = ["%s %s %d" % (a, b, i) for i in range(5) for a in ("Oak", "Iron", "Stone", "Old", "Royal") for b in ("chest", "table", "bench", "shelf", "lamp", "stool")]
    work.approve_list(p, "Castle", [r for g in range(5) for r in rows(names[g * 30:g * 30 + 30], ["Hall", "Kitchen", "Chapel", "Cellar", "Tower"][g])]); L = list(p.state()[0])
    for i, a in enumerate(L[:60]): p.add("start", a); fake(a); i < 50 and pass_(a); i < 30 and work.decide(p, "approve", a)

if kind == "quality":
    import json, known, refs, style
    work.approve_list(p, "Storage room", rows(["Treasure chest", "Travel trunk", "Tool box"]) + rows(["Old crate", "Sea chest", "Small casket"], "Boxes") + rows(["Coffer", "Strongbox", "Barrel"], "Metal"), "small", dict(kind="words", words="Low poly, chunky shapes, warm friendly colours, flat shading"))
    with open(p.path("STYLE.md"), "a", encoding="utf-8") as f: f.write("\n## Palette\n\nOne warm accent per asset.\n\n- Wood light #C98F55, wood mid #A86F3C, wood dark #7A4C2A\n- Cream #F3E6CB, iron #4C5560, brass #E8AA3A\n\n## Shape\n\n- Thick boards, nothing under 1.5 cm\n- One wide bevel on large edges\n\n## Triangle budget\n\nChests up to 9000, everything else up to 3000.\n\n## Avoid\n\n- Pure black\n- Perfectly straight planks\n")
    os.makedirs(p.path("refs"), exist_ok=True); shutil.copy(sys.argv[0].replace("seed.py", "ref.png"), p.path("refs", "chest.png")); shutil.copy(p.path("refs", "chest.png"), p.path("refs", "look.png"))
    refs.add(p, "chest.png", "asset", "treasure-chest", "storage-room"); refs.add(p, "look.png", "project", "", "", "style")
    refs.save_brief(p, "chest.png", dict(title="Chest, two views", views=["Front", dict(view="Right", box=[.5, 0, .5, 1])], facts=[["Shape", "Box with a round lid, a little wider than high"], ["Materials", "Reddish boards, dark iron bands"], ["Colours", "Warm brown, grey blue iron, yellow lock"]], differs="The image shows two rings, the description names none.", missing="The back and the underside."))
    f = known.folder(p, "garden-box"); os.makedirs(f); shutil.copy(os.path.join(S, "example-3.glb"), os.path.join(f, "model.glb")); [shutil.copy(os.path.join(S, "figure.webp"), os.path.join(f, n)) for n in ("thumb.webp", "photo.webp")]; store.write_json(known.folder(p, "index.json"), [dict(id="garden-box", name="Garden box", size=[1, .6, .8], tris=9000, materials=["Wood"], file="x")])
    for a in ("treasure-chest", "old-crate"): p.add("start", a); fake(a); pass_(a)
    p.add("fit", "treasure-chest", material="Wood", **{"with": "known:garden-box"}, ok=True, text="Same warm brown, boards equally thick."); p.add("asked", "coffer", text="The image shows three locks, your description says one. Which should I build?", options=["One lock", "Three locks"]); style.learn(p, "Iron bands at least 3 cm wide", "Old crate"); style.learn(p, "Locks in warm yellow")
if kind == "own":
    import known; me = os.path.dirname(os.path.abspath(__file__)); p.configure(blender=os.path.join(me, "..", "..", "tests", "fake_blender.py"), kit=False, fit=False, tests=False)
    work.approve_list(p, "Castle", rows(["Map table", "Long bench", "Banner"], "Hall") + rows(["Royal well", "Wall lantern"], "Courtyard") + rows(["Open chest"], "Treasury"), "small", dict(kind="words", words="Plain")); L = list(p.state()[0])
    for a in L[:2] + L[3:]: p.add("start", a); fake(a); pass_(a)
    for a in L[:2] + [L[3], L[5]]: work.decide(p, "approve", a)
    for a in (L[2], L[3]): p.edit_asset(a, sign=True)
    m = os.path.join(root, "Models"); os.makedirs(m)
    for n in ["Anvil", "Barrel", "Cart", "Door"]: shutil.copy(os.path.join(S, "example-3.glb"), os.path.join(m, n + ".glb"))
    open(os.path.join(m, "Extra.glb"), "w").write("no"); known.MOST = 2; known.read(p, "Models")
    if not any(i["id"] == "anvil" for i in known.index(p)): known.more(p, ["anvil"])
if kind == "names":
    work.approve_list(p, "Castle", rows(["GardenWallFountainB", "CastleGateHouseWithTwoTowersAndMoat", "superwidemultistoreywarehouseshelf", "Red jug", "castle_wall_corner_broken_left"])); [(p.add("start", a), fake(a)) for a in list(p.state()[0])[:3]]; pass_(list(p.state()[0])[0]); work.decide(p, "approve", list(p.state()[0])[0])
