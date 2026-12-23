"""Basic: check the highlight-width formula against a render.

A mirror cylinder of known radius is lit by a sun lamp of known angular diameter and seen by an
orthographic camera. The bright band is measured in pixels and compared with
procgeo.highlight_width().

    blender -b --factory-startup --python-exit-code 1 --python measure_highlight.py -- --report out/highlight.json
"""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bmesh_utils as bu  # noqa: E402
import procgeo as pg  # noqa: E402

CASES = ((0.010, 10.0, 22.5), (0.010, 20.0, 22.5), (0.005, 20.0, 45.0))   # radius m, sun deg, view deg
RES_X = 1200


def render_width(radius, sun_deg, view_deg, folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.cycles.filter_width = 0.01            # no pixel-filter blur to widen the band
    scene.render.resolution_x, scene.render.resolution_y = RES_X, 16
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("black")
    scene.world = world
    if bpy.app.version < (5, 0, 0):      # always on from 5.0; the property is deprecated
        world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)

    mirror = bpy.data.materials.new("mirror")
    if bpy.app.version < (5, 0, 0):      # always on from 5.0; the property is deprecated
        mirror.use_nodes = True
    bsdf = mirror.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.0
    section = [(radius, -radius * 2, 1, 0), (radius, radius * 2, 1, 0)]
    cylinder = bu.to_object(pg.lathe(section, 720).rotated("x", 90), "cylinder", material=mirror)

    camera = bpy.data.cameras.new("cam")
    camera.type = "ORTHO"
    camera.ortho_scale = radius * 2.4
    camera.clip_start = radius            # the default 0.1 m would clip a part this small
    cam = bu.link(bpy.data.objects.new("cam", camera))
    cam.location = (0, 0, radius * 10)
    scene.camera = cam

    sun = bpy.data.lights.new("sun", "SUN")
    sun.angle = math.radians(sun_deg)
    sun.energy = 2.0 * math.radians(sun_deg) ** -2 * 0.02
    lamp = bu.link(bpy.data.objects.new("sun", sun))
    lamp.rotation_euler = (0, math.radians(2 * view_deg), 0)      # light arrives from +X at 2 * view angle

    path = folder / "h.png"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path))
    pixels = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    row = pixels.reshape(image.size[1], image.size[0], 4)[..., 0].mean(axis=0)
    assert cylinder is not None and row.max() > 0.05, "no highlight rendered"
    return float((row > row.max() * 0.5).sum()), RES_X / camera.ortho_scale


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Measure highlight width against the formula.")
    parser.add_argument("--report", default="out/highlight.json")
    args = parser.parse_args(argv)
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for radius, sun_deg, view_deg in CASES:
            measured, ppm = render_width(radius, sun_deg, view_deg, Path(folder))
            predicted = pg.highlight_width(radius, sun_deg, view_deg) * ppm
            results.append({"radius_mm": radius * 1000, "source_deg": sun_deg, "view_deg": view_deg,
                            "predicted_px": round(predicted, 1), "measured_px": measured,
                            "error_percent": round(100 * (measured - predicted) / predicted, 1)})
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    worst = max(abs(r["error_percent"]) for r in results)
    print(f"worst error {worst}%")
    if worst > 5:
        sys.exit(1)


main()
