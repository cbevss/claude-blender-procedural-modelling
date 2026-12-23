# Basic: what an edge radius does

Status: Tested on Blender 5.3.1, Cycles CPU, Windows 11.

Run from the repository root.

## Radius comparison

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python examples/basic/bevel_highlights.py -- --out out/bevels.jpg
```

Six tiles of one 30 x 40 x 9 mm slab under identical lights: radius 0, 0.2 and 0.6 mm (top row),
then 1.5 mm, 3 mm and a 1.5 mm single-segment chamfer (bottom row). Expected: no edge line at 0, a
line that widens with the radius, and two hard facet boundaries on the chamfer. The committed output
is `assets/previews/bevel-radii.jpg`.

## Highlight formula check

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python examples/basic/measure_highlight.py -- --report out/highlight.json
```

Renders a mirror cylinder under a sun lamp of known angular size and counts the pixels above half of
peak brightness. It exits 1 if any case differs from `procgeo.highlight_width` by more than 5%.
The result of the run here is in `highlight-result.json`: errors of -0.7%, 0.6% and 0.6%.
