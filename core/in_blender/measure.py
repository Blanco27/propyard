"""Runs inside Blender: measures models the user has, so that the style guide can name real sizes and colours."""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_build as rb  # noqa: E402


def spread(v, k=100, digits=1):
    """Quarter, middle and three quarters, in centimetres."""
    return [round(float(x) * k, digits) for x in np.percentile(v, (25, 50, 75))]


def islands(bm):
    """Pieces that aren't connected to each other."""
    seen, out = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        stack, piece = [f], []
        seen.add(f)
        while stack:
            x = stack.pop()
            piece.append(x)
            for e in x.edges:
                for y in e.link_faces:
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
        out.append(piece)
    return out


def box(piece):
    """Length, width and thickness of a piece, however it is turned, and its points in that frame."""
    p = np.array([v.co[:] for v in {v for f in piece for v in f.verts}])
    c = p - p.mean(0)
    q = c @ np.linalg.svd(c, full_matrices=False)[2].T
    return q.max(0) - q.min(0), q


def sides(d, q):
    """Diameter and number of sides of a ring, a disc or a round post. 0 sides if it isn't round."""
    i = 0 if abs(d[0] - d[1]) <= .04 * d[0] else 1
    if d[i] < .04 or abs(d[i] - d[i + 1]) > .04 * d[i]:
        return 0, 0
    q = q[:, i:i + 2] - (q[:, i:i + 2].max(0) + q[:, i:i + 2].min(0)) / 2
    r = np.hypot(q[:, 0], q[:, 1])
    outer = q[r > .95 * r.max()]
    a = np.sort(np.degrees(np.arctan2(outer[:, 1], outer[:, 0])))
    n = 1 + int((np.diff(a) > 2).sum()) - (a[0] + 360 - a[-1] <= 2)
    return round(float(d[i]) * 100, 1), n if n >= 5 and np.diff(np.concatenate([a, [a[0] + 360]])).max() < 80 else 0


def bevels(bm):
    """Width of the narrow faces that cut off an edge: long, and turned against both neighbours along their length."""
    out = []
    for f in bm.faces:
        if len(f.verts) != 4:
            continue
        a, b = (f.edges[0].calc_length() + f.edges[2].calc_length()) / 2, (f.edges[1].calc_length() + f.edges[3].calc_length()) / 2
        if min(a, b) <= 1e-5 or max(a, b) < 2.5 * min(a, b):
            continue
        long = (f.edges[0], f.edges[2]) if a > b else (f.edges[1], f.edges[3])
        near = [g for e in long for g in e.link_faces if g is not f]
        if len(near) == 2 and all(12 < math.degrees(f.normal.angle(g.normal, 0)) < 78 for g in near) and all(g.calc_area() > 1.5 * f.calc_area() for g in near):
            out.append(min(a, b))
    return out


def srgb(c):
    c = np.clip(np.asarray(c, float), 0, 1)
    return np.where(c <= .0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - .055)


CACHE = {}


def picture(m):
    """The colour texture of a material as rows of pixels, or None."""
    s = rb.shader(m) if m else None
    n = s.inputs["Base Color"].links[0].from_node if s and s.inputs["Base Color"].is_linked else None
    for _ in range(4):  # through mix nodes to the picture
        if n is None or n.type == "TEX_IMAGE":
            break
        n = next((i.links[0].from_node for i in n.inputs if i.is_linked), None)
    if n is None or n.type != "TEX_IMAGE" or not n.image or not n.image.size[0]:
        return None
    if n.image.name not in CACHE:
        w, h = n.image.size
        px = np.empty(w * h * 4, np.float32)
        n.image.pixels.foreach_get(px)
        CACHE[n.image.name] = px.reshape(h, w, 4)[..., :3]
    return CACHE[n.image.name]


