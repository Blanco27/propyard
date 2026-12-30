import bpy
from mathutils import Matrix


def paint(name, color, pattern=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    s = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    s.inputs["Base Color"].default_value = (*color, 1)
    s.inputs["Roughness"].default_value = .8
    if pattern:
        n, r = t.nodes.new("ShaderNodeTexChecker"), t.nodes.new("ShaderNodeTexCoord")
        n.inputs["Color1"].default_value, n.inputs["Color2"].default_value, n.inputs["Scale"].default_value = (.8, .1, .1, 1), (.1, .1, .8, 1), 6
        t.links.new(r.outputs["Object"], n.inputs[0])
        t.links.new(n.outputs[0], s.inputs["Base Color"])
    return m


def build(asset):
    w, d, h = asset["size"]
    if asset["id"] == "wrong-size":
        h *= 2
    if asset["id"] == "crash":
        raise ValueError("legs are missing")
    if asset["id"] == "nothing":
        return
    wood = paint("Wood", (.35, .18, .08), asset["id"] == "pattern")
    bpy.ops.mesh.primitive_cube_add(size=1, location=(5, 0, h * .95), scale=(w, d, h * .1))
    seat = bpy.context.object
    seat.data.materials.append(wood)
    seat.modifiers.new("Edge", "BEVEL").width = .01
    for x in (-1, 1):
        for y in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=.03, depth=h * .9, location=(5 + x * (w / 2 - .06), y * (d / 2 - .06), h * .45))
            bpy.context.object.data.materials.append(wood)
    if asset["id"] == "front-mark":  # a red nose at the front, to check directions
        bpy.ops.mesh.primitive_cube_add(size=.1, location=(5, -d / 2 + .05, h + .04))
        bpy.context.object.data.materials.append(paint("Red", (1, 0, 0)))
