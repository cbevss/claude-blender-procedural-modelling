"""Intermediate: a desk control panel built with bmesh, booleans and modifiers, then gated by the checker.

Order: block -> inset tray -> boolean pockets -> cleanup -> sharp edges -> angle bevel with
hardened normals.

    blender -b --factory-startup --python-exit-code 1 --python control_panel.py -- --out out/panel.jpg
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import bmesh_utils as bu  # noqa: E402
import generators  # noqa: E402
import meshcheck  # noqa: E402
import procgeo as pg  # noqa: E402
import studio  # noqa: E402

PANEL = (0.150, 0.070, 0.012)          # width, depth, height in metres
TRAY_INSET, TRAY_DEPTH = 0.004, 0.0012
POCKET_DEPTH, CLEARANCE = 0.003, 0.0003
BEVEL = 0.0005


def block(name, size):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)           # scale the vertices, not the object
    bmesh.ops.translate(bm, vec=(0, 0, size[2] / 2), verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return bu.link(bpy.data.objects.new(name, mesh))


def make_tray(bm):
    bm.normal_update()
    top = [f for f in bm.faces if f.normal.z > 0.9]
    bu.inset_faces(bm, top, TRAY_INSET)                     # rim
    bu.inset_faces(bm, top, 0.0006, -TRAY_DEPTH)            # sloped wall down to the floor


def cylinder_cutter(name, radius, x, floor, segments=96):
    mesh = pg.lathe([(radius, 0.0, 1, 0), (radius, 0.02, 1, 0)], segments).translated(x, 0, floor)
    return bu.to_object(mesh, name, shading="flat")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build, check and render a control panel.")
    parser.add_argument("--out", default="out/panel.jpg")
    parser.add_argument("--report", default="out/panel-report.json")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--solver", default="EXACT", choices=("EXACT", "MANIFOLD", "FLOAT"))
    args = parser.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = generators._materials()
    panel = block("panel", PANEL)
    bu.edit_bmesh(panel, make_tray)
    floor = PANEL[2] - TRAY_DEPTH - POCKET_DEPTH

    buttons = generators.make_params("buttons")
    dial = generators.make_params("dial", {"diameter": 0.030, "height": 0.013})
    button_x, dial_x = (-0.052, -0.030, -0.008), 0.040
    cutters = [cylinder_cutter(f"cut_button_{i}", buttons.radius + CLEARANCE, x, floor)
               for i, x in enumerate(button_x)]
    cutters.append(cylinder_cutter("cut_dial", dial.diameter / 2 + CLEARANCE + BEVEL, dial_x, floor))
    bu.boolean(panel, cutters, solver=args.solver)
    panel.data.materials.clear()
    panel.data.materials.append(mats["metal"])
    bu.shade_hard_surface(panel, weighted=False)
    bu.add_bevel_modifier(panel, BEVEL, segments=3, angle=30.0, harden=True)

    parts = [panel]
    for i, (x, dish) in enumerate(zip(button_x, (0.0, buttons.dish, 0.0))):
        cap = pg.lathe(pg.disc_profile(buttons.radius, 0.0052, buttons.edge_radius, dish=dish), buttons.segments)
        parts.append(bu.to_object(cap.translated(x, 0, floor), f"button_{i}",
                                  material=mats["accent" if i == 1 else "key"]))
    root = generators.build("dial", {"diameter": dial.diameter, "height": dial.height})
    root.location = (dial_x, 0, floor)
    bpy.context.view_layer.update()
    parts += [o for o in generators.descendants(root) if o.type == "MESH"]

    summary = meshcheck.summarise(meshcheck.check_blender_objects(parts, meshcheck.DEFAULTS))
    print(meshcheck.format_text(summary))
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if summary["errors"]:
        sys.exit("hygiene gate failed; not rendering")

    camera = studio.setup(0.085, args.samples, (960, 540), background=0.04)
    target = Vector((0, 0, PANEL[2] / 2))
    studio.light_rig(0.085, target)
    studio.aim(camera, target, -16, 42, 0.083, margin=0.72)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.image_settings.file_format = "JPEG"
    bpy.context.scene.render.image_settings.quality = 90
    studio.render_tile(out.resolve())
    print(f"wrote {args.out}")


main()
