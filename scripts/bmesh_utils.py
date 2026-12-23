#!/usr/bin/env python3
"""bmesh and data-API helpers for procedural hard-surface modelling in Blender (bpy required).

Import from a script run by Blender:

    sys.path.insert(0, "<skill>/scripts"); import bmesh_utils as bu

Everything works in background mode: no operator here needs a window, an area or a selection.
Lengths are metres, angles degrees.

    python bmesh_utils.py --help      lists the helpers without needing Blender
"""
from __future__ import annotations

import argparse
import math
import sys

try:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
except ImportError:            # importable for --help and tests outside Blender
    bpy = bmesh = Matrix = Vector = None


# --------------------------------------------------------------------------- objects

def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def to_object(mesh_data, name: str, collection=None, shading: str = "custom",
              angle: float = 30.0, material=None):
    """Create an object from a procgeo.Mesh.

    shading "custom" writes the analytic corner normals (flat faces stay flat, fillets shade
    cleanly); "angle" shades smooth with edges sharper than `angle` marked sharp; "flat" leaves
    faceted shading.
    """
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(mesh_data.vertices, [], mesh_data.faces)
    if mesh.validate(verbose=False):
        raise ValueError(f"{name}: Blender had to repair the mesh; the generator produced invalid geometry")
    if shading != "flat":
        mesh.shade_smooth()
    if shading == "custom":
        mesh.normals_split_custom_set([n for corners in mesh_data.normals for n in corners])
    elif shading == "angle":
        mesh.set_sharp_from_angle(angle=math.radians(angle))
    elif shading != "flat":
        raise ValueError("shading must be custom, angle or flat")
    if material is not None:
        mesh.materials.append(material)
    mesh.update()
    return link(bpy.data.objects.new(name, mesh), collection)


def evaluated_mesh_replace(obj):
    """Apply the whole modifier stack without bpy.ops (works on any object, any context)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), preserve_all_data_layers=True,
                                          depsgraph=depsgraph)
    old = obj.data
    name = old.name
    obj.modifiers.clear()
    obj.data = new
    if old.users == 0:
        bpy.data.meshes.remove(old)
        new.name = name                    # keep the mesh name stable for glTF and later scripts
    return obj


def edit_bmesh(obj, function, *args, **kwargs):
    """Run `function(bm, ...)` on an object's mesh and write the result back."""
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        result = function(bm, *args, **kwargs)
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
        return result
    finally:
        bm.free()


def apply_scale(obj):
    """Bake object scale into the vertices so modifier distances mean metres again.

    Shared mesh data is copied first, so linked duplicates keep their size, and children stay where
    they are in the world."""
    matrix = Matrix.Diagonal((*obj.scale, 1.0))
    if abs(matrix.determinant()) < 1e-18:
        raise ValueError(f"{obj.name}: an object scale of zero cannot be applied")
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    for child in obj.children:
        child.matrix_parent_inverse = matrix @ child.matrix_parent_inverse
    mesh = obj.data
    stored = {}
    if mesh.has_custom_normals:        # Mesh.transform skews stored normals under a non-uniform scale
        turn = matrix.to_3x3().inverted().transposed()
        for polygon in mesh.polygons:
            for i in polygon.loop_indices:
                stored[polygon.index, mesh.loops[i].vertex_index] = \
                    (turn @ mesh.corner_normals[i].vector).normalized()
    mesh.transform(matrix)
    if matrix.determinant() < 0:
        mesh.flip_normals()
    if stored:
        mesh.normals_split_custom_set([stored[polygon.index, mesh.loops[i].vertex_index]
                                       for polygon in mesh.polygons for i in polygon.loop_indices])
    obj.scale = (1.0, 1.0, 1.0)
    return obj


# --------------------------------------------------------------------------- selections

def sharp_edges(bm, angle: float = 30.0):
    """Manifold edges whose face normals differ by more than `angle` degrees."""
    bm.normal_update()
    limit = math.radians(angle)
    return [e for e in bm.edges if e.is_manifold and e.calc_face_angle(0.0) > limit]


def edge_ring(start):
    """Edges crossed by a loop cut through `start`: walks quads in both directions, stops at
    triangles, n-gons, boundaries, or when the ring closes."""
    ring, seen = [start], {start}
    for loop in list(start.link_loops):
        current = loop
        while len(current.face.verts) == 4:
            opposite = current.link_loop_next.link_loop_next
            if opposite.edge in seen:
                break
            seen.add(opposite.edge)
            ring.append(opposite.edge)
            if not opposite.edge.is_manifold:
                break
            current = opposite.link_loop_radial_next
    return ring


# --------------------------------------------------------------------------- operations

def bevel_edges(bm, edges, width: float, segments: int = 3, profile: float = 0.5,
                width_type: str = "OFFSET", clamp: bool = True):
    """bmesh.ops.bevel on a list of edges. Returns the new faces.

    width_type OFFSET is the distance from the old edge to each new edge along the faces; for a
    90 degree edge with profile 0.5 that equals the fillet radius.
    """
    geom = list(edges)
    verts = {v for e in edges for v in e.verts}
    result = bmesh.ops.bevel(bm, geom=geom + list(verts), offset=width, offset_type=width_type,
                             segments=segments, profile=profile, affect="EDGES", clamp_overlap=clamp)
    return result["faces"]


def inset_faces(bm, faces, thickness: float, depth: float = 0.0, individual: bool = False):
    """Inset a region (or each face). Positive depth moves along the normal, negative sinks."""
    if individual:
        return bmesh.ops.inset_individual(bm, faces=faces, thickness=thickness, depth=depth,
                                          use_even_offset=True)["faces"]
    bm.normal_update()
    return bmesh.ops.inset_region(bm, faces=faces, thickness=thickness, depth=depth,
                                  use_even_offset=True, use_boundary=True)["faces"]


