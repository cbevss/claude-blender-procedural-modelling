#!/usr/bin/env python3
"""Render an inspection turnaround (contact sheet) of a generated model or of an opened .blend.

    blender -b --factory-startup --python-exit-code 1 --python turnaround.py -- --model phone --out out/phone.jpg
    blender -b model.blend --python-exit-code 1 --python turnaround.py -- --out out/model.jpg --wire

Views are azimuth:elevation pairs in degrees (azimuth 0 looks from -Y, elevation 90 from above).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generators  # noqa: E402

try:
    import bpy
except ImportError:
    bpy = None

DEFAULT_VIEWS = "-35:32,40:24,0:88,150:-55"


def parse_views(text: str) -> list[tuple[float, float]]:
    views = []
    for item in text.split(","):
        azimuth, sep, elevation = item.partition(":")
        if not sep:
            raise ValueError(f"view {item!r} must be azimuth:elevation")
        pair = (float(azimuth), float(elevation))
        if abs(pair[1]) > 89.9:
            raise ValueError("elevation must be within -89.9 and 89.9 degrees")
        views.append(pair)
    return views


def main(argv=None) -> int:
    if argv is None:
        if bpy is not None:
            argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        else:
            argv = sys.argv[1:]
    parser = argparse.ArgumentParser(prog="turnaround.py", description="Render a turnaround contact sheet.")
    parser.add_argument("--model", choices=sorted(generators.MODELS), help="generate this model (else use the .blend)")
    parser.add_argument("--preset", help="preset JSON (model and params)")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--out", required=True, help="sheet path: .jpg, .png or .webp")
    parser.add_argument("--views", default=DEFAULT_VIEWS, help=f"write --views=-35:32,... with an equals sign, because the value may start with a minus "
                             f"(default {DEFAULT_VIEWS})")
    parser.add_argument("--size", type=int, default=420, help="pixels per tile side")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--columns", type=int, default=2)
    parser.add_argument("--wire", action="store_true", help="overlay the topology")
    parser.add_argument("--keep-materials", action="store_true", help="do not override with clay")
    args = parser.parse_args(argv)
    try:
        views = parse_views(args.views)
        model, overrides = (generators.load_preset(args.preset) if args.preset else (None, {}))
        model = args.model or model
        overrides = {**overrides, **generators.parse_set(args.set)}
        if model:
            generators.make_params(model, overrides)
        if Path(args.out).suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            raise ValueError("--out must end in .jpg, .png or .webp")
        if bpy is None:
            raise ValueError("rendering needs Blender: blender -b --python turnaround.py -- ...")
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2

    import studio

    if model:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        root = generators.build(model, overrides)
        objects = [o for o in generators.descendants(root) if o.type == "MESH"]
    else:
        for obj in list(bpy.context.scene.objects):
            if obj.type in ("LIGHT", "CAMERA"):
                bpy.data.objects.remove(obj)
        objects = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]
    if not objects:
        print("error: no mesh objects to render", file=sys.stderr)
        return 2
    studio.render_views(objects, views, Path(args.out), (args.size, args.size), args.samples, args.columns,
                        use_clay=not args.keep_materials, wire=args.wire)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    code = main()
    if code:
        sys.exit(code)
