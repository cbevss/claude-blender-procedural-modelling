# Fundamentals

## Units and tolerances

Model in metres with object scale 1. glTF also states that all linear distances are metres, so a
model built this way needs no rescaling on export.

| Quantity | Typical value | Note |
|---|---|---|
| Merge distance | 1e-6 m | Removes boolean and conversion doubles without eating detail |
| Visible part gap (button to bezel) | 0.15 to 0.3 mm | Reads as a machined fit; 0 causes z-fighting and merged silhouettes |
| Coincident-surface offset | 0.01 to 0.05 mm | Screen layer above glass |
| Boolean cutter overshoot | 1 mm or more past the surface | Turns a coplanar case into a plain intersection |

The device presets are generic, invented dimensions (a 71.6 x 147.6 x 7.8 mm handset, a 312 x 221 mm
notebook). Replace them with the brief's numbers.

## Two radii

A device shell has a **corner radius** in plan view and an **edge radius** in section. The loft keeps
them independent: each ring of the profile is the plan outline offset inwards by the profile's inset,
`p - n * inset`, with `n` the outline normal. The offset of a circular corner of radius R is a circle
of radius R minus inset, so it stays valid only while the inset is smaller than the tightest
curvature radius of the outline. Edge radius, bezel and rim all count towards the inset.

## Highlights

A mirror direction rotates by twice the angle of the surface normal. A light of angular diameter `a`
therefore occupies `a / 2` of normal angle on a fillet, and on a fillet of radius `r` seen with the
highlight's normal at angle `v` to the view direction its projected width is

```
w = r * (sin(v + a/4) - sin(v - a/4))        metres
w_px = w * focal_mm / sensor_mm * res_x / distance_m
a = 2 * atan(light_size / (2 * light_distance))
```

Assumptions: smooth surface, distant light and camera, light centred in the plane of the edge's
cross-section. Roughness widens the highlight and lowers its peak. `examples/basic/measure_highlight.py`
renders three cases; measured widths were within 0.7% of the formula.

| Case (85 mm, 36 mm sensor, 1920 px, 0.45 m; 20 degree softbox, v = 45) | Highlight |
|---|---|
| r = 0.2 mm | 0.25 px: invisible or sparkling |
| r = 0.8 mm | 1.0 px: marginal |
| r = 1.6 mm | 2.0 px: a readable line |

If the design radius is small (a 0.3 mm chamfer on a phone), widen the light rather than falsifying
the product: width grows almost linearly with `a` for small sources.

## Segments

Polyline error against an arc of radius r, split into n segments over a sweep s:
`r * (1 - cos(s / (2 n)))`. Keep `error * pixels_per_metre` at or below 0.25 px on silhouettes.
Interior edges that never form the outline can use fewer, because correct normals hide the facets.

| Radius on screen | Segments per 90 degrees |
|---|---|
| under 3 px | 2 |
| 3 to 13 px | 4 |
| 13 to 50 px | 8 |
| 50 to 200 px | 16 |

These follow from the formula at 0.25 px (the limits are about 3.3, 13, 52 and 207 px).

## Profile shape

The Bevel modifier and `bmesh.ops.bevel` take `profile` between 0 and 1: 0.5 is a circular
fillet when the two faces meet at 90 degrees, 0.25 is a straight chamfer, lower values curve inwards, higher values approach the original sharp corner. One segment is always a flat chamfer: two
hard edges, two thin highlight lines. It suits machined metal; a moulded or anodised edge wants four
or more segments.

## Width types (measured on a 90 degree edge, value 2 mm)

| Type | Setback along each face | Meaning |
|---|---|---|
| `OFFSET` | 2.00 mm | Old edge to new edge |
| `WIDTH` | 1.41 mm | Distance between the two new edges |
| `DEPTH` | 2.83 mm | Old edge to the new face, perpendicular |
| `ABSOLUTE` | 2.00 mm | Along the adjacent edges; differs from OFFSET on non-square corners |
| `PERCENT` | percentage of adjacent edge length | Not a physical size; avoid for products |

## Normals

- A face normal follows winding: counter-clockwise seen from outside.
- A closed, consistently wound shell has positive signed volume; negative means inside out.
- Smooth shading interpolates vertex normals. At the join of a flat face and a fillet, the shared
  normal is an average, so the flat face shows a gradient across its long faces.
- Custom split normals store a normal per face corner (`Mesh.normals_split_custom_set`, one vector
  per loop, in face order). The loft knows each exact normal from its profile, so no estimate is needed.
- Where topology is produced by a boolean, use `set_sharp_from_angle` and a Weighted Normal modifier
  (face-area weighting favours the large flat faces), or a bevel modifier with Harden Normals.

## Topology

- Quads in bands around the form make loop cuts and profile edits predictable.
- Rounded-rectangle caps are filled with parallel quad strips (`strip_fill_indices`), which needs an
  even number of corner segments and at least a short straight on each side.
- Lathes close with a single n-gon at each end: flat by construction.
- A boolean will create n-gons on the faces it cuts. That is harmless on a flat face of a static
  prop. Before subdivision or deformation, rebuild the area as quads instead.

## Mesh checks and what they catch

| Check | Catches |
|---|---|
| `boundary_edge`, `non_manifold_edge`, `non_manifold_vertex` | Holes, internal faces, shells touching at a point |
| `inconsistent_winding`, `inverted_shell` | Flipped faces, inside-out solids |
| `duplicate_vertex`, `duplicate_face` | Unmerged seams, doubled geometry |
| `zero_area_face`, `loose_edge`, `loose_vertex` | Boolean debris |
| `non_planar_ngon` | Faces whose triangulation is undefined |
| `self_intersection` (inside Blender only) | Folded sweeps, collapsed bevels, crossing shells in one mesh |
| `unapplied_scale`, `negative_scale`, `suspect_units` | Broken modifier distances, mirrored export, millimetre imports |

`self_intersection` is a warning: it lists face pairs of one mesh that cross or touch without sharing
a vertex, so folds between adjacent faces are missed. Overlap between separate objects is **not**
checked, because assemblies overlap hidden roots on purpose.
