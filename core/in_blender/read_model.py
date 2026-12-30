"""Runs inside Blender: turns a model the user has into a GLB with a picture. The original is only read."""
import json
import math
import os
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_build as rb  # noqa: E402


def bare(ob):
    """No picture, no pattern, no vertex colours, and every plain colour is grey: probably the textures weren't found."""
    for m in {s.material for s in ob.material_slots if s.material}:
        for n in (m.node_tree.nodes if m.node_tree else ()):
            if n.type == "TEX_IMAGE" and n.image and n.image.size[0]:
                return False
            if n.type.startswith("TEX_") and n.type != "TEX_IMAGE" or n.type in ("VERTEX_COLOR", "ATTRIBUTE"):
                return False
            if n.type == "BSDF_PRINCIPLED":
                c = n.inputs["Base Color"].default_value
                if max(c[:3]) - min(c[:3]) > .03 or max(c[:3]) < .3 or max(c[:3]) > .95:
                    return False
    return True


def paint(ob, pictures, file):
    """Puts the pictures on that the file itself doesn't find. They have to be named like the material or, with a single one, like the model."""
    import known_names
    mats, done = [m for m in {s.material for s in ob.material_slots} if m], 0
    for m in mats:
        s = rb.shader(m)
        if not s or any(n.type == "TEX_IMAGE" and n.image and n.image.size[0] for n in m.node_tree.nodes):
            continue
        f = next((pictures[k] for k in known_names.keys(m.name, os.path.splitext(os.path.basename(file))[0] if len(mats) == 1 else "") if k in pictures), None)
        if f and ob.data.uv_layers:
            for l in list(s.inputs["Base Color"].links):
                m.node_tree.links.remove(l)
            t = m.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(f, check_existing=True)
            m.node_tree.links.new(t.outputs["Color"], s.inputs["Base Color"])
            done += 1
    return done


def brightness(path):
    """How light and colourful the model itself is on a cut-out."""
    img = bpy.data.images.load(path)
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(-1, 4)
    on = px[px[:, 3] > .5]
    return float(on[:, :3].mean() + (on[:, :3].max(1) - on[:, :3].min(1)).mean()) if len(on) else 1


def look(shoot, way):
    """The small picture from another side, with the light from there, too."""
    bpy.data.objects["Sun"].rotation_euler = SUN if way[2] > 0 else (math.pi - SUN[0], 0, SUN[2])
    rb.thumb(shoot, (.5 * way[0], -.78 * way[1], .4 * way[2]))


job = json.load(open(sys.argv[-1], encoding="utf-8"))
try:
    rb.open_model(job["file"])
    whole = bpy.context.object
    paint(whole, job.get("pictures") or {}, job["file"])
    lo, hi = rb.bounds([whole])
    big, note, scale, loses = max(hi - lo), "", 1, list(rb.LOST)
    for k, limit in ((.01, big > 60), (100, big < .02)):  # centimetres taken for metres, or the other way round
        if limit:
            whole.scale = [s * k for s in whole.scale]
            bpy.context.view_layer.update()
            rb.only([whole])
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            scale = k
            note = "The size was %.3g m, taken as %.3g m." % (big, big * k)
            break
    lo, hi = rb.bounds([whole])
    names = rb.named([whole])
    whole.data.calc_loop_triangles()
    tris = len(whole.data.loop_triangles)
    bpy.ops.export_scene.gltf(filepath=os.path.join(job["out"], "model.glb"), export_format="GLB", export_yup=True, export_apply=True, export_animations=False, export_skins=False)
    shoot, _ = rb.studio([whole], job["out"])
    rb.thumb(shoot)
    x = y = z = 1
    small = os.path.join(job["out"], "thumb.webp")
    first = light = brightness(small)
    SUN = tuple(bpy.data.objects["Sun"].rotation_euler)
    if first < .23:  # vaults, ceilings and slopes of roofs are often painted on one side only, the other one is black
        for way in ((1, 1, -1), (-1, -1, 1), (-1, -1, -1)):
            look(shoot, way)
            now = brightness(small)
            if now > max(1.1 * light, 1.3 * first):
                light, (x, y, z) = now, way
        look(shoot, (x, y, z))
        if (x, y, z) != (1, 1, 1):
            note = (note + " The usual side is black, so the pictures show it from %s." % " and ".join(w for w, on in (("behind", y < 0), ("below", z < 0)) if on)).strip()
    shoot.floor.hide_render = z < 0
    shoot("photo.webp", (.75 * x, -.75 * y, .35 * z), 1280, 720, .85)
    rb.say("MODEL", tris=tris, size=[round(x, 3) for x in hi - lo], materials=names, note=note, bare=bare(whole), scale=scale, loses=loses, at=[round((lo.x + hi.x) / 2, 4), round((lo.y + hi.y) / 2, 4), round(lo.z, 4)])
except Exception as e:
    rb.say("MODEL", text="%s: %s" % (type(e).__name__, str(e).strip().split("\n")[0][:200]))
    sys.exit(1)
