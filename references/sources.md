# Sources

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Blender API: bmesh.ops | https://docs.blender.org/api/current/bmesh.ops.html | current documentation | Operator names and arguments (also read from 5.3.1 docstrings) | 2026-12-22 |
| Blender API: Mesh | https://docs.blender.org/api/current/bpy.types.Mesh.html | current documentation | `from_pydata`, custom normals, `set_sharp_from_angle`, `validate` | 2026-12-22 |
| Blender API: BooleanModifier | https://docs.blender.org/api/current/bpy.types.BooleanModifier.html | current documentation | Solver enum | 2026-12-22 |
| Blender API 4.2: BooleanModifier | https://docs.blender.org/api/4.2/bpy.types.BooleanModifier.html | 4.2 | Solver names on 4.2 LTS | 2026-12-22 |
| Blender API: operator gotchas | https://docs.blender.org/api/current/info_gotchas_operators.html | current documentation | Why scripts avoid operators | 2026-12-22 |
| Blender Manual: Bevel modifier | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/modeling/modifiers/generate/bevel.rst | main branch | Width types, limit methods, harden normals | 2026-12-22 |
| Blender Manual: Boolean modifier | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/modeling/modifiers/generate/booleans.rst | main branch | Solver behaviour and manifold requirement | 2026-12-22 |
| Blender Manual: Weighted Normal | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/modeling/modifiers/normals/weighted_normal.rst | main branch | Modes and face-area weighting | 2026-12-22 |
| Blender Manual: mesh structure | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/modeling/meshes/structure.rst | main branch | Normals, custom split normals | 2026-12-22 |
| Blender Manual: curve geometry | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/modeling/curves/properties/geometry.rst | main branch | Curve bevel and caps | 2026-12-22 |
| Blender Manual: light objects | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/render/lights/light_object.rst | main branch | Sun angle is an angular diameter | 2026-12-22 |
| Release notes 4.1: Python API | https://developer.blender.org/docs/release_notes/4.1/python_api/ | 4.1 | Auto Smooth removal | 2026-12-22 |
| Release notes 4.5: Modeling | https://developer.blender.org/docs/release_notes/4.5/modeling/ | 4.5 | Manifold solver | 2026-12-22 |
| Release notes 5.0: Python API | https://developer.blender.org/docs/release_notes/5.0/python_api/ | 5.0 | `FAST` renamed `FLOAT` | 2026-12-22 |
| Release notes 5.1: Modeling | https://developer.blender.org/docs/release_notes/5.1/modeling/ | 5.1 | Negative-scale normal flip | 2026-12-22 |
| Release notes 5.3: Modeling | https://developer.blender.org/docs/release_notes/5.3/modeling/ | 5.3 | What changed in the tested version | 2026-12-22 |
| glTF 2.0 specification | https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html | 2.0 | Metres, axes | 2026-12-22 |
| Superellipse | https://en.wikipedia.org/wiki/Superellipse | page as read | Zero curvature at the axis points | 2026-12-22 |
| Blender API: mathutils.bvhtree | https://docs.blender.org/api/current/mathutils.bvhtree.html | current documentation | `BVHTree.FromPolygons` and `overlap` for self-intersection | 2026-12-22 |

The highlight-width, chord-error and superellipse-extent formulas are derived from geometry and
reflection, not quoted from a source; the first is verified by render and all three by tests.
