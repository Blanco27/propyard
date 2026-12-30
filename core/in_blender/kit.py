"""Helpers for build scripts: import kit. Everything here survives the export and looks right on the page."""
import functools
import inspect
import math
import re

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

LINE = "propyard_line"
INK = "propyard_ink"  # "outer": around the outline, "inner": creases and cracks
LINES = "all"  # what the user wants: none, inner or all. Set before the script runs
PARTS = {}
ORIGINAL = ""  # the model the user had before, if the asset began as one. Set before the script runs
SHAPES = set()  # shapes of the kit this script made
PROBLEMS = []  # what a helper found wrong with the model


def part(name, use="", show=({},), picture="", call=""):
    """Marks a function of the project's kit: @kit.part("Wood", "boards and beams", show=[{}, {"tone": "dark"}]).

    The function returns a material, or makes objects and returns them. `show` lists the arguments for its picture.
    For helpers the project had before: `picture` is a photo that shows the material, then the function isn't run, and `call` says how to use it."""
    def wrap(fn):
        @functools.wraps(fn)
        def make(*args, **kw):
            before = set(bpy.data.materials)
            out = fn(*args, **kw)
            got = list(out) if isinstance(out, (list, tuple)) else [out]
            for m in [m for m in bpy.data.materials if m not in before] + [m for m in got if isinstance(m, bpy.types.Material)]:
                if not m.get("part"):  # a part inside a part keeps its own name
                    m["part"] = name
            if not any(isinstance(x, bpy.types.Material) for x in got):  # a shape: joined into other objects it can't be told apart later
                SHAPES.add(name)
            return out
        PARTS[name] = {"use": use, "call": call or "%s.%s%s" % (fn.__module__, fn.__name__, inspect.signature(fn)), "picture": picture, "show": list(show), "make": make}
        return make
    return wrap


def new(material, why):
    """A material the shared kit doesn't have. It joins the kit once the asset is approved."""
    material["new"] = why or "new"
    return material


def keep_place():
    """For pieces that join others, like walls on a grid: the model stays exactly where the script puts it, nothing is centred or set on the floor."""
    bpy.context.scene["keep_place"] = True


def original():
    """The model the user had before, in its loose pieces, the largest first: "Piece 1", "Piece 2" ... Delete, move, stretch or keep them.

    Everything stays exactly where it is in the user's file, because games place a model by that point. The painted picture stays, too."""
    if not ORIGINAL:
        raise ValueError("This asset didn't begin as a model of the user, there is nothing to open.")
    old = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=ORIGINAL)
    new, out = [o for o in bpy.data.objects if o not in old], []
    whole = [o for o in new if o.type == "MESH" and o.data.polygons]
    keep_place()
    if whole:
        bpy.context.scene["original_name"] = re.sub(r"\.\d+$", "", whole[0].name)
    for o in whole:
        at = o.matrix_world.copy()
        o.parent = None
        o.data.transform(at)
        o.matrix_world = Matrix()
        o["original"] = True
        for m in o.data.materials:
            if m:
                m["original"] = True
        out += _loose(o)
    for o in new:
        if o.type != "MESH" or not o.data.polygons:
            bpy.data.objects.remove(o)
    out.sort(key=lambda o: (-sum(len(f.vertices) - 2 for f in o.data.polygons), tuple(round(c, 4) for c in o.data.vertices[0].co)))
    for i, o in enumerate(out):
        o.name = o.data.name = "Piece %d" % (i + 1)
    return out


