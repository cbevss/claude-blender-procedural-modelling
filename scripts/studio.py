#!/usr/bin/env python3
"""Neutral inspection studio for Blender: clay material, three area lights, fitted camera, CPU Cycles,
and contact-sheet assembly with Blender's bundled numpy. Used by turnaround.py and the examples.

    python studio.py --help

This is for judging form and topology. Lighting a finished shot belongs to other skills.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = Vector = None


def world_bounds(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        points += [evaluated.matrix_world @ Vector(c) for c in evaluated.bound_box]
    if not points:
        raise ValueError("no mesh objects to frame")
    lo = Vector(min(p[i] for p in points) for i in range(3))
    hi = Vector(max(p[i] for p in points) for i in range(3))
    return lo, hi


def setup(size: float, samples: int = 48, resolution=(480, 480), background: float = 0.05, threads: int = 4):
    """Scene, render settings, world and camera. `size` is the model's bounding radius in metres."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.seed = 0
    scene.render.threads_mode = "FIXED"
    scene.render.threads = threads
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("studio_world")
    scene.world = world
    if bpy.app.version < (5, 0, 0):      # always on from 5.0; the property is deprecated
        world.use_nodes = True
    node = world.node_tree.nodes["Background"]
    node.inputs["Color"].default_value = (background, background, background * 1.05, 1.0)
    node.inputs["Strength"].default_value = 1.0

    camera = bpy.data.cameras.new("studio_camera")
    camera.lens = 85.0
    camera.sensor_width = 36.0
    camera.clip_start = size * 0.05
    camera.clip_end = size * 100
    cam = bpy.data.objects.new("studio_camera", camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def add_area_light(name, direction, distance, side, power, target):
    light = bpy.data.lights.new(name, "AREA")
    light.shape = "SQUARE"
    light.size = side
    light.energy = power
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    d = Vector(direction).normalized()
    obj.location = target + d * distance
    obj.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return obj


def light_rig(size: float, target, scale: float = 1.0):
    """Key, fill and rim. Power grows with distance squared so exposure holds at any model size."""
    d = size * 5.0
    base = 14.0 * (d ** 2) * scale
    add_area_light("key", (-0.5, -0.6, 0.65), d, size * 2.6, base, target)
    add_area_light("fill", (0.85, -0.15, 0.25), d, size * 3.5, base * 0.30, target)
    add_area_light("rim", (0.25, 0.8, 0.45), d, size * 1.6, base * 0.65, target)
    add_area_light("under", (-0.1, -0.2, -0.95), d, size * 3.0, base * 0.25, target)


def aim(camera, target, azimuth: float, elevation: float, radius: float, margin: float = 1.08):
    """Orbit position: azimuth 0 looks along +Y (from the -Y side), elevation 90 looks straight down."""
    res = bpy.context.scene.render
    half = math.atan(camera.data.sensor_width / 2 / camera.data.lens)
    if res.resolution_y < res.resolution_x:
        half = math.atan(math.tan(half) * res.resolution_y / res.resolution_x)
    elif res.resolution_x < res.resolution_y:
        half = math.atan(math.tan(half) * res.resolution_x / res.resolution_y)
    distance = radius * margin / math.sin(half)
    a, e = math.radians(azimuth), math.radians(elevation)
    direction = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    camera.location = target + direction * distance
    camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()


def clay(name="clay", value=0.45, roughness=0.32):
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):      # always on from 5.0; the property is deprecated
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (value, value, value * 1.02, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_wireframe(objects, thickness: float):
    """Duplicate each object with a Wireframe modifier so topology shows on the shaded surface."""
    ink = clay("wire", 0.008, 0.8)
    copies = []
    for obj in objects:
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.name = obj.name + "_wire"
        bpy.context.scene.collection.objects.link(copy)
        copy.matrix_world = obj.matrix_world.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        modifier = copy.modifiers.new("wire", "WIREFRAME")
        modifier.thickness = thickness
        modifier.use_replace = True
        modifier.use_even_offset = False
        modifier.offset = 0.0
        copy.data.materials.clear()
        copy.data.materials.append(ink)
        copies.append(copy)
    return copies


def render_tile(path: Path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def contact_sheet(tiles: list[Path], out: Path, columns: int, gap: int = 4, quality: int = 88):
    """Assemble rendered tiles (all the same size) into one image; format follows the extension."""
    import numpy as np

    arrays = []
    for path in tiles:
        image = bpy.data.images.load(str(path))
        w, h = image.size
        buffer = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(buffer)
        arrays.append(buffer.reshape(h, w, 4))
        bpy.data.images.remove(image)
    h, w = arrays[0].shape[:2]
    rows = math.ceil(len(arrays) / columns)
    sheet = np.full((rows * h + (rows - 1) * gap, columns * w + (columns - 1) * gap, 4), 1.0, dtype=np.float32)
    sheet[..., :3] = 0.55
    for i, tile in enumerate(arrays):
        row, column = divmod(i, columns)
        y = (rows - 1 - row) * (h + gap)            # image rows run bottom to top
        x = column * (w + gap)
        sheet[y:y + h, x:x + w] = tile
    image = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=False)
    image.pixels.foreach_set(sheet.ravel())
    out.parent.mkdir(parents=True, exist_ok=True)
    image.filepath_raw = str(out.resolve())
    image.file_format = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}[out.suffix.lower()]
    image.save(quality=quality)
    bpy.data.images.remove(image)


def render_views(objects, views, out: Path, size_px=(420, 420), samples: int = 48, columns: int = 2,
                 use_clay: bool = True, wire: bool = False, margin: float = 1.05, background: float = 0.05):
    """Render `views` ((azimuth, elevation) pairs) of the objects into a contact sheet."""
    lo, hi = world_bounds(objects)
    target = (lo + hi) / 2
    radius = (hi - lo).length / 2
    camera = setup(radius, samples, size_px, background)
    light_rig(radius, target)
    if use_clay:
        mat = clay()
        for obj in objects:
            obj.data.materials.clear()
            obj.data.materials.append(mat)
    if wire:
        add_wireframe(objects, radius * 0.0022)
    with tempfile.TemporaryDirectory() as folder:
        tiles = []
        for i, (azimuth, elevation) in enumerate(views):
            aim(camera, target, azimuth, elevation, radius, margin)
            tile = Path(folder) / f"view_{i:02d}.png"
            render_tile(tile)
            tiles.append(tile)
        contact_sheet(tiles, out, columns)


def main(argv=None) -> int:
    argparse.ArgumentParser(
        description="Library of inspection-studio helpers; import from a Blender script. "
                    "For a ready command use turnaround.py.").parse_args(argv)
    return 0


if __name__ == "__main__" and bpy is None:
    sys.exit(main())
