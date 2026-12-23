# Advanced techniques

## Curvature-continuous corners

A circular fillet is tangent-continuous: curvature jumps from 0 to 1/R where it meets the straight,
and a long reflection shows a visible break there. A superellipse corner `|x/e|^n + |y/e|^n = 1`
with n above 2 has zero curvature where it meets the straight.

- Keep the same visual size by matching the 45 degree point:
  `e = R * (1 - 1/sqrt 2) / (1 - 2^(-1/n))`; for n = 4, e = 1.84 R. The straight edges get shorter.
- Its tightest radius is on the diagonal: `e * 2^(1/2 - 1/n) / (n - 1)` = 0.73 R for n = 4.
  Edge radius plus bezel must stay below that.
- Use `exponent=4` (`--set exponent=4`) with 16 or more corner segments. Sampling blends arc length
  and turning angle so both the flat ends and the middle get vertices.
- This is a superellipse, not a reproduction of any manufacturer's corner curve.

The same idea applies to the edge section; the loft uses circular edge profiles. For a continuous
edge section, use the Bevel modifier with a custom profile and compare reflections.

## Analytic normals on low segment counts

Because the loft writes the true normal at every corner, shading is that of the ideal surface even at
2 or 4 segments. Use that for real-time exports: reduce `edge_segments` until the silhouette error
reaches a pixel, not until the shading breaks. Anything that changes topology afterwards
(boolean, subdivision, remesh) invalidates the stored normals.

## Designing for light

- Give every hero part at least two radii in the shot: a broad one for soft gradients and a tight one
  for a crisp line. Parts with a single radius everywhere look like injection-moulded toys.
- A dished button, a 0.2 mm step or a rail between glass and frame each add a separate line of light
  that separates materials without any texture.
- Place the highlight where the camera sees it: the edge normal must be halfway between the view and
  light directions. To light a top front edge for a camera 20 degrees above the horizon, the card
  sits about 70 degrees above (normal at 45: 2 * 45 - 20).

## Gaps and assembly

Separate shells with real gaps (0.15 to 0.3 mm) read better than a single welded mesh with a drawn
line, and are ready for exploded views. Overlap hidden roots by 0.1 mm so no light leaks; never leave
two visible faces coincident.

## Instancing

`bpy.data.objects.new(name, shared_mesh)` creates a linked duplicate: 83 laptop objects share a
handful of meshes, one edit updates every key of a size, and the .blend and glTF stay small. The
glTF exporter writes a mesh shared by several objects once. Applying modifiers or scale to one linked
user breaks the link; `apply_scale` copies the mesh first, so the others keep their size.

## Modifier stack order

1. Mirror or array (generate).
2. Boolean.
3. Weld, only if the preceding steps leave doubles.
4. Bevel (angle or weight limit).
5. Weighted Normal (if not hardening in the bevel).

A subdivision surface before a bevel needs support loops or creases; choose one of subdivision or
bevel for a given edge, not both. To select edges by weight instead of angle, write the
`bevel_weight_edge` attribute and set `limit_method = "WEIGHT"`.

Evaluate without operators:

```python
depsgraph = bpy.context.evaluated_depsgraph_get()
mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)
```

## glTF hand-off

- Export with `export_apply=True` so modifiers are baked; the check must run on evaluated geometry.
- Blender is Z-up; glTF is right-handed with +Y up and the front facing +Z. The exporter converts;
  do not pre-rotate the model.
- Custom and hardened normals are exported as vertex normals; a sharp edge or a UV seam splits
  vertices, so the glTF vertex count exceeds Blender's.
- The exporter triangulates. Non-planar n-gons triangulate unpredictably; the check warns about them.

## Determinism

The generators use no random numbers: the same parameters give the same vertex order, so tests can
compare counts and shape keys can be built between parameter variants that keep segment counts equal.
Changing `corner_segments`, `edge_segments` or `ports` changes topology.
