# Workflows

## Contents
- Device shell with screen
- Laptop with a hinged lid
- Buttons and a dial
- Cutting with booleans
- Cables and trim
- Writing a new generator

## Device shell with screen

1. Parameters: width, length, depth, corner radius, edge radius, rail (flat metal rim), bezel,
   recess depth, gap.
2. Body: `recessed_slab(width, length, depth, corner, edge, rim=rail, recess)`. The recess is part of
   the loft: no boolean, all quads, corners concentric with the outline.
3. Glass: a `rounded_slab` with corner radius `corner - edge - rail - gap`, top 0.02 mm below the rim.
4. Display: a separate thin `plate`, inset by the bezel, with planar UVs, so a UI video can be mapped
   without touching the glass. UV v increases towards the top of the screen.
5. Buttons: separate slabs rotated on to the side wall, sunk 0.6 mm. Keep `button_width` below
   `depth - 2 * edge_radius` so they sit on the flat.
6. Camera bump: its own slab overlapping the back by 0.1 mm; lens rings with `closed=True` lathes.
7. Decide: **are ports visible in any shot?** No: skip the booleans and keep analytic normals
   (`--set ports=false`). Yes: cut, clean, reshade (below).

## Laptop with a hinged lid

1. Base: rounded slab; keyboard well and trackpad recess are boolean cuts because they are not
   concentric with the outline.
2. Keys: `key_layout(rows_of_unit_widths, width, depth, gap, row_heights)` returns centres and sizes.
   Create one mesh per unique size and link it to many objects.
3. Trackpad: 0.3 mm gap all round, top 0.05 mm below the deck.
4. Lid: model it closed, in coordinates relative to the hinge empty, then rotate the empty about X.
   The empty is what an animator keys: `laptop_hinge.rotation_euler.x = -radians(angle)`.
   Put the axis on the lid's rear lower edge, level with the back of the base. An axis set further
   forward swings the strip of lid behind it down into the deck as soon as the lid opens. The barrel
   is centred on the axis and adds `hinge_radius` to the depth, so both shells are shorter by that.
5. Verify at 0 degrees that the lowest lid part is above the highest key, and at several open angles that
   the lid and base meshes do not cross (the test suite does both).

## Buttons and a dial

1. Cap profile: `disc_profile(radius, height, edge_radius, dish=...)`. A 0.3 to 0.6 mm dish gives the
   top a moving highlight that a flat cap lacks.
2. Bezel: `bezel_ring(radius + clearance, ...)`; clearance 0.25 mm.
3. Travel: a press moves the cap along -Z only; leave at least the travel distance below it.
4. Knurled dial: teeth = `round(pi * diameter / pitch)`; four segments per tooth (crest, flank,
   valley, flank); depth about a quarter of the pitch. Shade by angle, not with analytic normals.
5. Origin on the rotation axis, indicator parented to the knob.

## Cutting with booleans

1. Build each cutter as a closed manifold shell and run it through `meshcheck.analyse` if unsure.
2. Overshoot through-cuts. For a pocket, let the cutter extend well above the face.
3. Pick the solver:

   | Solver | Use |
   |---|---|
   | `EXACT` | Default. Coplanar and flush faces, overlapping cutters |
   | `MANIFOLD` | Many clean closed cutters where speed matters; refuses non-manifold input |
   | `FLOAT` | Only simple, fully overshooting cuts |

4. `bmesh_utils.boolean(obj, cutters)` applies the modifiers through the depsgraph, merges doubles,
   dissolves degenerate geometry and removes the cutters.
5. Reshade: `shade_hard_surface(obj, angle=30)`; or add a bevel modifier afterwards so that the cut
   rims catch light too (order: boolean, then bevel, then nothing that moves vertices):

```python
bu.boolean(panel, cutters)
bu.shade_hard_surface(panel, weighted=False)
bu.add_bevel_modifier(panel, 0.0005, segments=3, angle=30.0, harden=True)
```

6. If the bevel collapses near a cut, look for short edges from the cutter meeting an existing loop:
   move the cutter or change its segment count so vertices do not land almost on top of each other.

## Cables and trim

`curve_sweep(name, points, radius)` builds a Bezier path with automatic handles, converts it and
welds the end caps. Keep the bend radius of the path larger than the cable radius, or the tube folds
into itself (`self_intersection` in the check, inside Blender). For a non-circular section use the
curve's `bevel_mode = 'PROFILE'` or a bevel object; convert and check the same way.

## Writing a new generator

1. A dataclass of parameters in metres with a `validate()` that refuses impossible geometry.
2. Pure functions returning `procgeo.Mesh`, so they can be tested without Blender: check
   manifoldness, positive volume, exact bounds.
3. A thin Blender builder: `to_object`, parent to a root empty, set origins to pivots.
4. Check, render a turnaround, look at it.

```python
import sys; sys.path.insert(0, "<skill>/scripts")
import bpy, procgeo as pg, bmesh_utils as bu, meshcheck

puck = pg.rounded_slab(0.09, 0.09, 0.022, 0.028, 0.004, corner_segments=24, exponent=4.0)
obj = bu.to_object(puck, "puck")
result = meshcheck.summarise(meshcheck.check_blender_objects([obj], meshcheck.DEFAULTS))
assert result["errors"] == 0, meshcheck.format_text(result)
```
