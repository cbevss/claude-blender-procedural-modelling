"""Run inside Blender by test_blender.py; writes measurements to the JSON path after `--`."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.dont_write_bytecode = True
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import bmesh_utils as bu  # noqa: E402
import generators  # noqa: E402
import meshcheck  # noqa: E402
import procgeo as pg  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1])
results = {"version": bpy.app.version_string}


def empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def cube(name="cube", size=(0.02, 0.02, 0.02), at=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.translate(bm, vec=at, verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return bu.link(bpy.data.objects.new(name, mesh))


def codes(obj):
    bpy.context.view_layer.update()
    entry = meshcheck.check_blender_objects([obj], meshcheck.DEFAULTS)[obj.name]
    return sorted(i["code"] for i in entry["issues"] if i["severity"] != "info")


def volume(obj):
    return pg.Mesh([tuple(v.co) for v in obj.data.vertices],
                   [tuple(p.vertices) for p in obj.data.polygons]).volume()


# generators
models = {}
for model in generators.MODELS:
    empty()
    root = generators.build(model)
    objects = [o for o in generators.descendants(root) if o.type == "MESH"]
    summary = meshcheck.summarise(meshcheck.check_blender_objects(objects, meshcheck.DEFAULTS))
    models[model] = {"objects": len(objects), "errors": summary["errors"], "warnings": summary["warnings"]}
results["models"] = models

# closed laptop: lid and its parts stay above everything on the deck
empty()
root = generators.build("laptop", {"open_angle": 0.0})
parts = {o.name: o for o in generators.descendants(root) if o.type == "MESH"}


def z_range(obj):
    zs = [(obj.matrix_world @ v.co).z for v in obj.data.vertices]
    return min(zs), max(zs)


results["closed_lid_clearance_m"] = (min(z_range(parts[n])[0] for n in ("laptop_lid", "laptop_glass",
                                                                         "laptop_display"))
                                     - max(z_range(o)[1] for n, o in parts.items()
                                           if "key" in n or n == "laptop_trackpad"))

# opening the lid never drives it into the base
def tree(o):
    return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices],
                                [tuple(p.vertices) for p in o.data.polygons])


results["closed_laptop_depth_m"] = (max((o.matrix_world @ v.co).y for o in parts.values() for v in o.data.vertices)
                                    - min((o.matrix_world @ v.co).y for o in parts.values() for v in o.data.vertices))
hinge = next(o for o in generators.descendants(root) if o.name == "laptop_hinge")
crossings = {}
for angle in (0, 5, 45, 90, 105, 135, 160):
    hinge.rotation_euler.x = -math.radians(angle)
    bpy.context.view_layer.update()
    base = tree(parts["laptop_base"])
    crossings[angle] = sum(len(tree(parts[n]).overlap(base)) for n in ("laptop_lid", "laptop_glass", "laptop_display"))
results["lid_base_crossings"] = crossings

# screen UVs read upright on the open laptop and the phone
def uv_orientation(obj):
    mesh = obj.data
    layer = mesh.uv_layers.active
    points = [(obj.matrix_world @ mesh.vertices[loop.vertex_index].co, layer.uv[loop.index].vector.copy())
              for loop in mesh.loops]
    return points


empty()
root = generators.build("laptop", {"open_angle": 90.0})
screen = next(o for o in generators.descendants(root) if o.name == "laptop_display")
points = uv_orientation(screen)
results["laptop_uv_up"] = max(points, key=lambda p: p[0].z)[1].y
results["laptop_uv_right"] = max(points, key=lambda p: p[0].x)[1].x

# broken geometry seen through Blender
empty()
obj = cube()
obj.scale = (2.0, 1.0, 1.0)
results["unapplied_scale"] = codes(obj)
bu.apply_scale(obj)
results["after_apply"] = codes(obj)
obj.scale = (-1.0, 1.0, 1.0)
results["mirrored"] = codes(obj)
bu.apply_scale(obj)
results["mirrored_applied"] = codes(obj)


# applying scale leaves linked duplicates and children alone, and transforms custom normals
empty()
obj = bu.to_object(pg.rounded_slab(0.07, 0.15, 0.008, 0.01, 0.002), "scaled")
twin = bu.link(bpy.data.objects.new("twin", obj.data))
child = bu.link(bpy.data.objects.new("child", None))
child.parent, child.location, obj.scale = obj, (0.01, 0.02, 0.03), (2.0, 1.0, 1.0)
bpy.context.view_layer.update()
before = child.matrix_world.translation.copy()
bu.apply_scale(obj)
bpy.context.view_layer.update()
results["scaled_size"], results["twin_size"] = list(obj.dimensions), list(twin.dimensions)
results["child_shift"] = (child.matrix_world.translation - before).length
results["scaled_flat_drift_deg"] = max(math.degrees(obj.data.corner_normals[i].vector.angle(p.normal))
                                       for p in obj.data.polygons if abs(p.normal.z) > 0.9999 for i in p.loop_indices)

obj.scale = (-1.0, 1.0, 1.0)
bu.apply_scale(obj)
results["mirrored_flat_drift_deg"] = max(math.degrees(obj.data.corner_normals[i].vector.angle(p.normal))
                                         for p in obj.data.polygons if abs(p.normal.z) > 0.9999 for i in p.loop_indices)
results["mirrored_custom_codes"] = codes(obj)

# an unapplied scale distorts a bevel by the same factor
empty()
obj = cube()
obj.scale = (3.0, 1.0, 1.0)
bu.add_bevel_modifier(obj, 0.002, 1)
bpy.context.view_layer.update()
evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
points = [obj.matrix_world @ v.co for v in evaluated.data.vertices]
results["scaled_bevel_m"] = [max(p[a] for p in points) - max(p[a] for p in points if p[a] < max(q[a] for q in points) - 1e-5)
                             for a in (0, 1)]

empty()
obj = cube()


def drop_face(bm):
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES_ONLY")


bu.edit_bmesh(obj, drop_face)
results["holed"] = codes(obj)

# bmesh helpers
empty()
obj = cube()
results["bevel_new_faces"] = bu.edit_bmesh(obj, lambda bm: len(bu.bevel_edges(bm, bu.sharp_edges(bm), 0.002, 4)))
results["bevel_codes"] = codes(obj)
obj = cube("cut")


def cut(bm):
    bm.edges.ensure_lookup_table()
    return bu.loop_cut(bm, bm.edges[0], 2)


results["ring_edges"] = bu.edit_bmesh(obj, cut)
results["cut_counts"] = [len(obj.data.vertices), len(obj.data.polygons)]

# bevel width semantics on a 90 degree edge
setback = {}
for width_type in ("OFFSET", "WIDTH", "DEPTH"):
    empty()
    obj = cube()

    def one_edge(bm, kind=width_type):
        edges = [e for e in bm.edges if all(v.co.x > 0 and v.co.z > 0 for v in e.verts)]
        bu.bevel_edges(bm, edges, 0.002, 1, width_type=kind)

    bu.edit_bmesh(obj, one_edge)
    setback[width_type] = 0.01 - max(v.co.x for v in obj.data.vertices if v.co.z > 0.00999)
results["setback_m"] = setback

# booleans with faces flush with the target
booleans = {}
for solver in ("EXACT", "MANIFOLD", "FLOAT"):
    empty()
    target = cube("target")
    tool = cube("tool", (0.005, 0.01, 0.005), (0.0075, 0.0, 0.0075))
    bu.boolean(target, tool, solver=solver)
    booleans[solver] = {"codes": codes(target), "volume_mm3": volume(target) * 1e9,
                        "mesh_name": target.data.name}
results["booleans"] = booleans

# shading: how far flat-face normals drift after a bevel modifier
drift = {}
for label, harden, weighted in (("plain", False, False), ("harden", True, False), ("weighted", False, True)):
    empty()
    obj = cube()
    bu.add_bevel_modifier(obj, 0.002, 3, harden=harden)
    if weighted:
        obj.modifiers.new("wn", "WEIGHTED_NORMAL").keep_sharp = True
    bu.evaluated_mesh_replace(obj)
    drift[label] = max(math.degrees(obj.data.corner_normals[i].vector.angle(p.normal))
                       for p in obj.data.polygons if p.area > 2e-4 for i in p.loop_indices)
results["flat_face_drift_deg"] = drift

# analytic normals survive the trip into Blender
empty()
mesh = pg.rounded_slab(0.07, 0.15, 0.008, 0.01, 0.002)
obj = bu.to_object(mesh, "slab")
expected = [n for corners in mesh.normals for n in corners]
results["custom_normal_error_deg"] = max(
    math.degrees(obj.data.corner_normals[i].vector.angle(__import__("mathutils").Vector(n)))
    for i, n in enumerate(expected))

# curve sweep: open cable is welded and capped, closed loop has no ends
empty()
cable = bu.curve_sweep("cable", [(0, 0, 0), (0.03, 0.01, 0), (0.06, -0.01, 0.01)], 0.002)
loop = bu.curve_sweep("loop", [(0.02, 0, 0), (0, 0.02, 0), (-0.02, 0, 0), (0, -0.02, 0)], 0.001, cyclic=True)
results["cable_codes"] = codes(cable)
results["loop_codes"] = codes(loop)
results["cable_faces"] = [len(cable.data.vertices), len(cable.data.polygons)]

# a cable bent tighter than its own radius folds into itself
folded = bu.curve_sweep("folded", [(0, 0, 0), (0.01, 0, 0), (0.0, 0.001, 0)], 0.002, smooth_path=False)
results["folded_codes"] = codes(folded)

# the same cable without the weld step, to document what Blender hands back
curve = bpy.data.curves.new("raw", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.002
curve.use_fill_caps = True
spline = curve.splines.new("POLY")
spline.points.add(1)
spline.points[1].co = (0.03, 0, 0, 1)
source = bu.link(bpy.data.objects.new("raw", curve))
depsgraph = bpy.context.evaluated_depsgraph_get()
raw = bu.link(bpy.data.objects.new("raw_mesh", bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph))))
results["raw_curve_codes"] = codes(raw)

# GLB hand-off keeps size in metres
empty()
generators.build("phone")
glb = OUT.with_suffix(".glb")
bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_apply=True)
empty()
bpy.ops.import_scene.gltf(filepath=str(glb))
body = next(o for o in bpy.context.scene.objects if o.name.startswith("phone_body"))
bpy.context.view_layer.update()
results["glb_body_size_m"] = sorted(body.dimensions)
glb.unlink()

OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