def colours(ob, most=8, points=12000):
    """The colours that cover the most, with their share of the surface."""
    me = ob.data
    me.calc_loop_triangles()
    T = me.loop_triangles
    area = np.array([t.area for t in T])
    if not len(area) or area.sum() <= 0:
        return []
    r = np.random.default_rng(1)
    pick = r.choice(len(T), points, p=area / area.sum())
    a, b = r.random((2, points))
    over = a + b > 1
    a[over], b[over] = 1 - a[over], 1 - b[over]
    uv = me.uv_layers.active
    vc = me.color_attributes.active_color
    out = np.full((points, 3), .5)
    mats = [s.material for s in ob.material_slots]
    pics = [picture(m) for m in mats]
    for i, k in enumerate(pick):
        t = T[int(k)]
        w = (1 - a[i] - b[i], a[i], b[i])
        img = pics[t.material_index] if t.material_index < len(pics) else None
        if img is not None and uv:
            u = sum(np.array(uv.data[l].uv) * x for l, x in zip(t.loops, w)) % 1
            out[i] = img[min(img.shape[0] - 1, int(u[1] * img.shape[0])), min(img.shape[1] - 1, int(u[0] * img.shape[1]))]
        elif vc:
            at = t.loops if vc.domain == "CORNER" else t.vertices
            out[i] = srgb(sum(np.array(vc.data[l].color[:3]) * x for l, x in zip(at, w)))
        elif t.material_index < len(mats) and mats[t.material_index] and rb.shader(mats[t.material_index]):
            out[i] = srgb(rb.shader(mats[t.material_index]).inputs["Base Color"].default_value[:3])
    centre = out[r.choice(points, 1)]
    while len(centre) < most:  # start far apart from each other
        far = ((out[:, None] - centre[None]) ** 2).sum(2).min(1)
        if far.max() < .0008:
            break
        centre = np.vstack([centre, out[int(far.argmax())]])
    for _ in range(14):
        near = ((out[:, None] - centre[None]) ** 2).sum(2).argmin(1)
        centre = np.array([out[near == j].mean(0) if (near == j).any() else centre[j] for j in range(len(centre))])
    share = np.bincount(near, minlength=len(centre)) / points
    return ["#%02x%02x%02x %d%%" % (*np.round(centre[j] * 255).astype(int), round(100 * share[j])) for j in np.argsort(-share) if share[j] >= .01]


def model(f):
    CACHE.clear()  # the next model may call its picture the same
    rb.open_model(f)
    ob = bpy.context.object
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    lo, hi = rb.bounds([ob])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=max(hi - lo) * 1e-4)
    seen = colours(ob)
    pieces = [(*box(p), len(p)) for p in islands(bm)]
    pieces.sort(key=lambda p: -p[0][0] * p[0][1])
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.5), verts=bm.verts, edges=bm.edges)
    bm.normal_update()
    bev = bevels(bm)
    out = {"size_m": [round(x, 2) for x in hi - lo], "colours": seen, "pieces": len(pieces),
           "largest_pieces_cm": [" x ".join("%g" % round(x * 100, 1) for x in sorted(map(float, p[0]), reverse=True)) for p in pieces[:10]]}
    small = [p[0] for p in pieces if p[0][0] < .3 * max(hi - lo)]
    if len(small) >= 12:
        out["many_small_pieces_cm"] = {"how_many": len(small), **{n: spread([sorted(d, reverse=True)[i] for d in small]) for i, n in enumerate(("length", "width", "thickness"))}}
    if len(bev) >= 4:
        out["cut_edges_cm"] = {"how_many": len(bev), "width": spread(bev, digits=2)}
    round_ = [sides(d, q) for d, q, _ in pieces[:400]]
    round_ = sorted({r for r in round_ if r[1]}, reverse=True)[:8]
    if round_:
        out["round_pieces"] = ["%g cm across, %d sides" % r for r in round_]
    bm.free()
    return out


if __name__ == "__main__":
    job, done = json.load(open(sys.argv[-1], encoding="utf-8")), {}
    for k, f in job["models"].items():
        try:
            done[k] = model(f)
        except Exception as e:
            done[k] = {"failed": "%s: %s" % (type(e).__name__, str(e).strip().split("\n")[0][:200])}
    rb.say("MEASURED", models=done)
