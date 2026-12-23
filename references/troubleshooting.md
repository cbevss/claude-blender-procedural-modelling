# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `ValueError: inset ... reaches the tightest corner radius` | Edge radius, rim or bezel is as large as the corner radius | Increase `corner_radius` or reduce the insets |
| `corner extent ... leaves no straight side` | Corner radius (or superellipse extent, 1.84 R at n=4) is half the width or more | Reduce the radius; use `lathe` for a true circle |
| `corner segments must be an even number` | Quad-strip caps need it | Use an even value |
| Script fails but Blender exits 0 | Missing `--python-exit-code 1` | Add it before `--python` |
| Python prints appear above Blender's banner in captured logs | Buffering order | Search the whole log, not its tail |
| `RuntimeError: Operator ... poll() failed, context is incorrect` | `bpy.ops` in background mode | Use `bpy.data`, `bmesh`, the depsgraph, or `context.temp_override` |
| Faceted surface after `from_pydata` | `shade_flat=True` by default | `mesh.shade_smooth()` or pass `shade_flat=False` |
| `bmesh.ops.bevel` rounds corners only, or does nothing useful | Default `affect="VERTICES"`, `segments=0` | Pass `affect="EDGES"`, set segments, include edges and their vertices in `geom` |
| `IndexError: ... outdated internal index table` | bmesh lookup tables not built | `bm.verts.ensure_lookup_table()` (also edges, faces) |
| Face normals are zero or stale after edits | Normals not recalculated | `bm.normal_update()` before reading them |
| Bevel modifier does nothing on a fillet | Angle limit above the fillet's facet angle | That is correct; select sharp edges only, or use weights |
| Loft or lathe shades wrongly after a boolean | Custom normals interpolated on new topology | `shade_hard_surface(obj)` removes them |
| Boolean result has `non_manifold_edge` | FLOAT solver with flush faces | `solver="EXACT"`, or overshoot the cutter |
| Manifold solver changes nothing or reports errors | An input is open or non-manifold | Run `meshcheck` on each input |
| Cable check shows `duplicate_vertex` and `boundary_edge` | Curve caps not welded | `curve_sweep`, or `cleanup` after conversion |
| `suspect_units` warning | Millimetre CAD import | Scale vertices by 0.001, apply |
| `turnaround.py: expected one argument` for `--views` | The value starts with a minus | Write `--views=-35:32,...` |
| Exported GLB is missing bevels | `export_apply` false | Export with `export_apply=True` |
| Turnaround is very dark | A metallic preview material in a dark studio reflects little | Omit `--keep-materials` for a clay pass |
