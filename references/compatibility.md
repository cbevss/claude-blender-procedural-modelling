# Compatibility

Status vocabulary: **Tested** (run here), **Documented, not tested** (from documentation),
**Conceptual** (reasoned).

| Item | Status | Detail |
|---|---|---|
| Blender 5.3.1, Windows 11, Cycles CPU | Tested | All generators, checks, examples, renders and GLB round trip |
| Python 3.13 pure scripts and tests | Tested | `procgeo`, `meshcheck`, presets, `--help` |
| Blender 5.0 to 5.2 | Documented, not tested | Same API names in the release notes read |
| Blender 4.5 LTS | Documented, not tested | Has the Manifold solver; the fast solver is named `FAST` |
| Blender 4.2 LTS | Documented, not tested | Boolean solvers are `FAST` and `EXACT` only |
| macOS, Linux Blender | Documented, not tested | No platform-specific code; `--blend` and `--glb` paths use `pathlib` |
| Python 3.13 on Ubuntu (CI) | Documented, not tested | The workflow runs the pure tests; Blender tests skip |
| EEVEE rendering of these models | Conceptual | Geometry and normals are engine independent; only Cycles was rendered |
| Three.js loading the GLB | Documented, not tested | glTF 2.0 units and axes |

## Version differences that matter here

| Change | Version | Effect |
|---|---|---|
| Auto Smooth removed; `use_auto_smooth`, `calc_normals_split` gone; `Mesh.corner_normals`, sharp edges and custom normals used directly | 4.1 | Do not set `use_auto_smooth`; call `set_sharp_from_angle` |
| Manifold boolean solver added | 4.5 | `solver="MANIFOLD"` fails on older releases |
| Boolean solver `FAST` renamed `FLOAT` (modifier, operator, Python) | 5.0 | `solver="FLOAT"` fails on 4.x; `EXACT` works everywhere |
| `Material.use_nodes`, `World.use_nodes` deprecated (removal expected in 6.0) | 5.x | Scripts here set it only below 5.0 |
| Applying a negative scale can flip normals automatically (`corrective_flip_normals`) | 5.1 | `bmesh_utils.apply_scale` flips them itself through the data API |
| Quad-Sphere primitive and native loop tools | 5.3 | Not used by these scripts |

## Behaviour observed in 5.3.1

- `bmesh.ops.bevel` defaults: `affect='VERTICES'`, `segments=0`, `offset_type='OFFSET'`, `clamp_overlap=False`.
- The Bevel modifier's `use_clamp_overlap` defaults to true and `segments` to 1.
- `Mesh.from_pydata` defaults to `shade_flat=True`.
- Custom normals read back from `corner_normals` within 0.04 degrees of the values written.
- `Mesh.transform` with a non-uniform scale tilted stored custom normals on flat faces by up to 2.4
  degrees (slab scaled 2x in X); `apply_scale` recomputes them.
- `--python-exit-code` and `sys.exit(n)` both reach the shell as Blender's exit code.
- A filled curve converted with `new_from_object` has unwelded end caps.
