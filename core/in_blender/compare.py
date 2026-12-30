"""Runs inside Blender: puts things next to each other that Claude has to compare."""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_build as rb  # noqa: E402


def middle(q, w, h):
    """The part of a photo that holds the model, as wide as the template is, so both appear equally large."""
    img = bpy.data.images.load(q["image"])
    W, H = img.size
    bpy.data.images.remove(img)
    b = q.get("box") or [0, 0, 1, 1]
    img = bpy.data.images.load(q["photo"])
    pw, ph = img.size
    bpy.data.images.remove(img)
    wide = min(.66, max(.66 * ph / pw * max(1.3 * b[2] * W / (b[3] * H), w / h), .2))
    return [(1 - wide) / 2, .17, wide, .66]


def cell(path, w, h, box=None, back=.72, mirror=False, cover=False):
    """A picture fitted into w x h, transparent parts on grey. cover: its middle fills the whole cell."""
    img = bpy.data.images.load(path)
    W, H = img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(H, W, 4)
    if box:
        x, y, bw, bh = box
        px = px[max(0, round((1 - y - bh) * H)):round((1 - y) * H), round(x * W):round((x + bw) * W)]
    if cover:
        H, W = px.shape[:2]
        b, t = min(W, round(H * w / h)), min(H, round(W * h / w))
        px = px[(H - t) // 2:(H - t) // 2 + t, (W - b) // 2:(W - b) // 2 + b]
    if mirror:
        px = px[:, ::-1]
    H, W = px.shape[:2]
    px = np.concatenate([px[..., :3] * px[..., 3:] + back * (1 - px[..., 3:]), np.ones((H, W, 1), np.float32)], 2)
    k = min(w / W, h / H)
    nw, nh = max(1, int(W * k)), max(1, int(H * k))
    small = bpy.data.images.new("c", W, H, alpha=True)
    small.pixels.foreach_set(px.astype(np.float32).ravel())
    small.scale(nw, nh)
    out = np.empty(nw * nh * 4, dtype=np.float32)
    small.pixels.foreach_get(out)
    bpy.data.images.remove(small)
    page = np.full((h, w, 4), back, dtype=np.float32)
    page[..., 3] = 1
    y, x = (h - nh) // 2, (w - nw) // 2
    page[y:y + nh, x:x + nw] = out.reshape(nh, nw, 4)
    return page


GLYPHS = {g[0]: [[int(g[2 + 2 * x:4 + 2 * x], 16) >> y & 1 for x in range(5)] for y in range(7)] for g in (
    "0:3E5149453E 1:00427F4000 2:4261514946 3:2141454B31 4:1814127F10 5:2745454539 6:3C4A494930 "
    "7:0171090503 8:3649494936 9:064949291E a:7E1111117E b:7F49494936 c:3E41414122 d:7F4141221C "
    "e:7F49494941 f:7F09090901 g:3E4149497A h:7F0808087F i:00417F4100 j:2040413F01 k:7F08142241 "
    "l:7F40404040 m:7F020C027F n:7F0408107F o:3E4141413E p:7F09090906 q:3E4151215E r:7F09192946 "
    "s:4649494931 t:01017F0101 u:3F4040403F v:1F2040201F w:3F4038403F x:6314081463 y:0708700807 "
    "z:6151494543 -:0808080808 ").split()}


def named(page, name):
    """The id under a picture, in one or two lines, so that nobody has to count rows and columns."""
    w = page.shape[1]
    k = 3 if len(name) <= 2 * (w // 18) else 2
    n = w // (6 * k)
    strip = np.ones((52, w, 4), np.float32)
    for row, text in enumerate([name[i:i + n] for i in range(0, min(len(name), 2 * n), n)]):
        x0 = (w - len(text) * 6 * k) // 2
        for c, letter in enumerate(text):
            g = np.kron(np.array(GLYPHS.get(letter, GLYPHS["-"])), np.ones((k, k)))[::-1] > 0
            y, x = 52 - 4 - (row + 1) * 8 * k + k, x0 + c * 6 * k
            strip[y:y + 7 * k, x:x + 5 * k, :3][g] = .05
    return np.concatenate([strip, page], 0)


def save(page, out):
    h, w = page.shape[:2]
    img = bpy.data.images.new("Page", w, h)
    img.pixels.foreach_set(np.ascontiguousarray(page).ravel())
    img.filepath_raw, img.file_format = out, "PNG"
    img.save()


def grid(cells, columns):
    h, w = cells[0].shape[:2]
    blank = np.full((h, w, 4), 1, dtype=np.float32)
    cells = cells + [blank] * (-len(cells) % columns)
    rows = [np.concatenate(cells[i:i + columns], 1) for i in range(0, len(cells), columns)]
    return np.concatenate(rows[::-1], 0)


def beside(models, out, around=False):
    """All models on one floor in the same light: twice in real size, then all equally large, so that faces and edges can be compared. around: before and after of one model, from the front, from behind and from above."""
    x, all_, each = 0, [], []
    for f in models:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f)
        new = [o for o in bpy.data.objects if o not in before]
        parts = [o for o in new if o.type == "MESH"]
        bpy.context.view_layer.update()
        for o in parts:
            m = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = m
        bpy.context.view_layer.update()
        lo, hi = rb.bounds(parts)
        gap = .15 * max(hi - lo)
        for o in parts:
            o.matrix_world = Matrix.Translation((x + gap - lo.x, -(lo.y + hi.y) / 2, -lo.z)) @ o.matrix_world
        x += hi.x - lo.x + 2 * gap
        all_ += parts
        each.append(parts)
    bpy.context.view_layer.update()
    folder = os.path.dirname(out)
    shoot, _ = rb.studio(all_, folder)
    views = ((.35, -.9, .35), (-.35, .9, .35), (.001, -.25, 1)) if around else ((.35, -.9, .3), (.001, -1, .08))
    for i, v in enumerate(views):
        shoot("beside-%d.webp" % i, v, 1600, 800, .92)
    if around:
        return _page(folder, out)
    for o in [o for o in bpy.data.objects if o not in all_]:
        bpy.data.objects.remove(o)
    x = 0
    for parts in each:
        lo, hi = rb.bounds(parts)
        k = 1 / max((hi - lo).length, 1e-6)
        for o in parts:
            o.matrix_world = Matrix.Translation((x + (hi.x - lo.x) * k / 2, 0, 0)) @ Matrix.Scale(k, 4) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)) @ o.matrix_world
        x += (hi.x - lo.x) * k + .12
    bpy.context.view_layer.update()
    shoot, _ = rb.studio(all_, folder)
    shoot("beside-2.webp", (.35, -.9, .3), 1600, 800, .97)
    _page(folder, out)


def _page(folder, out):
    pics = [os.path.join(folder, "beside-%d.webp" % i) for i in range(3)]
    save(grid([cell(p, 1600, 800) for p in pics], 1), out)
    for p in pics:
        os.remove(p)


if __name__ == "__main__":
    job = json.load(open(sys.argv[-1], encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for s in job.get("sheets", []):
        save(grid([named(cell(p, 320, 240, back=.8), n) for p, n in zip(s["pictures"], s["names"])], 6), s["out"])
    if job.get("pairs"):
        save(grid([c for q in job["pairs"][:3] for c in (cell(q["image"], 900, 620, q.get("box"), mirror=q.get("mirror")), cell(q["photo"], 900, 620, middle(q, 900, 620)))], 2), job["ref"])
    if job.get("models"):
        beside(job["models"], job["beside"], job.get("around"))
    rb.say("DONE")
