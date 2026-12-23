---
name: blender-procedural-modelling
description: "Model hard-surface products in Blender from Python: bmesh, rounded boxes, device shells, bevels for highlights, booleans and cleanup, curves, modifiers, normals, mesh checks. Use for code-built phones, laptops, buttons or dials, faceted or blotchy shading, missing edge highlights, broken booleans. Not for geometry nodes (blender-geometry-nodes) or materials (photorealistic-materials)."
license: MIT
compatibility: "Blender 5.3 (tested on 5.3.1) to build and render; Python 3.10 or newer for the pure geometry and mesh-check scripts, which need no third-party packages."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: blender
---

# Blender procedural modelling

Build product-grade models from code: exact dimensions in metres, edges that catch light, clean
topology, correct normals and a mesh check that gates the result. Core principle: **an edge is a
lighting decision**. Choose its radius from the shot, generate the surface so its normals are known,
and measure the mesh instead of trusting a viewport screenshot.

## Settle first

Inspect before asking: Blender version (`blender --version`), existing .blend or generator scripts,
reference dimensions or drawings, the target (Cycles render, EEVEE, glTF for Three.js) and unit
scale. Ask only what changes the geometry:

1. Real dimensions (or the class of object, then state the assumed sizes).
2. Closest shot: camera distance, focal length, output width. This sets radius and segments.
3. What moves or gets replaced later (lid, buttons, screen): each needs its own object and pivot.
4. Render only, or also real-time export (triangle budget, no unapplied modifiers).

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Phone, tablet, laptop, puck: large plan radius, small edge radius | Loft an outline through an edge profile (`procgeo.rounded_slab`, `recessed_slab`) | Cube plus bevel modifier: one width cannot serve both radii |
| Every edge and corner the same radius | `procgeo.rounded_box` (all quads, exact normals) | Subdivision surface on a cube with guessed creases |
| Round parts: knobs, buttons, lenses, bezels | Lathe a profile (`procgeo.lathe`, `closed=True` for rings) | Boolean-stacked cylinders |
| Screen recess, rim, step concentric with the outline | More loft stations | Boolean difference |
| Holes, ports, wells not concentric with the outline | Boolean, then cleanup, then shading | Hand-editing faces by index |
| Edges on arbitrary or imported geometry | Bevel modifier, angle limit, harden normals | `bmesh.ops.bevel` unless you need the result as data |
| Cables, trim strips | `bmesh_utils.curve_sweep` | Unwelded curve conversion |
| Rows of identical parts | Linked mesh data (`bpy.data.objects.new(name, mesh)`) | Copies of the mesh |

## Workflow

1. **Write parameters as data** (a preset JSON, metres and degrees). Exit: every dimension that could
   change is a named parameter; impossible combinations raise before any geometry is made.
2. **Size the edges for the shot.**
   `python "${CLAUDE_SKILL_DIR}/scripts/procgeo.py" advise --radius 0.0008 --distance 0.45 --focal 85 --res-x 1920`
   Exit: highlight at least 2 px wide on hero edges, silhouette error at most 0.25 px.
3. **Generate the base forms** as separate objects per material and per moving part, origins at the
   pivot (lid at the hinge axis, knob on its rotation axis). Exit: bounding boxes match the brief.
4. **Cut** (only what lofting cannot express): boolean with the Exact solver, then
   `bmesh_utils.cleanup`. Exit: check reports no boundary or non-manifold edges.
5. **Set shading.** Lofts and lathes: analytic custom normals. After a boolean or on a knurl:
   sharp edges by angle plus Weighted Normal, or a bevel modifier with hardened normals.
6. **Gate.** `blender -b model.blend --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/meshcheck.py"`
   Exit: 0 errors; every warning explained.
7. **Look.** Render a turnaround, plus a wireframe pass when topology matters. Exit: you have opened
   the images and checked silhouettes, highlights and the back and underside.

## Rules and reasons

- **Metres, scale 1, always.** Bevel and solidify distances act in object space. A cube scaled 3x in
  X and bevelled 2 mm gets 6 mm on one axis (measured). Scale vertices, or `bmesh_utils.apply_scale`.
- **No real edge is perfectly sharp.** A zero radius gives no highlight line, so the object reads as CG.
- **Highlight width is `radius * (sin(v + a/4) - sin(v - a/4))`** for a source of angular size `a`
  seen at view angle `v`; it matched renders within 0.7%. Under 1 px it flickers in motion.
- **Segments control the silhouette, normals control the shading.** Hardened or analytic normals
  make 2 segments shade like 8, but the outline still shows the chords.
- **State `affect="EDGES"`, `segments` and `profile=0.5`** for `bmesh.ops.bevel`: the defaults are
  `"VERTICES"`, 0 and 0.
- **`OFFSET`, `WIDTH` and `DEPTH` differ.** On a 90 degree edge a value of 2 mm sets the new edges
  back 2.00, 1.41 and 2.83 mm. For a fillet of radius r use OFFSET = r.
- **Corner radius and edge radius are different parameters.** Device shells use about 8 to 15 mm in
  plan and 0.5 to 3 mm on the edge. The edge radius must stay below the corner radius when the
  profile is offset inwards.
- **Circular corners kink reflections** because curvature jumps at the tangent point. For glossy hero
  surfaces use `exponent=4` (superellipse, curvature-continuous; extent about 1.84 times the radius).