def _loose(o):
    """One object for each loose piece. Files cut a surface along the seams of its picture, so points at one place count as one."""
    up, at = list(range(len(o.data.vertices))), {}

    def top(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for v in o.data.vertices:
        up[top(v.index)] = top(at.setdefault(tuple(round(c, 5) for c in v.co), v.index))
    for e in o.data.edges:
        up[top(e.vertices[0])] = top(e.vertices[1])
    number = {}
    group = [number.setdefault(top(i), len(number)) for i in range(len(up))]
    mark = o.data.attributes.new("piece", "INT", "POINT")
    mark.data.foreach_set("value", group)

    def split(x, first, last):  # in halves, so that a house of a thousand pieces doesn't take minutes
        if first == last:
            x.data.attributes.remove(x.data.attributes["piece"])
            return [x]
        half, y = (first + last) // 2, x.copy()
        y.data = x.data.copy()
        bpy.context.scene.collection.objects.link(y)
        for ob, stays in ((x, lambda n: n <= half), (y, lambda n: n > half)):
            b = bmesh.new()
            b.from_mesh(ob.data)
            k = b.verts.layers.int["piece"]
            bmesh.ops.delete(b, geom=[v for v in b.verts if not stays(v[k])], context="VERTS")
            b.to_mesh(ob.data)
            b.free()
        return split(x, first, half) + split(y, half + 1, last)
    out = [x for x in split(o, 0, len(number) - 1) if x.data.polygons]
    for x in out:  # each piece only has the materials it shows
        at = [f.material_index for f in x.data.polygons]
        used = sorted(set(at))
        if len(x.data.materials) > len(used):
            mats = [x.data.materials[i] if i < len(x.data.materials) else None for i in used]
            x.data.materials.clear()
            for m in mats:
                x.data.materials.append(m)
            x.data.polygons.foreach_set("material_index", [used.index(i) for i in at])
    return out


def recolor(pieces, old, new, reach=.05):
    """Paints one colour of the original anew, only on these pieces: recolor(seat, "#7a2430", "#2b3f7a"). In its picture, or in materials of one plain colour.

    Light, shadow and wear stay, only what is close to `old` in hue changes. `reach` is how far the hue may be off (0 to .5).
    Give only the pieces the wish is about: red cloth and brown wood are neighbours in hue. In a picture greys have no hue and need new pieces, as a plain colour of a material they work."""
    import colorsys
    import numpy as np
    want, to = (colorsys.rgb_to_hsv(*(int(c.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))) for c in (old, new))
    spots = {}
    for o in pieces:
        uv = o.data.uv_layers.active or next(iter(o.data.uv_layers), None)
        if not uv:
            continue  # nothing of a picture is on it, plain colours come below
        o.data.calc_loop_triangles()
        for t in o.data.loop_triangles:
            m = o.data.materials[t.material_index] if o.data.materials else None
            n = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None
            src = n.inputs["Base Color"].links[0].from_node if n and n.inputs["Base Color"].is_linked else None
            while src and src.type != "TEX_IMAGE" and any(i.is_linked for i in src.inputs):
                src = next(i for i in src.inputs if i.is_linked).links[0].from_node
            if src and src.type == "TEX_IMAGE" and src.image:
                spots.setdefault(src.image, []).append([uv.data[l].uv[:] for l in t.loops])
    done = 0
    old_rgb = [int(old.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    fresh = {}
    for o in pieces:
        for i, m in enumerate(o.data.materials):
            n = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None
            if not n or n.inputs["Base Color"].is_linked:
                continue
            if m not in fresh:
                c = [12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055 for x in n.inputs["Base Color"].default_value[:3]]
                hue, sat, big = colorsys.rgb_to_hsv(*(min(1, max(0, x)) for x in c))
                same = want[1] > .15 and sat > .5 * want[1] and abs((hue - want[0] + .5) % 1 - .5) < reach or max(abs(x - y) for x, y in zip(c, old_rgb)) < .06
                fresh[m] = None
                if same:
                    fresh[m] = m.copy()  # other pieces keep the old one
                    x = colorsys.hsv_to_rgb(to[0], to[1], min(1, to[2] * (big / max(want[2], .05)) ** .8))
                    next(k for k in fresh[m].node_tree.nodes if k.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (*srgb("#%02x%02x%02x" % tuple(round(255 * v) for v in x)), 1)
            if fresh[m]:
                o.data.materials[i] = fresh[m]
                done += 1
    for img, tris in spots.items():
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        px, on = px.reshape(h, w, 4), np.zeros((h, w), bool)
        for a, b, c in np.array(tris) * (w, h):
            lo, hi = np.floor(np.min((a, b, c), 0)).astype(int) - 2, np.ceil(np.max((a, b, c), 0)).astype(int) + 2
            x, y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
            d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(d) < 1e-9 or x.size > w * h:
                continue
            u = ((x + .5 - a[0]) * (c[1] - a[1]) - (y + .5 - a[1]) * (c[0] - a[0])) / d
            v = ((b[0] - a[0]) * (y + .5 - a[1]) - (b[1] - a[1]) * (x + .5 - a[0])) / d
            edge = 2 * max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / abs(d)  # two pixels more, against seams
            ok = (u >= -edge) & (v >= -edge) & (u + v <= 1 + edge)
            on[y[ok] % h, x[ok] % w] = True
        rgb = px[..., :3][on]
        big, small = rgb.max(1), rgb.min(1)
        sat, r, g, b_ = (big - small) / np.maximum(big, 1e-6), rgb[:, 0], rgb[:, 1], rgb[:, 2]
        span = np.maximum(big - small, 1e-6)
        hue = np.where(big == r, (g - b_) / span % 6, np.where(big == g, (b_ - r) / span + 2, (r - g) / span + 4)) / 6
        off = np.abs((hue - want[0] + .5) % 1 - .5)
        k = np.clip((reach - off) / (.35 * reach), 0, 1) * np.clip((sat - .25 * want[1]) / (.25 * want[1] + 1e-6), 0, 1)
        s = np.clip(sat * to[1] / max(want[1], .05), 0, 1)
        v = np.clip(big * (to[2] / max(want[2], .05)) ** .8, 0, 1)
        i = to[0] * 6
        f, p, q, t = i % 1, v * (1 - s), v * (1 - s * (i % 1)), v * (1 - s * (1 - i % 1))
        r, g, b_ = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][int(i) % 6]
        px[..., :3][on] = rgb + k[:, None] * (np.stack([r, g, b_], 1) - rgb)
        img.pixels.foreach_set(px.ravel())
        img.update()
        img.pack()
        done += int((k > .5).sum())
    if not done:
        raise ValueError("Nothing on these pieces is close to %s. Take the colour from a photo of the original." % old)
    return done


def problem(text):
    """For helpers of your project that check the model themselves: what they find stands under problems, where nobody overlooks it."""
    PROBLEMS.append(str(text))


def level(o, n):
    """This object is the version for the distance number n (1, 2, ...), made by your own script. Without any, they are made for you."""
    o["level"] = n
    return o


def made_of(material, parts):
    """One material that holds several parts of the shared kit, for example after baking them into one picture."""
    material["part"] = "|".join(parts)
    return material


def srgb(c):
    """'#c98b4b' or (r, g, b) from 0 to 1, as Blender wants it."""
    if isinstance(c, str):
        c = [int(c.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)
    return tuple(c[:3])


def paint(name, color, rough=.8, metal=0, glow=0, alpha=1):
    """A plain material. glow lets it shine a little, alpha below 1 makes it see-through."""
    look = str((srgb(color), rough, metal, glow, alpha))
    m = bpy.data.materials.get(name)
    if m and m.get("look") == look:
        return m
    m = bpy.data.materials.new(name)  # same name, other look: Blender adds a number
    m["look"] = look
    m.use_nodes = True
    s = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    s.inputs["Base Color"].default_value = (*srgb(color), 1)
    s.inputs["Roughness"].default_value, s.inputs["Metallic"].default_value, s.inputs["Alpha"].default_value = rough, metal, alpha
    if glow:
        s.inputs["Emission Color"].default_value, s.inputs["Emission Strength"].default_value = (*srgb(color), 1), glow
    if alpha < 1:
        m.surface_render_method = "BLENDED"
    return m


def cel(name, light, dark, edge=.1, direction=(-.45, -.55, .7), spots=None, marks=None, rough=.9, glow=0):
    """Two flat tones with a hard edge, as in a comic: dark where the surface turns away from the light.
    spots: (color, scale, amount) adds hard-edged patches, for example moss or paint.
    marks: (color, (x, y, z), radius) puts a patch with a ragged edge at a certain place. Gets baked into one picture.
    glow lets everything shine in the light tone."""
    look = str((light, dark, edge, direction, spots, marks, rough, glow))
    m = bpy.data.materials.get(name)
    if m and m.get("cel") == look:
        return m
    m = paint(name if not m else name + " 2", light, rough, glow=glow)
    if m.get("cel"):
        m = m.copy()
        s = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for l in list(s.inputs["Base Color"].links):
            m.node_tree.links.remove(l)
    m["cel"] = look
    t = m.node_tree
    s = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    geo, dot = t.nodes.new("ShaderNodeNewGeometry"), t.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = Vector(direction).normalized()
    t.links.new(geo.outputs["Normal"], dot.inputs[0])

    def step(value, a, b, at):
        gt, mix = t.nodes.new("ShaderNodeMath"), t.nodes.new("ShaderNodeMix")
        gt.operation, mix.data_type = "GREATER_THAN", "RGBA"
        gt.inputs[1].default_value = at
        t.links.new(value, gt.inputs[0])
        t.links.new(gt.outputs[0], mix.inputs[0])
        for sock, v in ((mix.inputs[6], a), (mix.inputs[7], b)):
            if isinstance(v, bpy.types.NodeSocket):
                t.links.new(v, sock)
            else:
                sock.default_value = (*srgb(v), 1)
        return mix.outputs[2]
    out = step(dot.outputs["Value"], dark, light, edge)
    for color, scale, amount in spots or ():
        pos, noise = t.nodes.new("ShaderNodeNewGeometry"), t.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        t.links.new(pos.outputs["Position"], noise.inputs["Vector"])
        out = step(noise.outputs[0], out, color, 1 - amount)
    for color, at, radius in marks or ():
        pos, noise = t.nodes.new("ShaderNodeNewGeometry"), t.nodes.new("ShaderNodeTexNoise")
        far, rag, add = t.nodes.new("ShaderNodeVectorMath"), t.nodes.new("ShaderNodeMath"), t.nodes.new("ShaderNodeMath")
        far.operation, rag.operation, add.operation = "DISTANCE", "MULTIPLY_ADD", "ADD"
        far.inputs[1].default_value = at
        noise.inputs["Scale"].default_value = 2.2 / radius
        rag.inputs[1].default_value, rag.inputs[2].default_value = radius * 1.6, -radius * .8
        t.links.new(pos.outputs["Position"], far.inputs[0])
        t.links.new(pos.outputs["Position"], noise.inputs["Vector"])
        t.links.new(noise.outputs[0], rag.inputs[0])
        t.links.new(far.outputs["Value"], add.inputs[0])
        t.links.new(rag.outputs[0], add.inputs[1])
        out = step(add.outputs[0], color, out, radius)
    t.links.new(out, s.inputs["Base Color"])
    return m


def mesh(name, verts, faces, mat=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if mat:
        me.materials.append(mat)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    return o


def lathe(name, profile, mat=None, sides=32, smooth=True):
    """Turns a profile [(radius, z), ...] from bottom to top around the z axis. Closed at the ends."""
    n, V, F = sides, [], []
    for r, z in profile:
        V += [(math.cos(2 * math.pi * i / n) * max(r, 1e-4), math.sin(2 * math.pi * i / n) * max(r, 1e-4), z) for i in range(n)]
    for j in range(len(profile) - 1):
        F += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
    F += [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))]
    return mesh(name, V, F, mat, smooth)


def ring(name, P, radii, mat, sides, smooth):
    n, V = len(P), []
    middle = sum(P, Vector()) / n
    for i, p in enumerate(P):
        d = (P[(i + 1) % n] - P[i - 1]).normalized()
        a = (p - middle - d * (p - middle).dot(d)).normalized()
        b, r = d.cross(a), radii[i] if hasattr(radii, "__len__") else radii
        V += [p + (a * math.cos(2 * math.pi * k / sides) + b * math.sin(2 * math.pi * k / sides)) * max(r, 5e-4) for k in range(sides)]
    F = [(j * sides + i, j * sides + (i + 1) % sides, (j + 1) % n * sides + (i + 1) % sides, (j + 1) % n * sides + i) for j in range(n) for i in range(sides)]
    o = mesh(name, V, F, mat, smooth)
    fix(o)
    return o


def limb(name, points, radii, mat=None, sides=12, smooth=True, flat=1, blunt=False, close=False):
    """A tapering tube through points, for arms, tails, horns, branches. radii: one per point, or a single number. flat below 1 squeezes it sideways.
    blunt: rounded ends instead of flat ones, for horns, claws, spikes, tails. close: the last point joins the first, for rings, rims of eyes, hoops, handles."""
    if close:
        return ring(name, [Vector(p) for p in points], radii, mat, sides, smooth)
    radii = list(radii) if hasattr(radii, "__len__") else [radii] * len(points)
    if blunt:
        P, R = [Vector(p) for p in points], radii
        a, b = (P[0] - P[1]).normalized(), (P[-1] - P[-2]).normalized()
        cap = [(math.sin(t), math.cos(t)) for t in (.45, .9, 1.3)]
        points = [P[0] + a * R[0] * s for s, c in cap[::-1]] + P + [P[-1] + b * R[-1] * s for s, c in cap]
        radii = [R[0] * c for s, c in cap[::-1]] + R + [R[-1] * c for s, c in cap]
    P = [Vector(p) for p in points]
    V, F, up = [], [], None
    for i, (p, r) in enumerate(zip(P, radii)):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        a = d.cross(up if up is not None else (Vector((0, 0, 1)) if abs(d.z) < .9 else Vector((0, 1, 0)))).normalized()
        b = a.cross(d).normalized()
        up = b
        V += [p + (a * math.cos(2 * math.pi * k / sides) * flat + b * math.sin(2 * math.pi * k / sides)) * max(r, 5e-4) for k in range(sides)]
    n = sides
    for j in range(len(P) - 1):
        F += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
    F += [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))]
    o = mesh(name, V, F, mat, smooth)
    fix(o)
    return o


def ball(name, at, radius, mat=None, stretch=(1, 1, 1), turn=(0, 0, 0), detail=24, smooth=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=detail, ring_count=detail // 2, radius=radius, location=at, rotation=turn, scale=stretch)
    o = bpy.context.object
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if mat:
        o.data.materials.append(mat)
    if smooth:
        bpy.ops.object.shade_smooth()
    return o


def fix(o):
    b = bmesh.new()
    b.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.to_mesh(o.data)
    b.free()


def fuse(name, parts, mat=None, voxel=.01, soften=6, tris=None):
    """Melts overlapping parts into one smooth body, as if modelled in clay. For animals, figures, rocks, roots.
    voxel: detail size in metres, soften: how far the seams flow into each other, tris: rough limit."""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)  # the voxel size counts in metres
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = name
    r = o.modifiers.new("Fuse", "REMESH")
    r.mode, r.voxel_size = "VOXEL", voxel
    if soften:
        s = o.modifiers.new("Soften", "SMOOTH")
        s.factor, s.iterations = .5, soften
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.object
    o.data.calc_loop_triangles()
    if tris and len(o.data.loop_triangles) > tris:
        o.modifiers.new("Less", "DECIMATE").ratio = tris / len(o.data.loop_triangles)
        bpy.ops.object.convert(target="MESH")
        o = bpy.context.object
    o.data.materials.clear()
    if mat:
        o.data.materials.append(mat)
    o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    return o


def tree(o):
    bpy.context.view_layer.update()
    d = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me, w = d.to_mesh(), o.matrix_world
    out = BVHTree.FromPolygons([w @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    d.to_mesh_clear()
    return out


def touch(o, point, along=None):
    """Where the surface of o is: (place, normal). Nearest to the point, or hit by a ray from it in the direction `along`."""
    r = tree(o).ray_cast(Vector(point), Vector(along).normalized()) if along else tree(o).find_nearest(Vector(point))
    if r[0] is None:
        raise ValueError("The ray from %s along %s misses %s." % (tuple(point), tuple(along), o.name))
    return r[0], r[1]


def draw(o, points, width, mat, along=None, name="Line", close=False, taper=True, sides=6, steps=6):
    """A line laid onto the surface of o, half sunk in: creases, cracks, edges of plates, seams. points only need to be near it.
    steps: pieces between two points. Short straight cracks need only 1 or 2, with sides=4."""
    P = [Vector(p) for p in points] + ([Vector(points[0])] if close else [])
    fine = [a.lerp(b, k / steps) for a, b in zip(P, P[1:]) for k in range(steps)] + [P[-1]]
    t, on = tree(o), []
    for p in fine:
        r = t.ray_cast(p, Vector(along).normalized()) if along else t.find_nearest(p)
        if r[0] is not None:
            on.append(r[0])
    if len(on) < 2:
        raise ValueError("The line misses the surface of %s." % o.name)
    n = len(on) - 1
    out = limb(name, on, [width / 2 * (min(1, .35 + 3 * min(i, n - i) / n) if taper and not close else 1) for i in range(n + 1)], mat, sides)
    out[INK] = "inner"
    return out


def shell(o, by, mat, name, inside_out):
    """A copy of the surface, moved outwards by `by` metres. inside_out with a material that has use_backface_culling
    shows only its far wall: good for glow, liquid skins and lines. Doesn't count for size and checks."""
    d = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = bpy.data.meshes.new_from_object(d)
    b = bmesh.new()
    b.from_mesh(me)
    b.transform(o.matrix_world)
    bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.normal_update()
    for v, n in [(v, v.normal.copy() * min(2, v.calc_shell_factor())) for v in b.verts]:
        v.co += n * by
    if inside_out:
        bmesh.ops.reverse_faces(b, faces=b.faces)
    b.to_mesh(me)
    b.free()
    me.materials.clear()
    me.materials.append(mat)
    me.polygons.foreach_set("material_index", [0] * len(me.polygons))
    out = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(out)
    out[LINE] = True
    return out


def outline(objects, width=.004, color="#14161c"):
    """Dark comic lines around the shape. Call it last, when everything has its final form.
    Doubles the triangles, so leave out tiny parts."""
    m = paint("Outline", color, 1)
    m.use_backface_culling = True
    bpy.context.view_layer.update()
    out = [shell(o, width, m, o.name + " line", True) for o in (objects if isinstance(objects, (list, tuple)) else [objects])]
    for o in out:
        o[INK] = "outer"
    return out


def glass(o, color="#bfe6ee", alpha=.15, line=.004, line_color="#14161c"):
    """See-through glass with a comic line. The inside of the back wall gets the colour of the glass,
    otherwise the black of the line would show through. Without line: line=0.
    Has three times the triangles of the shape. More alpha greys what is behind the glass."""
    o.data.materials.clear()
    o.data.materials.append(paint("Glass " + str(color), color, .12, alpha=alpha))
    if not line:
        return []
    wall = paint("Glass wall " + str(color), color, .5)
    wall.use_backface_culling = True
    bpy.context.view_layer.update()
    return [shell(o, line * .3, wall, o.name + " wall", True), *outline(o, line, line_color)]
