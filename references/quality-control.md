# Quality control

## Automated gate

- [ ] `meshcheck.py` run on evaluated geometry: 0 errors.
- [ ] 0 warnings, or each one written down with why it is acceptable.
- [ ] `info` entries (`non_planar_quad`) occur only on doubly curved areas, never on a face meant to be flat.
- [ ] All object scales 1 (within 1e-5), determinants positive.

## Dimensions and assembly

- [ ] Bounding box of each assembly within 0.5 mm of the brief (hero close-ups: 0.1 mm).
- [ ] Gaps between moving parts 0.15 to 0.3 mm; no coincident visible faces.
- [ ] Hinge and knob origins on their axes; rotating through the full range causes no visible intersection (test
      with `BVHTree.overlap` at several angles, as `tests/blender_checks.py` does for the lid).
- [ ] Lid closed: every lid part is above every deck part.

## Edges and shading

- [ ] Every visible exterior edge has a radius or chamfer.
- [ ] Highlight width at the closest shot is 2 px or more on hero edges (`procgeo.py advise`).
- [ ] Silhouette error 0.25 px or less at the closest shot.
- [ ] One large light moved across the model: no jumps, pinches or dark triangles; flat faces stay even.
- [ ] Wireframe pass: edge density follows curvature; no accidental slivers next to cuts.

## Screens and hand-off

- [ ] Screen is its own object with 0 to 1 UVs; a test pattern reads upright and unmirrored.
- [ ] GLB re-imported: size unchanged in metres, normals as rendered, object names stable.
- [ ] Names describe parts (`phone_button_power`), so later animation can address them.

## Looked at

- [ ] Front, three-quarter, top and underside renders opened and inspected.
- [ ] Preset file committed with the model, so it can be regenerated.

The check does not detect overlap between separate objects, poor proportions or a wrong silhouette. Those are what
the renders are for.