- **Exact solver for flush or coplanar faces.** In the flush-cut test FLOAT returned a non-manifold mesh
  with the wrong volume; EXACT and MANIFOLD were correct.
- **Flat faces next to fillets must keep flat normals.** A plain 3-segment bevel on a cube tilted
  face normals by up to 10.6 degrees; hardened normals 0; Weighted Normal 1.3 (measured).
- **N-gons are acceptable only on flat faces** that will not deform or be subdivided.
- **Use the data API, not operators, in scripts.** `bpy.data`, `bmesh` and the depsgraph work
  headless; many operators need a context. Run with `--python-exit-code 1` or errors exit 0.

## Failure, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| Dark blotches or gradients on flat faces | Smooth shading averaging fillet normals into the face | Custom normals, harden normals, or Weighted Normal with keep sharp |
| Faceted fillet | Flat shading (`from_pydata` defaults to `shade_flat=True`) | `mesh.shade_smooth()` |
| Uneven bevel, wider on one axis | Unapplied object scale | Apply scale before modifiers |
| Bevel stops short or vanishes | Clamp Overlap limiting width | Reduce width or remove short edges next to the bevel |
| Boolean leaves holes or does nothing | Non-manifold or inside-out cutter, coplanar faces with FLOAT | Check the cutter first; EXACT; overshoot through-cuts |
| Black or see-through faces in a game engine | Flipped winding, mirrored transform | `recalc_face_normals`; apply negative scale |
| Shading breaks after a boolean | Stale custom normals interpolated onto new topology | Remove `custom_normal`, use `shade_hard_surface` |
| `self_intersection` warning | Sweep bent tighter than its radius, bevel wider than the space, or shells crossing in one mesh | Enlarge the bend, reduce the bevel, or union the shells |
| Seam visible on a cable end | Curve caps arrive unwelded | `curve_sweep` (merges by distance) |
| Knurl looks melted | Smooth shading across the teeth | Sharp edges by angle (30 degrees) |

## Acceptance criteria

- `meshcheck.py` exits 0; warnings are zero or individually justified.
- Every object has scale 1 and a positive determinant; overall size within 0.5 mm of the brief.
- Hero edges: highlight 2 px or wider at the closest shot; silhouette error 0.25 px or less.
- Flat faces show no gradient under a single large light; no dark slivers around cuts.
- Moving parts are separate objects with origins on their axes and do not cut into a neighbour
  anywhere in their travel; screens have 0 to 1 UVs, upright.
- Turnaround viewed, including back and underside.

## Scripts

- `scripts/generators.py`: slab, phone, laptop, buttons, dial.
  `blender -b -t 4 --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/generators.py" -- --preset "${CLAUDE_SKILL_DIR}/templates/phone.json" --set depth=0.0075 --check --blend out/phone.blend --glb out/phone.glb`
  (`python .../generators.py --list` prints all parameters without Blender.)
- `scripts/procgeo.py`: pure geometry (lofts, rounded box, lathe, key layout) and the `advise` command.
- `scripts/bmesh_utils.py`: bevel, inset, loop cut, cleanup, boolean, shading, curve sweep, UVs.
  Import from a Blender script with `sys.path.insert(0, ".../scripts")`.
- `scripts/meshcheck.py`: OBJ or JSON outside Blender; the open .blend inside it, where it
  also checks object transforms and self-intersection.
  `python "${CLAUDE_SKILL_DIR}/scripts/meshcheck.py" model.obj --json`
- `scripts/turnaround.py`: contact sheet, clay or preview materials, optional wireframe.
  Set angles with an equals sign: `--views=-35:32,150:20` (azimuth:elevation).
  `blender -b -t 4 --factory-startup --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/turnaround.py" -- --model laptop --out out/laptop.jpg --wire`
- `scripts/studio.py`: the camera and light rig those renders use.

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | Sizing bevels, choosing segments, or reasoning about topology and normals |
| `references/workflows.md` | Building a device, control or cable step by step, or writing a new generator |
| `references/advanced-techniques.md` | Continuous-curvature corners, knurls, pivots, instancing, glTF hand-off |
| `references/compatibility.md` | Targeting Blender 4.x, or an API call fails on another version |
| `references/troubleshooting.md` | Shading, boolean, bevel or export faults |
| `references/quality-control.md` | Signing a model off |
| `references/sources.md` | Checking where a claim comes from |
| `examples/basic/README.md` | Comparing edge radii or verifying the highlight formula |
| `examples/intermediate/README.md` | bmesh inset, boolean pockets and modifiers on one part |
| `examples/advanced/README.md` | Preset to gate to GLB pipeline for hero devices |
| `templates/preset.schema.json` | Writing or validating a preset |
| `templates/hygiene-profile.json` | Changing check thresholds (`--profile`) |

## Related skills

- `blender-geometry-nodes`: node-based and instancing-heavy geometry.
- `photorealistic-materials`: surface recipes. The materials here are placeholders.
- `product-visualisation`: the product shot, import cleanup and hero angles.
- `exploded-view-animation`, `mechanical-animation`: moving the parts built here.
- `blender-python`: bpy fundamentals and version differences.
- `3d-typography`: extruded and bevelled text.

If a neighbour is not installed, say where the boundary is, do the basic version and continue.
