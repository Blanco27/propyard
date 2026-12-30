"""Runs inside Blender: calls build(asset) from the agent's script and turns the result into one build.

The agent only makes the shape. Cleaning up, baking, checking, exporting and taking
photos is done here, the same way for every asset, so builds can be compared.
"""
import contextlib
import io
import json
import math
import os
import re
import runpy
import sys
import traceback

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "vendor", "blender_skills"))
sys.path.insert(0, HERE)  # scripts may import kit
sys.dont_write_bytecode = True
# Directions the camera looks from. Front of an asset is -Y in Blender.
VIEWS = [(0, -1, .12), (.75, -.75, .35), (1, 0, .12), (0, 1, .12), (-.75, .75, .35), (-1, 0, .12), (.001, -.02, 1), (.45, -.6, .2)]


def say(kind, **data):
    print("@@%s@@%s" % (kind, json.dumps(data, ensure_ascii=False)), flush=True)


class Wrong(Exception):
    """A mistake in the agent's script, in words that help."""


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def bounds(objects):
    pts = [o.matrix_world @ v.co for o in objects for v in o.data.vertices]
    if not pts:
        raise Wrong("The model has no vertices.")
    return Vector(map(min, zip(*pts))), Vector(map(max, zip(*pts)))


def only(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


LOST = []  # what the last opened file has besides its shape and colours


def beside():
    """Skeleton, animations, simpler versions and collision shapes: they are no part of the look, and a new version can't bring them back."""
    found = []
    if bpy.data.actions:
        found.append("animations")
    if any(o.type == "ARMATURE" for o in bpy.context.scene.objects):
        found.append("a skeleton")
    if any(o.type == "MESH" and o.data.shape_keys for o in bpy.context.scene.objects):
        found.append("shape keys")
    for what, name in (("simpler versions", r"_LOD[1-9]\d*(\.\d+)?$"), ("collision shapes", r"^(UCX|UBX|USP|UCP)_|-(conv)?col(only)?(\.\d+)?$")):
        some = [o for o in meshes() if re.search(name, o.name, re.I)]
        if some and len(some) < len(meshes()):
            found.append(what)
            for o in some:
                bpy.data.objects.remove(o)
    if len(meshes()) > 1:
        found.append("%d separate objects" % len(meshes()))
    return found


def flatten():
    """Modifiers, curves and text become plain meshes, everything that isn't a shape goes."""
    scene = bpy.context.scene
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(scene.objects):
        if o.hide_render or o.type in ("CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER"):
            bpy.data.objects.remove(o)
    for o in scene.objects:
        o.hide_set(False)
        o.hide_viewport = o.hide_select = False
    shapes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "SURFACE", "FONT", "META")]
    if not shapes:
        raise Wrong("build() left no objects in the scene.")
    only(shapes)
    bpy.ops.object.duplicates_make_real()
    shapes = [o for o in bpy.context.scene.objects if o.type in ("MESH", "CURVE", "SURFACE", "FONT", "META")]
    only(shapes)
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.convert(target="MESH")
    for o in meshes():
        world = o.matrix_world.copy()
        o.parent = None
        o.animation_data_clear()  # FBX files often animate the place, that would turn the model back later
        o.constraints.clear()
        o.data.transform(world)
        if world.determinant() < 0:
            o.data.flip_normals()
        o.matrix_world = Matrix()
    for o in list(scene.objects):
        if o.type != "MESH" or not o.data.polygons:
            bpy.data.objects.remove(o)
    if not meshes():
        raise Wrong("The model has no faces.")


