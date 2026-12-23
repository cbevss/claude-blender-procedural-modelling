"""Advanced: build a fictional laptop and phone from presets, gate them, export GLB and render.

The stages a commercial needs from a modelling step: parameters in files, a hygiene gate that stops
the pipeline, pivots ready for animation, a glTF hand-off and a check render.

    blender -b --factory-startup --python-exit-code 1 --python hero_devices.py -- --out-dir out
"""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import generators  # noqa: E402
import meshcheck  # noqa: E402
import studio  # noqa: E402


def stand(root, lean_degrees, location):
    """Stand a phone on its bottom edge: model +Y (length) becomes world up, screen faces -Y."""
    params = json.loads(root["params"])
    tilt = math.radians(90 - lean_degrees)
    root.rotation_euler = (tilt, 0.0, math.radians(-18))
    root.location = location
    bpy.context.view_layer.update()
    lo, _ = studio.world_bounds([o for o in generators.descendants(root) if o.type == "MESH"])
    root.location.z -= lo.z
    bpy.context.view_layer.update()
    return params


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Laptop and phone hero hand-off.")
    parser.add_argument("--out-dir", default="out")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--open-angle", type=float, default=108.0)
    args = parser.parse_args(argv)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    _, laptop_values = generators.load_preset(ROOT / "templates" / "laptop.json")
    _, phone_values = generators.load_preset(ROOT / "templates" / "phone.json")
    laptop = generators.build("laptop", {**laptop_values, "open_angle": args.open_angle})
    phone = generators.build("phone", phone_values)
    stand(phone, 8.0, (0.165, -0.125, 0.075))

    meshes = [o for root in (laptop, phone) for o in generators.descendants(root) if o.type == "MESH"]
    summary = meshcheck.summarise(meshcheck.check_blender_objects(meshes, meshcheck.DEFAULTS))
    hinge = next(o for o in generators.descendants(laptop) if o.name.startswith("laptop_hinge"))
    report = {
        "objects": len(meshes),
        "unique_meshes": len({o.data.name for o in meshes}),
        "hygiene_errors": summary["errors"],
        "hygiene_warnings": summary["warnings"],
        "hinge_world_m": [round(v, 5) for v in hinge.matrix_world.translation],
        "open_angle_deg": args.open_angle,
    }
    if summary["errors"]:
        print(meshcheck.format_text(summary))
        sys.exit("hygiene gate failed; nothing exported")

    glb = out / "hero_devices.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb.resolve()), export_format="GLB", export_apply=True)
    report["glb_bytes"] = glb.stat().st_size
    bpy.ops.wm.save_as_mainfile(filepath=str((out / "hero_devices.blend").resolve()))

    camera = studio.setup(0.25, args.samples, (960, 540), background=0.025)
    target = Vector((0.015, 0.0, 0.085))
    studio.light_rig(0.25, target)
    studio.aim(camera, target, 6, 17, 0.215, margin=0.95)
    bpy.context.scene.render.image_settings.file_format = "JPEG"
    bpy.context.scene.render.image_settings.quality = 90
    studio.render_tile((out / "hero.jpg").resolve())
    (out / "hero-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


main()