def loop_cut(bm, edge, cuts: int = 1):
    """Loop cut through the quad ring containing `edge`; returns the number of edges crossed."""
    ring = edge_ring(edge)
    bmesh.ops.subdivide_edges(bm, edges=ring, cuts=cuts, use_grid_fill=True)
    return len(ring)


def cleanup(bm, merge_distance: float = 1e-6):
    """Post-boolean and post-import tidy: merge doubles, collapse degenerate geometry, drop loose
    elements and make normals consistent. Returns counts of what was removed."""
    before = (len(bm.verts), len(bm.edges), len(bm.faces))
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=merge_distance)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=merge_distance)
    loose_edges = [e for e in bm.edges if not e.link_faces]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if not v.link_edges]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return {"verts_removed": before[0] - len(bm.verts), "edges_removed": before[1] - len(bm.edges),
            "faces_removed": before[2] - len(bm.faces)}


def boolean(obj, cutters, operation: str = "DIFFERENCE", solver: str = "EXACT",
            merge_distance: float = 1e-6, keep_cutters: bool = False):
    """Boolean modifier applied through the depsgraph, then cleanup. `cutters` is one object or a list.
    Any modifiers already on `obj` are applied with it, so cut before adding a bevel.

    solver: EXACT (handles coplanar overlap), MANIFOLD (fast, needs closed manifold inputs),
    FLOAT (fast, fails on coplanar faces).
    """
    cutters = cutters if isinstance(cutters, (list, tuple)) else [cutters]
    for i, cutter in enumerate(cutters):
        modifier = obj.modifiers.new(f"bool_{i}", "BOOLEAN")
        modifier.operation = operation
        modifier.solver = solver
        modifier.object = cutter
    bpy.context.view_layer.update()
    evaluated_mesh_replace(obj)
    edit_bmesh(obj, cleanup, merge_distance)
    if not keep_cutters:
        for cutter in cutters:
            data = cutter.data
            bpy.data.objects.remove(cutter)
            if data.users == 0:
                bpy.data.meshes.remove(data)
    return obj


def shade_hard_surface(obj, angle: float = 30.0, weighted: bool = True):
    """Smooth shading, sharp edges by angle, and an optional face-area Weighted Normal modifier.
    Use after booleans or bevels, where analytic normals are no longer valid."""
    mesh = obj.data
    if "custom_normal" in mesh.attributes:
        mesh.attributes.remove(mesh.attributes["custom_normal"])
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(angle))
    if weighted:
        modifier = obj.modifiers.new("weighted_normal", "WEIGHTED_NORMAL")
        modifier.mode = "FACE_AREA"
        modifier.weight = 50
        modifier.keep_sharp = True
    return obj


def add_bevel_modifier(obj, width: float, segments: int = 3, angle: float = 30.0,
                       harden: bool = True, name: str = "bevel"):
    """Non-destructive angle-limited bevel with hardened normals."""
    modifier = obj.modifiers.new(name, "BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    modifier.angle_limit = math.radians(angle)
    modifier.offset_type = "OFFSET"
    modifier.harden_normals = harden
    obj.data.shade_smooth()
    return modifier


def planar_uv(obj, name: str = "UVMap"):
    """0..1 UVs from the local XY bounds, for screens that will show a UI texture."""
    mesh = obj.data
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    x0, y0 = min(xs), min(ys)
    w, h = max(xs) - x0, max(ys) - y0
    layer = mesh.uv_layers.get(name) or mesh.uv_layers.new(name=name)
    for loop in mesh.loops:
        co = mesh.vertices[loop.vertex_index].co
        layer.uv[loop.index].vector = ((co.x - x0) / w, (co.y - y0) / h)
    return layer


# --------------------------------------------------------------------------- curves

def curve_sweep(name: str, points, radius: float, resolution: int = 6, cyclic: bool = False,
                smooth_path: bool = True, weld: float = 1e-6, collection=None, material=None):
    """Round cable or trim strip along `points`, returned as a welded, capped mesh object.

    A curve with a bevel depth gives the circular section (`resolution` is Blender's bevel
    resolution). Its end caps arrive as separate, unwelded vertices, so the result is merged.
    """
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = resolution
    curve.use_fill_caps = not cyclic
    curve.resolution_u = 24
    spline = curve.splines.new("BEZIER" if smooth_path else "POLY")
    if smooth_path:
        spline.bezier_points.add(len(points) - 1)
        for point, co in zip(spline.bezier_points, points):
            point.co = co
            point.handle_left_type = point.handle_right_type = "AUTO"
    else:
        spline.points.add(len(points) - 1)
        for point, co in zip(spline.points, points):
            point.co = (*co, 1.0)
    spline.use_cyclic_u = cyclic
    source = link(bpy.data.objects.new(name + "_curve", curve), collection)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph), depsgraph=depsgraph)
    bpy.data.objects.remove(source)
    bpy.data.curves.remove(curve)
    mesh.name = name
    obj = link(bpy.data.objects.new(name, mesh), collection)
    edit_bmesh(obj, cleanup, weld)
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=math.radians(40.0))
    if material is not None:
        obj.data.materials.append(material)
    return obj


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Library of bmesh helpers; import it from Blender scripts.")
    parser.add_argument("--list", action="store_true", help="print the helper names and summaries")
    args = parser.parse_args(argv)
    if args.list:
        for name, value in globals().items():
            if callable(value) and value.__doc__ and value.__module__ == __name__ and name != "main":
                print(f"{name}: {value.__doc__.splitlines()[0]}")
    else:
        parser.print_help()
    return 0


if __name__ == "__main__" and bpy is None:
    sys.exit(main())
