# Advanced: preset to hero hand-off

Status: Tested on Blender 5.3.1, Cycles CPU, Windows 11.

```bash
blender -b -t 4 --factory-startup --python-exit-code 1 --python examples/advanced/hero_devices.py -- --out-dir out
```

Builds the laptop and phone from `templates/`, stands the phone in front of the open laptop, runs the
mesh check on evaluated geometry and only then writes `hero_devices.glb`, `hero_devices.blend`,
`hero.jpg` and `hero-report.json`. `--open-angle` changes the lid.

Result of the run here (`assets/previews/hero-devices.jpg` is its render):

| Field | Value |
|---|---|
| Mesh objects | 94 |
| Unique meshes | 27 |
| Hygiene errors, warnings | 0, 0 |
| Hinge position | 0, 0.1079, 0.0109 m |
| GLB size | 425,968 bytes |

The materials are flat placeholders and the lights are an inspection rig. For the finished shot use
the material, lighting and product-visualisation skills.
