# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic versioning.

## [1.0.0] - 2026-12-22

### Added

- Skill manual covering edge sizing, shading, booleans, curves, modifiers and mesh hygiene.
- Pure-Python geometry core: rounded-rectangle and superellipse outlines, lofted and recessed slabs,
  rounded box, lathe, keyboard layout and highlight and segment formulas.
- Generators for a rounded slab, phone, laptop, push buttons and knurled dial.
- bmesh helpers for bevel, inset, loop cut, cleanup, boolean, shading, curve sweep and planar UVs.
- Mesh hygiene checker for OBJ, JSON and .blend files, with tests on broken meshes and
  a self-intersection check inside Blender.
- Turnaround renderer, three example tiers, presets, preset schema and hygiene profile.