def shader(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat and mat.node_tree else None


def named(objects):
    """Materials with their colour, the ones that cover the most first."""
    area = {}
    for o in objects:
        for p in o.data.polygons:
            m = o.data.materials[p.material_index] if o.data.materials else None
            if m:
                area[m] = area.get(m, 0) + p.area
    out = []
    for m in sorted(area, key=area.get, reverse=True):
        s, tint = shader(m), ""
        if s and not s.inputs["Base Color"].is_linked:
            tint = " #" + "".join("%02x" % round(255 * max(0, min(1, 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055))) for c in s.inputs["Base Color"].default_value[:3])
        if s:
            tint += " rough %.2g" % s.inputs["Roughness"].default_value + (" metal %.2g" % s.inputs["Metallic"].default_value if s.inputs["Metallic"].default_value > .01 else "")
        out.append(re.sub(r"\.\d+$", "", m.name) + tint)
    return list(dict.fromkeys(out))[:24]


def origin(objects):
    """Where the materials come from: parts of the shared kit, marked as new, or simply made up."""
    parts, new, own = {}, {}, {}
    for o in objects:
        for i in {f.material_index for f in o.data.polygons}:
            m = o.data.materials[i] if i < len(o.data.materials) else None
            if m and not m.get("original"):  # the user's own paint needs no kit
                name = re.sub(r"\.\d+$", "", m.name)
                parts.update(dict.fromkeys(filter(None, (m.get("part") or "").split("|")), ""))
                if m.get("new") or not m.get("part"):
                    (new if m.get("new") else own)[name] = m.get("new") or ""
    return {"parts": sorted(parts), "new": new, "own": sorted(own)}


def exportable(sock):
    """glTF keeps plain values, image textures and vertex colours. Everything else is lost."""
    if not sock.is_linked:
        return True
    n = sock.links[0].from_node
    return n.type in ("TEX_IMAGE", "VERTEX_COLOR") and not (n.type == "TEX_IMAGE" and n.projection != "FLAT")


def bake_colors(objects, folder, size=2048):
    """Patterns made with nodes are baked into one picture, otherwise they would be missing in the page and the game."""
    mats = {m for o in objects for m in o.data.materials if m}
    if all(shader(m) is None or exportable(shader(m).inputs["Base Color"]) for m in mats):
        return False
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    img = bpy.data.images.new("Color", size, size)
    only(objects)
    for o in objects:
        if not o.data.materials:
            o.data.materials.append(bpy.data.materials.new("Plain"))
        uv = o.data.uv_layers.new(name="Baked")
        o.data.uv_layers.active = uv
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    # gaps as a share of the picture: with the usual method they got so narrow that dark and light parts bled into each other
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), margin_method="FRACTION", island_margin=.004, correct_aspect=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    back = []
    for m in {m for o in objects for m in o.data.materials if m}:
        m.use_nodes = True
        t, s = m.node_tree, shader(m)
        out = next((n for n in t.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or t.nodes.new("ShaderNodeOutputMaterial")
        em, tex = t.nodes.new("ShaderNodeEmission"), t.nodes.new("ShaderNodeTexImage")
        if s:
            src = s.inputs["Base Color"]
            if src.is_linked:
                t.links.new(src.links[0].from_socket, em.inputs[0])
            else:
                em.inputs[0].default_value = src.default_value
        t.links.new(em.outputs[0], out.inputs["Surface"])
        tex.image = img
        t.nodes.active = tex
        back.append((t, s, out, em, tex))
    bpy.ops.object.bake(type="EMIT", margin=8, use_clear=True)
    path = os.path.join(folder, "color.png")
    img.filepath_raw, img.file_format = path, "PNG"
    img.save()
    img.pack()
    os.remove(path)
    for t, s, out, em, tex in back:
        if s:
            uv = t.nodes.new("ShaderNodeUVMap")
            uv.uv_map = "Baked"
            t.links.new(uv.outputs[0], tex.inputs[0])
            t.links.new(tex.outputs[0], s.inputs["Base Color"])
            t.links.new(s.outputs[0], out.inputs["Surface"])
            for name in ("Roughness", "Metallic"):
                if not exportable(s.inputs[name]):
                    t.links.remove(s.inputs[name].links[0])
            t.nodes.remove(em)
    for o in objects:  # the baked map has to come first, viewers use the first one
        for layer in [l.name for l in o.data.uv_layers if l.name != "Baked"]:
            used = any(n.type == "UVMAP" and n.uv_map == layer for m in o.data.materials if m and m.node_tree for n in m.node_tree.nodes)
            if not used:
                o.data.uv_layers.remove(o.data.uv_layers[layer])
    return True


def summed(objects, warnings, most=8):
    """Hints worth reading: without the ones that don't matter here, equal ones counted instead of repeated."""
    plain = {o.name for o in objects if not any(n.type == "TEX_IMAGE" for m in o.data.materials if m and m.node_tree for n in m.node_tree.nodes)}
    groups = {}
    for w in warnings:
        name, _, text = w.partition(": ")
        if "no UV map" in text and name in plain:
            continue
        groups.setdefault(re.sub(r"\(.*?\)|\[.*?\]|[\d.]+", "#", text or w), []).append(w)
    out = [g[0] + (" (and %d more like this)" % (len(g) - 1) if len(g) > 1 else "") for g in groups.values()]
    return out[:most] + (["%d other kinds of hints were left out." % (len(out) - most)] if len(out) > most else [])


def standing(objects):
    """Hints when the model doesn't really stand: its main part hovers, or a small tip below holds up the rest."""
    from mathutils.bvhtree import BVHTree
    parts = []
    for o in objects:
        v = [o.matrix_world @ x.co for x in o.data.vertices]
        if v and o.data.polygons:
            parts.append((v, BVHTree.FromPolygons(v, [tuple(f.vertices) for f in o.data.polygons]), *bounds([o]), [tuple(e.vertices) for e in o.data.edges]))
    if not parts:
        return []
    group = list(range(len(parts)))  # parts that touch belong together
    for i, a in enumerate(parts):
        for j in range(i):
            b = parts[j]
            if group[i] != group[j] and all(a[2][k] <= b[3][k] and b[2][k] <= a[3][k] for k in range(3)) and a[1].overlap(b[1]):
                old, new = group[i], group[j]
                group = [new if g == old else g for g in group]

    def size(g):
        mine = [p for p, h in zip(parts, group) if h == g]
        return math.prod(max(p[3][k] for p in mine) - min(p[2][k] for p in mine) + 1e-4 for k in range(3))
    top = max(set(group), key=size)
    main = [p for p, g in zip(parts, group) if g == top]
    floor, foot = min(p[2].z for p in parts), min(p[2].z for p in main)
    high = max(p[3].z for p in main) - foot
    if foot - floor > max(.004, .003 * high):
        return ["The main part hovers %.0f mm above the lowest point of the model, something smaller reaches further down. Does it stand on the floor?" % ((foot - floor) * 1000)]

    def spread(z):
        """How far apart the main part's outline is at this height."""
        at = [a + (b - a) * ((z - a.z) / (b.z - a.z)) for v, _, lo, hi, edges in main if lo.z <= z <= hi.z for a, b in ((v[i], v[j]) for i, j in edges) if (a.z - z) * (b.z - z) < 0]
        return max((max(p[k] for p in at) - min(p[k] for p in at) for k in (0, 1)), default=0)
    low, above = spread(foot + .002 * high), spread(foot + .03 * high)
    if low < .3 * above:
        return ["Only a small tip touches the floor, %.0f cm wide, just above it the model is %.0f cm wide. Does it hover on one point?" % (low * 100, above * 100)]
    return []


def check(objects, want, tris, own=()):
    """Problems the agent has to look at: size, open or loose parts, normals, materials."""
    lo, hi = bounds(objects)
    size, out, hints = [round(x, 3) for x in hi - lo], [], []
    for name, have, should in zip(("width", "depth", "height"), size, want):
        if abs(have - should) > max(.05 * should, .02):
            out.append("The %s is %.2f m instead of %.2f m." % (name, have, should))
    if own:  # a change may well change the size, and flaws of the user's own model aren't the agent's
        hints, out = [re.sub(r"is (.+?) instead of (.+?)\.$", r"was \2 before, now it is \1. Is that what the user asked for?", x) for x in out], []
        objects = [o for o in objects if o not in own]
        if not objects:
            return size, out, hints
    if any(m is None for o in objects for m in (list(o.data.materials) or [None])):
        out.append("Some faces have no material.")
    try:
        import qa_check
        r = qa_check.run(objects=[o.name for o in objects], profile="render")
        box = {o.name: bounds([o]) for o in objects}
        big = max(hi - lo)
        tri = {o.name: sum(p.area for p in o.data.polygons) / max(1, sum(len(p.vertices) - 2 for p in o.data.polygons)) for o in objects}
        for e in r["errors"]:
            z = re.match(r"z-fighting: (.+) \((\d+) ", e)
            if z and int(z[2]) * min(tri.get(n, 1) for n in z[1].split("<->")) < (.012 * big) ** 2:
                hints.append(e + ", only a speck")  # a scale that brushes the body, nobody can see that
                continue
            m = re.match(r"floating/detached part in (.+?) \(", e)
            a = box.get(m[1]) if m else None
            # something inside another part, like the liquid in a bottle, doesn't float
            held = a and any(all(b[0][i] <= a[0][i] and a[1][i] <= b[1][i] for i in range(3)) for n, b in box.items() if n != m[1])
            if m and not held:
                at = re.search(r"\(([-\d.e]+), ([-\d.e]+), ([-\d.e]+)\)", e) or re.search(r"\[([-\d.e]+), ([-\d.e]+), ([-\d.e]+)\]", e)
                e += nearest_gap(objects, m[1], Vector(map(float, at.groups()))) if at else ""
            (hints if held else out).append(e)
        before = hints if own else []
        hints = summed(objects, ([] if own else hints) + [w for w in r["warnings"] if "ground plane" not in w])  # lines may reach below the floor
        hints = before + ([] if own else standing(objects)) + hints
    except Exception as e:  # the check must never cost a finished model
        hints.append("The mesh check itself failed: %s" % e)
    return size, out, hints


def engine(scene):
    for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = e
            return
        except TypeError:
            continue


def studio(objects, folder):
    """Even light, a grey floor and a camera. Returns the function that takes a picture, and the floor."""
    scene = bpy.context.scene
    engine(scene)
    scene.eevee.taa_render_samples = 32
    scene.view_settings.view_transform = "Standard"
    lo, hi = bounds(objects)
    c, r = (lo + hi) / 2, max((hi - lo).length / 2, .001)
    w = bpy.data.worlds.new("Studio")
    scene.world = w
    w.use_nodes = True
    t = w.node_tree
    t.nodes.clear()
    light, seen, mix, ray, out = (t.nodes.new("ShaderNode" + k) for k in ("Background", "Background", "MixShader", "LightPath", "OutputWorld"))
    light.inputs[0].default_value, light.inputs[1].default_value = (.55, .57, .6, 1), .75
    seen.inputs[0].default_value = (.49, .53, .59, 1)
    t.links.new(ray.outputs["Is Camera Ray"], mix.inputs[0])
    t.links.new(light.outputs[0], mix.inputs[1])
    t.links.new(seen.outputs[0], mix.inputs[2])
    t.links.new(mix.outputs[0], out.inputs[0])
    ground = 0 if 0 < lo.z < hi.z - lo.z else lo.z  # things that hover keep their distance to the floor
    bpy.ops.mesh.primitive_plane_add(size=r * 80, location=(c.x, c.y, ground - r * .001))
    floor = bpy.context.object
    m = bpy.data.materials.new("Floor")
    m.use_nodes = True
    shader(m).inputs["Base Color"].default_value, shader(m).inputs["Roughness"].default_value = (.5, .52, .55, 1), 1
    floor.data.materials.append(m)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.rotation_euler = 2.6, .12, (math.radians(48), 0, math.radians(35))
    lens = bpy.data.cameras.new("Camera")
    lens.angle, lens.clip_start, lens.clip_end = math.radians(30), r * .01, r * 200
    cam = bpy.data.objects.new("Camera", lens)
    for o in (sun, cam):
        scene.collection.objects.link(o)
    scene.camera = cam
    scene.render.image_settings.file_format, scene.render.image_settings.quality = "WEBP", 88

    half = c - lo
    corners = [Vector((x * half.x, y * half.y, z * half.z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]

    def shoot(name, view, wide, high, fill, near=1, lift=0):
        """fill: share of the picture the model may take up. lift: aim higher, as a share of the height."""
        d = Vector(view).normalized()
        turn = (-d).to_track_quat("-Z", "Y")
        side, up = turn @ Vector((1, 0, 0)), turn @ Vector((0, 1, 0))
        t = math.tan(lens.angle / 2) * fill
        tx, ty = t * min(1, wide / high), t * min(1, high / wide)
        cam.location = c + Vector((0, 0, lift * 2 * half.z)) + d * near * max(p.dot(d) + max(abs(p.dot(side)) / tx, abs(p.dot(up)) / ty) for p in corners)
        cam.rotation_euler = turn.to_euler()
        scene.render.resolution_x, scene.render.resolution_y, scene.render.filepath = wide, high, os.path.join(folder, name)
        bpy.ops.render.render(write_still=True)
    shoot.floor = floor
    return shoot, floor


def nearest_gap(objects, name, center):
    """How far a floating part is from the rest, and towards what."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    ob = next((o for o in objects if o.name == name), None)
    if not ob:
        return ""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    seen, isle, best = set(), None, None
    for v in bm.verts:
        if v.index in seen:
            continue
        todo, group = [v], []
        seen.add(v.index)
        while todo:
            x = todo.pop()
            group.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    todo.append(y)
        d = (sum((x.co for x in group), Vector()) / len(group) - center).length
        if best is None or d < best:
            best, isle = d, {x.index for x in group}
    mine = [v.co.copy() for v in bm.verts if v.index in isle]
    bm.free()
    verts, faces, owner = [], [], []
    for o in objects:
        base = len(verts)
        verts += [v.co for v in o.data.vertices]
        for f in o.data.polygons:
            if o is not ob or f.vertices[0] not in isle:
                faces.append([base + k for k in f.vertices])
                owner.append(o.name)
    if not mine or not faces:
        return ""
    tree = BVHTree.FromPolygons(verts, faces)
    p, (co, _, i, d) = min(((p, tree.find_nearest(p)) for p in mine[::max(1, len(mine) // 300)]), key=lambda x: x[1][3])
    way = (co - p) / d if d else Vector()
    return ", about %.1f mm from %s, direction x %.1f y %.1f z %.1f" % (d * 1000, owner[i] if owner[i] != name else "the next part of it", *way)


def from_to(objects, folder, views, w, h, floor=None):
    """Pictures from chosen places: [[eye x, y, z], [target x, y, z]], in metres."""
    import compare
    scene, out = bpy.context.scene, []
    for eye, at in views:
        eye, at = Vector(eye), Vector(at)
        if floor:  # from below you want to see the model
            floor.hide_render = eye.z < floor.location.z
        scene.camera.location = eye
        scene.camera.rotation_euler = (at - eye).to_track_quat("-Z", "Y").to_euler()
        scene.camera.data.clip_start = .005
        scene.render.resolution_x, scene.render.resolution_y, scene.render.filepath = w, h, os.path.join(folder, "look.webp")
        bpy.ops.render.render(write_still=True)
        out.append(compare.cell(scene.render.filepath, w, h))
    if floor:
        floor.hide_render = False
    return out


def look(objects, folder, pairs, views=()):
    """Quick pictures of a try: front, right side and close, next to the template where there is one."""
    import compare
    shoot, floor = studio(objects, folder)
    bpy.context.scene.eevee.taa_render_samples = 8
    w, h, cells, seen = 700, 560, [], []
    for q in pairs[:3]:
        seen.append(q["view"])
        shoot("look.webp", VIEWS[q["view"]], w, h, .96)
        cells += [compare.cell(q["image"], w, h, q.get("box"), mirror=q.get("mirror")), compare.cell(os.path.join(folder, "look.webp"), w, h)]
    if (hi := bounds(objects)[1]).z > max(hi.x * 2, hi.y * 2) * .8:  # tall things often have their face or main detail at the top
        shoot("look.webp", VIEWS[7], w, h, .96, .42, .27)
        cells.append(compare.cell(os.path.join(folder, "look.webp"), w, h))
    cells += from_to(objects, folder, views, w, h, floor)
    for v in [v for v in (0, 2, 7, 3) if v not in seen][:2 if pairs else 4]:
        shoot("look.webp", VIEWS[v], w, h, .96)
        cells.append(compare.cell(os.path.join(folder, "look.webp"), w, h))
    compare.save(compare.grid(cells, 2), os.path.join(folder, "look.png"))


def open_model(path):
    """Opens any model and makes it one object, the active one."""
    f, ext = path, os.path.splitext(path)[1].lower()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=f)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=f)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=f)
    else:
        with bpy.data.libraries.load(f, link=False) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            if o and o.type in ("MESH", "CURVE", "SURFACE", "FONT", "EMPTY"):
                bpy.context.scene.collection.objects.link(o)
    LOST[:] = beside()
    flatten()
    only(meshes())
    bpy.ops.object.join()


def thumb(shoot, view=(.5, -.78, .4)):
    """Small cut-out for the lists."""
    scene = bpy.context.scene
    shoot.floor.hide_render = scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    shoot("thumb.webp", view, 320, 240, .9)
    shoot.floor.hide_render = scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"


def ink_of(o):
    """Is this part a comic line? outer, inner or nothing."""
    if o.get("propyard_ink") == "outer" or o.get("propyard_line") and re.search(r"\bline(\.\d+)?$", o.name):
        return "outer"
    if o.get("propyard_ink") != "inner" and not re.search(r"\bline\b", o.name) and not all(re.match(r"ink\b", m.name, re.I) for m in o.data.materials if m):  # scripts may draw with helpers of their own
        return ""
    dark = [shader(m) for m in o.data.materials if m]  # drawn highlights and coloured seams stay
    return "inner" if dark and all(s and not s.inputs["Base Color"].is_linked and max(s.inputs["Base Color"].default_value[:3]) < .06 for s in dark) else ""


def unwanted_lines(want):
    gone = {"none": ("outer", "inner"), "inner": ("outer",)}.get(want, ())
    for o in meshes():
        if ink_of(o) in gone and gone:
            bpy.data.objects.remove(o)


def joined(parts, name):
    only(parts)
    if len(parts) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    return o


def levels(whole, made, shares, folder, name):
    """Simpler versions for the distance: the script's own ones, otherwise fewer triangles of the same model. Lines stay a part of their own."""
    out = []
    for i, k in enumerate(shares, 1):
        own = [o for o in made if o["level"] == i]
        if own:
            now = [joined(own, "%s_LOD%d" % (name, i))]
        else:
            now = []
            for w in whole:
                o = w.copy()
                o.data = w.data.copy()
                bpy.context.scene.collection.objects.link(o)
                only([o])
                m = o.modifiers.new("Simpler", "DECIMATE")
                m.ratio, m.use_collapse_triangulate = k, True
                bpy.ops.object.modifier_apply(modifier=m.name)
                o.name = o.data.name = "%s_LOD%d%s" % (name, i, "_lines" if w is not whole[0] else "")
                now.append(o)
        only(now)
        bpy.ops.export_scene.gltf(filepath=os.path.join(folder, "model-%d.glb" % i), export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
        for o in now:
            o.hide_render = True
        out.append(now)
    return out


def level_sheet(shoot, whole, simple, folder):
    """All versions below each other: near, and as small as they appear in the distance."""
    import compare
    cells = []
    for now in [whole, *simple]:
        for x in [o for l in (whole, *simple) for o in l]:
            x.hide_render = x not in now
        for v in (1, 4):
            shoot("level.webp", VIEWS[v], 640, 480, .9)
            cells.append(compare.cell(os.path.join(folder, "level.webp"), 640, 480))
        shoot("level.webp", VIEWS[1], 640, 480, .9, 5)
        cells.append(compare.cell(os.path.join(folder, "level.webp"), 640, 480))
    for x in [o for l in (whole, *simple) for o in l]:
        x.hide_render = x not in whole
    os.remove(os.path.join(folder, "level.webp"))
    compare.save(compare.grid(cells, 3), os.path.join(folder, "levels.png"))


def photos(objects, folder, width, height, simple=()):
    """Eight views for the user, and a sheet for Claude."""
    shoot, floor = studio(objects, folder)
    if simple:
        level_sheet(shoot, objects, simple, folder)
    thumb(shoot)
    for i, v in enumerate(VIEWS):
        shoot("photo-%d.webp" % i, v, width, height, .64, .55 if i == 7 else 1)
    floor.hide_render = True
    shoot("below.webp", (.5, -.78, -.6), 1280, 720, .64)
    sheet(folder)
    return len(VIEWS)


def sheet(folder, w=640, h=360):
    """All eight photos and a look from below on one picture, closer than the photos. That is what Claude looks at first."""
    import numpy as np
    page = np.ones((h * 3, w * 3, 4), dtype=np.float32)
    for i, name in enumerate(["photo-%d.webp" % k for k in range(8)] + ["below.webp"]):
        img = bpy.data.images.load(os.path.join(folder, name))
        k = 1 if i == 7 else 1.33
        W, H = round(w * k), round(h * k)
        img.scale(W, H)
        px = np.empty(W * H * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        x0, y0, y, x = (W - w) // 2, (H - h) // 2, (2 - i // 3) * h, i % 3 * w
        page[y:y + h, x:x + w] = px.reshape(H, W, 4)[y0:y0 + h, x0:x0 + w]
        bpy.data.images.remove(img)
    os.remove(os.path.join(folder, "below.webp"))
    out = bpy.data.images.new("Sheet", w * 3, h * 3)
    out.pixels.foreach_set(page.ravel())
    out.filepath_raw, out.file_format = os.path.join(folder, "sheet.png"), "PNG"
    out.save()


def main(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    folder, asset = job["out"], job["asset"]
    sys.path += [d for d in job.get("kit") or [] if d not in sys.path]  # last, so nothing in there hides our own modules
    import kit
    kit.LINES, kit.ORIGINAL = job.get("lines") or "all", job.get("original") or ""
    try:
        script = runpy.run_path(job["script"])
    except SyntaxError as e:
        raise Wrong("Line %s of the script isn't valid Python: %s" % (e.lineno, e.msg))
    if not callable(script.get("build")):
        raise Wrong("The script has no function build(asset).")
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):  # what helpers report, for the agent
            script["build"](dict(asset))
    except Exception:
        print(said.getvalue()[-4000:])
        raise
    said = re.sub(r"(?m)^.*\bINFO: .*\n?", "", said.getvalue()).strip()  # what Blender's importers chat
    said = {"printed": ("(the beginning is left out) ..." if len(said) > 3000 else "") + said[-3000:]} if said else {}
    fixed = bool(bpy.context.scene.get("keep_place"))
    bpy.context.view_layer.update()
    flatten()
    unwanted_lines(kit.LINES)
    made = [o for o in meshes() if o.get("level")] if job.get("far") else []
    unused = [o for o in meshes() if o.get("level") and o not in made]
    lost = sorted({o["level"] for o in unused} - {o["level"] for o in made})
    for o in unused:
        bpy.data.objects.remove(o)
    parts = [o for o in meshes() if o not in made]
    if not parts:
        raise Wrong("There are only simpler versions, the model itself is missing.")
    lo, hi = bounds(parts)
    if fixed:
        lo, hi = Vector((0, 0, 0)), Vector((0, 0, 0))
    for o in parts + made:  # stands on the floor, centred
        o.data.transform(Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)))
    tris = sum(len(p.vertices) - 2 for o in parts for p in o.data.polygons)
    drawn = [o for o in parts if o.get("propyard_line")]  # comic lines are no part of the shape
    solid = [o for o in parts if o not in drawn] or parts
    lines = sum(len(p.vertices) - 2 for o in parts if o not in solid for p in o.data.polygons)
    own = [o for o in solid if o.get("original")]
    size, problems, hints = check(solid, asset["size"], tris, own)
    problems += kit.PROBLEMS
    if lost:
        hints.insert(0, "The script made %d simpler version%s for the distance, but this asset gets none, so %s left out. The user can switch them on in the settings." % (len(lost), "s" * (len(lost) > 1), "they are" if len(lost) > 1 else "it is"))
    paint = [o for o in solid if o not in own]  # the user's picture stays as it is
    a, b = bounds(parts)
    place = {"at": [round((a.x + b.x) / 2, 4), round((a.y + b.y) / 2, 4), round(a.z, 4)]} if fixed else {}
    label = bpy.context.scene.get("original_name") or asset["id"]
    source = origin(solid)
    source["parts"] = sorted({*source["parts"], *kit.SHAPES})
    heavy = {}
    for o in parts:  # "Bubble.003" and "Bubble 4" count together
        n = re.sub(r"[\s._-]*\d+", "", o.name) or o.name
        heavy[n] = heavy.get(n, 0) + sum(len(p.vertices) - 2 for p in o.data.polygons)
    source["heaviest"] = dict(sorted(heavy.items(), key=lambda x: -x[1])[:8])
    middle = Matrix.Translation(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    if job.get("try"):
        baked = {}
        if job.get("baked"):
            for o in solid:
                o.data.transform(middle)
            baked = {"baked": bool(paint) and bake_colors(paint, folder, job.get("texture") or 2048)}
            for o in solid:
                o.data.transform(middle.inverted())
        say("BUILD", tris=tris, lines=lines, size=size, problems=problems, hints=hints, **said, **source, **baked)
        try:
            look(parts, folder, job.get("pairs") or [], job.get("views") or [])
        except Exception as e:  # the numbers are worth having without the picture
            say("NOTE", no_picture="%s: %s" % (type(e).__name__, e))
        return
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(folder, "model.blend"), compress=True)
    for o in solid:  # patterns that depend on the position are painted where the script put them
        o.data.transform(middle)
    baked = bool(paint) and bake_colors(paint, folder, job.get("texture") or 2048)
    if own and baked:  # joined objects need one name for the picture's place, otherwise one of the two gets lost
        for o in own:
            if o.data.uv_layers:
                (next((l for l in o.data.uv_layers if l.active_render), None) or o.data.uv_layers[0]).name = "Baked"
    for o in solid:
        o.data.transform(middle.inverted())
    around = [o for o in parts if ink_of(o) == "outer"]  # a part of its own, so it can be hidden or deleted
    whole = [joined([o for o in parts if o not in around] or parts, label)]
    if around and len(around) < len(parts):
        whole.append(joined(around, label + "_lines"))
        source["outline"] = sum(len(p.vertices) - 2 for p in whole[1].data.polygons)
    only(whole)
    bpy.ops.export_scene.gltf(filepath=os.path.join(folder, "model.glb"), export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
    names = named(whole)
    simple = levels(whole, made, job.get("far") or [], folder, asset["id"])
    far = [sum(len(p.vertices) - 2 for o in l for p in o.data.polygons) for l in simple]
    say("BUILD", tris=tris, lines=lines, size=size, materials=names, problems=problems, hints=hints, baked=baked, far=far, **said, **source, **place)
    say("PHOTOS", count=photos(whole, folder, *job["photo"], simple))


if __name__ == "__main__":
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
        JOB = json.load(f)
    try:
        main(JOB)
    except Wrong as e:
        say("WRONG", text=str(e), log="")
        sys.exit(1)
    except Exception as e:
        lines = traceback.format_exc().splitlines()
        mine = [l.strip() for l in lines if os.path.basename(JOB["script"]) in l]
        say("WRONG", text="%s: %s" % (type(e).__name__, e), log="\n".join((mine or lines)[-6:]))
        sys.exit(1)
