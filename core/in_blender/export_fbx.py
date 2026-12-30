"""Turns a finished model into an FBX for Unity or Unreal: one file with all versions, its pictures next to it. Also a GLB in another scale."""
import json
import os
import re
import sys

import bpy
from mathutils import Matrix


def only(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def load(path):
    old = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in old]
    found = [o for o in new if o.type == "MESH"]
    for o in found:
        at = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = at
    for o in new:
        if o not in found:
            bpy.data.objects.remove(o)
    return found


def main(job):
    """job: models (near first), name, out (folder). scale: larger or smaller, as: fbx or glb"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    name, out, whole = job["name"], job["out"], []
    for i, f in enumerate(job["models"]):
        parts = load(f)
        if len(job["models"]) > 1:  # game engines find the versions by these names, lines belong to theirs
            only(parts)
            if len(parts) > 1:
                bpy.ops.object.join()
            parts = [bpy.context.view_layer.objects.active]
            parts[0].name = parts[0].data.name = "%s_LOD%d" % (name, i)
            slots, first = parts[0].data.materials, whole[0].data.materials if whole else []
            plain = [[re.sub(r"\.\d+$", "", m.name) if m else "" for m in l] for l in (slots, first)]
            if sorted(plain[0]) == sorted(plain[1]):  # the same materials again, one set is enough
                for k, n in enumerate(plain[0]):
                    slots[k] = first[plain[1].index(n)]
        else:
            for o in parts if job.get("as") != "glb" else ():
                o.name = o.data.name = name + ("_lines" if re.search(r"_lines(\.\d+)?$", o.name) else "")
        whole += parts
    for o in whole:  # with the axes below the front looks along +Z in Unity, tried there
        o.data = o.data.copy()
        o.data.transform(Matrix.Scale(job.get("scale", 1), 4) @ o.matrix_world)
        o.matrix_world = Matrix()
    if job.get("as") == "glb":
        only(whole)
        bpy.ops.export_scene.gltf(filepath=os.path.join(out, name + ".glb"), export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
        return
    seen = {}
    for m in {m for o in whole for m in o.data.materials if m}:
        for n in m.node_tree.nodes if m.node_tree else []:
            if n.type == "TEX_IMAGE" and n.image:
                img = n.image
                if img.name not in seen:
                    word = re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"\.\w{3,4}$|\.\d+$", "", img.name)).strip("_") or "Picture"
                    path = os.path.join(out, "%s_%s.png" % (name, word))
                    while path in seen.values():
                        path = path[:-4] + "_2.png"
                    img.filepath_raw, img.file_format = path, "PNG"
                    img.save()
                    seen[img.name] = path
    only(whole)
    # Blender always writes the full folder of every picture too. A delivered file must not tell folders of this computer
    from io_scene_fbx import export_fbx_bin as fbx
    full = fbx._gen_vid_path
    fbx._gen_vid_path = lambda img, data: (os.path.basename(full(img, data)[1]),) * 2
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, name + ".fbx"), use_selection=True, object_types={"MESH"}, apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y",
                             bake_space_transform=True, use_mesh_modifiers=True, mesh_smooth_type="FACE", use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode="STRIP")


if __name__ == "__main__":
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
        main(json.load(f))
