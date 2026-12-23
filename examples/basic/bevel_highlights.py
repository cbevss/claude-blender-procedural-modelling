"""Basic: one slab rendered with five edge radii and one single-segment chamfer, same camera and
lights every time, so only the edge changes.

    blender -b --factory-startup --python-exit-code 1 --python bevel_highlights.py -- --out out/bevels.jpg
"""
import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import bmesh_utils as bu  # noqa: E402
import procgeo as pg  # noqa: E402
import studio  # noqa: E402

# (edge radius in mm, segments, shading)
CASES = ((0.0, 8, "custom"), (0.2, 8, "custom"), (0.6, 8, "custom"),
         (1.5, 8, "custom"), (3.0, 8, "custom"), (1.5, 1, "angle"))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render an edge radius comparison sheet.")
    parser.add_argument("--out", default="out/bevels.jpg")
    parser.add_argument("--samples", type=int, default=64)
    args = parser.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    height = 0.009
    camera = studio.setup(0.03, args.samples, (316, 260), background=0.12)
    target = Vector((0.0, -0.002, height / 2))
    studio.light_rig(0.03, target)
    studio.aim(camera, target, 0, 34, 0.0215, margin=1.0)
    material = studio.clay("anodised", value=0.35, roughness=0.2)
    material.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0

    with tempfile.TemporaryDirectory() as folder:
        tiles = []
        for i, (radius, segments, shading) in enumerate(CASES):
            mesh = pg.rounded_slab(0.030, 0.040, height, 0.006, radius / 1000, corner_segments=24,
                                   edge_segments=segments)
            obj = bu.to_object(mesh, f"case_{i}", shading=shading, angle=30.0, material=material)
            obj.rotation_euler.z = 0.5
            tile = Path(folder) / f"{i}.png"
            studio.render_tile(tile)
            tiles.append(tile)
            bpy.data.objects.remove(obj)
        studio.contact_sheet(tiles, Path(args.out), columns=3)
    print(f"wrote {args.out}; tiles (radius mm x segments): "
          + ", ".join(f"{r}x{s}" for r, s, _ in CASES))


main()
