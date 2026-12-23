# Intermediate: a control panel with cut pockets

Status: Tested on Blender 5.3.1, Cycles CPU, Windows 11.

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python examples/intermediate/control_panel.py -- --out out/panel.jpg --report out/panel-report.json
```

A 150 x 70 x 12 mm block gets a 1.2 mm tray with `inset_faces` (two insets, the second sinking the
floor), four round pockets cut with one `boolean` call, then an angle-limited 0.5 mm bevel with
hardened normals so tray edges and pocket rims catch light. Buttons and a knurled dial are seated in
the pockets with 0.3 mm or more clearance. The script stops before rendering if the mesh check finds
an error.

Expected: the check prints `0 error(s), 0 warning(s) in 6 mesh(es)` and writes the render
(`assets/previews/control-panel.jpg` is the committed one). With `--solver MANIFOLD` and
`--solver FLOAT` the check result was the same here, because every cutter overshoots the surface.
