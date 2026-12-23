#!/usr/bin/env python3
"""Mesh hygiene checker: manifoldness, winding, inversion, degenerate geometry, n-gons, transforms.

Outside Blender it reads OBJ or JSON meshes:

    python meshcheck.py model.obj --json

Inside Blender it checks every mesh object of the opened file, with modifiers applied:

    blender -b model.blend --python meshcheck.py --python-exit-code 1 -- --report out/report.json

Exit codes: 0 no errors, 1 errors found (or warnings with --strict), 2 bad input.
The topology checks are pure Python, so they behave the same in both places. Self-intersection and
object transforms are checked only inside Blender.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

DEFAULTS = {
    "merge_distance": 1e-6,      # metres: vertices closer than this count as doubles
    "min_face_area": 1e-12,      # square metres (1e-12 is a 1 micrometre square)
    "planar_tolerance": 1e-5,    # metres of out-of-plane deviation before an n-gon or quad is non-planar
    "ngon_policy": "planar",     # "allow", "planar" (warn on non-planar), "forbid"
    "allow_open": False,         # True permits boundary edges (single-sided sheets)
    "max_examples": 5,
}


def load_profile(path: str | None) -> dict:
    settings = dict(DEFAULTS)
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        data.pop("description", None)
        unknown = set(data) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"unknown profile keys: {sorted(unknown)}")
        settings.update(data)
    if settings["ngon_policy"] not in ("allow", "planar", "forbid"):
        raise ValueError("ngon_policy must be allow, planar or forbid")
    return settings


def _newell(points):
    """Area-weighted normal of a polygon (length is twice the area)."""
    nx = ny = nz = 0.0
    for i, (x1, y1, z1) in enumerate(points):
        x2, y2, z2 = points[(i + 1) % len(points)]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def _duplicates(vertices, distance):
    """Indices of vertices lying within `distance` of an earlier one (hash grid, 27 neighbours)."""
    cell = max(distance, 1e-12)
    grid = defaultdict(list)
    found = []
    for i, p in enumerate(vertices):
        key = tuple(math.floor(c / cell) for c in p)
        near = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                        if math.dist(p, vertices[j]) <= distance:
                            near = True
        if near:
            found.append(i)
        grid[key].append(i)
    return found


def analyse(vertices, faces, extra_edges=(), settings: dict | None = None) -> dict:
    """Run every topology and geometry check. Returns {"stats": ..., "issues": [...]}."""
    cfg = dict(DEFAULTS, **(settings or {}))
    issues: list[dict] = []

    def report(code, severity, elements, message):
        if elements:
            issues.append({"code": code, "severity": severity, "count": len(elements),
                           "examples": list(elements)[: cfg["max_examples"]], "message": message})

    for f in faces:
        if len(f) < 3 or any(i < 0 or i >= len(vertices) for i in f):
            raise ValueError(f"invalid face {f!r}")

    edge_faces: dict[tuple[int, int], list[tuple[int, bool]]] = defaultdict(list)
    for index, face in enumerate(faces):
        for k, a in enumerate(face):
            b = face[(k + 1) % len(face)]
            edge_faces[(min(a, b), max(a, b))].append((index, a < b))

    boundary = [list(e) for e, used in edge_faces.items() if len(used) == 1]
    crowded = [list(e) for e, used in edge_faces.items() if len(used) > 2]
    flipped = [list(e) for e, used in edge_faces.items() if len(used) == 2 and used[0][1] == used[1][1]]
    report("boundary_edge", "warning" if cfg["allow_open"] else "error", boundary,
           "edge used by one face: hole or open sheet")
    report("non_manifold_edge", "error", crowded, "edge used by three or more faces")
    report("inconsistent_winding", "error", flipped,
           "neighbouring faces run the shared edge the same way: a normal is flipped")

    # Bow-tie vertices: the faces around a vertex must form a single fan.
    around = defaultdict(list)
    for index, face in enumerate(faces):
        for v in face:
            around[v].append(index)
    links = defaultdict(set)                                   # (vertex, face) -> neighbouring faces
    for (a, b), used in edge_faces.items():
        for i, _ in used:
            for j, _ in used:
                if i != j:
                    links[(a, i)].add(j)
                    links[(b, i)].add(j)
    bowties = []
    for v, incident in around.items():
        seen, stack = {incident[0]}, [incident[0]]
        while stack:
            for other in links.get((v, stack.pop()), ()):
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        if len(seen) != len(set(incident)):
            bowties.append(v)
    report("non_manifold_vertex", "error", bowties, "separate face fans touch at one vertex")

    used_vertices = set(around)
    wire = {(min(a, b), max(a, b)) for a, b in extra_edges} - set(edge_faces)
    report("loose_edge", "error", [list(e) for e in sorted(wire)], "edge with no face")
    wire_vertices = {v for e in wire for v in e}
    report("loose_vertex", "error",
           [i for i in range(len(vertices)) if i not in used_vertices and i not in wire_vertices],
           "vertex belonging to nothing")
    report("duplicate_vertex", "error", _duplicates(vertices, cfg["merge_distance"]),
           f"vertex within {cfg['merge_distance']:g} m of another (unmerged seam)")

    seen_faces, repeated = {}, []
    for index, face in enumerate(faces):
        key = frozenset(face)
        if key in seen_faces:
            repeated.append(index)
        seen_faces[key] = index
    report("duplicate_face", "error", repeated, "two faces on the same vertices")

    zero, ngons, bent = [], [], []
    for index, face in enumerate(faces):
        points = [vertices[i] for i in face]
        n = _newell(points)
        length = math.sqrt(sum(c * c for c in n))
        if length / 2 <= cfg["min_face_area"]:
            zero.append(index)
            continue
        if len(face) > 4:
            ngons.append(index)
        if len(face) > 3:
            unit = [c / length for c in n]
            centre = [sum(p[a] for p in points) / len(points) for a in range(3)]
            off = max(abs(sum((p[a] - centre[a]) * unit[a] for a in range(3))) for p in points)
            if off > cfg["planar_tolerance"]:
                bent.append(index)
    report("zero_area_face", "error", zero, "face with no area: breaks normals, booleans and UVs")
    if cfg["ngon_policy"] == "forbid":
        report("ngon", "error", ngons, "face with more than four sides")
    elif cfg["ngon_policy"] == "planar":
        report("non_planar_ngon", "warning", [i for i in ngons if i in set(bent)],
               "n-gon that is not flat: triangulation and shading are undefined")
    report("non_planar_quad", "info", [i for i in bent if len(faces[i]) == 4],
           "bent quad: expected on doubly curved corners, a fault on a surface meant to be flat")

    # Connected shells and their signed volume (only meaningful when closed and consistent).
    neighbours = defaultdict(set)
    for used in edge_faces.values():
        for i, _ in used:
            neighbours[i].update(j for j, _ in used if j != i)
    visited, shells, inverted = set(), 0, []
    broken = {i for e, used in edge_faces.items() if len(used) != 2 or used[0][1] == used[1][1] for i, _ in used}
    for start in range(len(faces)):
        if start in visited:
            continue
        shells += 1
        component, stack = [], [start]
        visited.add(start)
        while stack:
            current = stack.pop()
            component.append(current)
            for other in neighbours[current]:
                if other not in visited:
                    visited.add(other)
                    stack.append(other)
        if broken.intersection(component):
            continue
        origin = vertices[faces[start][0]]
        volume = 0.0
        for i in component:
            p = [[vertices[v][a] - origin[a] for a in range(3)] for v in faces[i]]
            for k in range(1, len(p) - 1):
                a, b, c = p[0], p[k], p[k + 1]
                volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                           + a[2] * (b[0] * c[1] - b[1] * c[0]))
        if volume < 0:
            inverted.append(start)
    report("inverted_shell", "error", inverted, "closed shell whose normals point inwards")

    size = [0.0, 0.0, 0.0]
    if vertices:
        size = [max(v[a] for v in vertices) - min(v[a] for v in vertices) for a in range(3)]
    stats = {"vertices": len(vertices), "edges": len(edge_faces) + len(wire), "faces": len(faces),
             "triangles": sum(1 for f in faces if len(f) == 3), "quads": sum(1 for f in faces if len(f) == 4),
             "ngons": sum(1 for f in faces if len(f) > 4), "shells": shells,
             "size_m": [round(s, 6) for s in size]}
    return {"stats": stats, "issues": issues}


def transform_issues(scale, determinant: float, size, tolerance: float = 1e-5) -> list[dict]:
    """Object-level checks, separated from bpy so they can be tested."""
    issues = []
    if determinant < 0:
        issues.append({"code": "negative_scale", "severity": "error", "count": 1, "examples": [list(scale)],
                       "message": "mirrored transform: normals flip on export; apply scale and recalculate"})
    if any(abs(abs(s) - 1) > tolerance for s in scale):
        issues.append({"code": "unapplied_scale", "severity": "error", "count": 1,
                       "examples": [[round(s, 6) for s in scale]],
                       "message": "object scale is not 1: bevel widths and solidify thickness are distorted"})
    largest = max(size) if size else 0
    if largest > 100 or 0 < largest < 0.0005:
        issues.append({"code": "suspect_units", "severity": "warning", "count": 1, "examples": [list(size)],
                       "message": "size is implausible for metres: check for a millimetre import or a slipped decimal"})
    return issues


def read_obj(text: str):
    vertices, faces, edges = [], [], []
    for number, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if not parts:
            continue
        try:
            if parts[0] == "v":
                vertices.append(tuple(float(p) for p in parts[1:4]))
            elif parts[0] in ("f", "l"):
                ids = [int(p.split("/")[0]) for p in parts[1:]]
                ids = [i - 1 if i > 0 else len(vertices) + i for i in ids]
                if parts[0] == "f":
                    faces.append(tuple(ids))
                else:
                    edges.extend(zip(ids, ids[1:]))
        except ValueError as problem:
            raise ValueError(f"OBJ line {number}: {problem}") from None
    if not vertices:
        raise ValueError("no vertices found")
    return vertices, faces, edges


def read_mesh(path: Path):
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".obj":
        return read_obj(text)
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        return ([tuple(v) for v in data["vertices"]], [tuple(f) for f in data["faces"]],
                [tuple(e) for e in data.get("edges", [])])
    raise ValueError("input must be .obj or .json (open .blend files with Blender; see --help)")


def self_intersections(vertices, faces) -> list[list[int]]:
    """Pairs of faces of one mesh that cross or touch without sharing a vertex. Needs mathutils."""
    from mathutils.bvhtree import BVHTree

    corners = [set(f) for f in faces]
    tree = BVHTree.FromPolygons(vertices, faces)
    return sorted([i, j] for i, j in tree.overlap(tree) if i < j and not corners[i] & corners[j])


def check_blender_objects(objects, settings: dict) -> dict:
    """Check evaluated (modifiers applied) mesh objects. Call inside Blender."""
    import bpy

    depsgraph = bpy.context.evaluated_depsgraph_get()
    results = {}
    for obj in sorted(objects, key=lambda o: o.name):
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            vertices = [tuple(v.co) for v in mesh.vertices]
            faces = [tuple(p.vertices) for p in mesh.polygons]
            edges = [tuple(e.vertices) for e in mesh.edges]
        finally:
            evaluated.to_mesh_clear()
        entry = analyse(vertices, faces, edges, settings)
        crossing = self_intersections(vertices, faces) if faces else []
        if crossing:
            entry["issues"].append({
                "code": "self_intersection", "severity": "warning", "count": len(crossing),
                "examples": crossing[: settings["max_examples"]],
                "message": "face pairs of this mesh cross or touch: folded sweep, oversized bevel or overlapping shells"})
        matrix = obj.matrix_world
        scale = matrix.to_scale()
        size = [s * abs(f) for s, f in zip(entry["stats"]["size_m"], scale)]
        entry["issues"] += transform_issues(list(scale), matrix.determinant(), size)
        results[obj.name] = entry
    return results


def summarise(results: dict) -> dict:
    errors = sum(1 for r in results.values() for i in r["issues"] if i["severity"] == "error")
    warnings = sum(1 for r in results.values() for i in r["issues"] if i["severity"] == "warning")
    return {"objects": results, "errors": errors, "warnings": warnings}


def format_text(summary: dict) -> str:
    lines = []
    for name, entry in summary["objects"].items():
        s = entry["stats"]
        size = " x ".join(f"{v * 1000:.2f}" for v in s["size_m"])
        lines.append(f"{name}: {s['vertices']} verts, {s['faces']} faces ({s['quads']} quads, {s['triangles']} tris, "
                     f"{s['ngons']} n-gons), {s['shells']} shell(s), {size} mm")
        for i in entry["issues"]:
            lines.append(f"  {i['severity'].upper():7} {i['code']} x{i['count']}: {i['message']} "
                         f"(e.g. {i['examples'][:3]})")
    lines.append(f"{summary['errors']} error(s), {summary['warnings']} warning(s) "
                 f"in {len(summary['objects'])} mesh(es)")
    return "\n".join(lines)


def main(argv=None) -> int:
    in_blender = "bpy" in sys.modules
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if in_blender and "--" in sys.argv else \
            ([] if in_blender else sys.argv[1:])
    parser = argparse.ArgumentParser(
        prog="meshcheck.py", description="Check mesh hygiene (OBJ/JSON files, or the .blend Blender opened).")
    parser.add_argument("files", nargs="*", help=".obj or .json meshes (outside Blender)")
    parser.add_argument("--profile", help="JSON thresholds file (see templates/hygiene-profile.json)")
    parser.add_argument("--allow-open", action="store_true", help="boundary edges are warnings, not errors")
    parser.add_argument("--forbid-ngons", action="store_true", help="any face above four sides is an error")
    parser.add_argument("--strict", action="store_true", help="warnings also fail")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--report", help="also write the JSON report to this path")
    args = parser.parse_args(argv)
    try:
        settings = load_profile(args.profile)
        if args.allow_open:
            settings["allow_open"] = True
        if args.forbid_ngons:
            settings["ngon_policy"] = "forbid"
        if args.files:
            results = {}
            for name in args.files:
                vertices, faces, edges = read_mesh(Path(name))
                results[Path(name).name] = analyse(vertices, faces, edges, settings)
        elif in_blender:
            import bpy
            results = check_blender_objects(bpy.context.scene.objects, settings)
        else:
            parser.error("give at least one .obj or .json file")
        if not results:
            raise ValueError("no mesh objects to check")
    except (OSError, ValueError, KeyError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    summary = summarise(results)
    if args.report:
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2) if args.json else format_text(summary))
    return 1 if summary["errors"] or (args.strict and summary["warnings"]) else 0


if __name__ == "__main__":
    code = main()
    if code:
        sys.exit(code)
