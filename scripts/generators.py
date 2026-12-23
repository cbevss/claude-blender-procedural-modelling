#!/usr/bin/env python3
"""Parametric generators: rounded slab, phone, laptop, push buttons and knurled dial.

Run inside Blender (parameters are metres and degrees):

    blender -b --factory-startup --python-exit-code 1 --python generators.py -- \
        --model phone --set depth=0.0075 --blend out/phone.blend --glb out/phone.glb --check

`python generators.py --list` prints every model and its parameters without Blender.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procgeo as pg  # noqa: E402

try:
    import bpy
    from mathutils import Matrix
except ImportError:
    bpy = Matrix = None


# --------------------------------------------------------------------------- parameters

@dataclass
class SlabParams:
    width: float = 0.12
    depth: float = 0.08
    height: float = 0.012
    corner_radius: float = 0.012
    edge_radius: float = 0.002
    exponent: float = 2.0
    corner_segments: int = 16
    edge_segments: int = 8

    def validate(self):
        _positive(self, "width", "depth", "height", "corner_radius")
        pg.rounded_slab(self.width, self.depth, self.height, self.corner_radius, self.edge_radius,
                        corner_segments=self.corner_segments, edge_segments=self.edge_segments,
                        exponent=self.exponent)


@dataclass
class PhoneParams:
    width: float = 0.0716
    length: float = 0.1476
    depth: float = 0.0078
    corner_radius: float = 0.0112
    edge_radius: float = 0.0016
    rail: float = 0.0006            # flat metal rim between edge fillet and glass
    bezel: float = 0.0022           # black border inside the glass
    glass_recess: float = 0.0006
    glass_gap: float = 0.0001
    exponent: float = 2.0
    bump_size: float = 0.034
    bump_height: float = 0.0016
    button_protrusion: float = 0.0005
    button_width: float = 0.0028
    lenses: int = 2
    ports: bool = True              # boolean-cut USB slot and speaker holes
    corner_segments: int = 16
    edge_segments: int = 6

    def validate(self):
        _positive(self, "width", "length", "depth", "corner_radius", "edge_radius", "rail", "bezel")
        if self.corner_radius - self.edge_radius - self.rail - self.glass_gap - self.bezel <= 0:
            raise ValueError("corner_radius is too small for edge_radius + rail + glass_gap + bezel")
        if 2 * self.edge_radius >= self.depth:
            raise ValueError("edge_radius must be less than half the depth")
        if self.button_width >= self.depth - 2 * self.edge_radius:
            raise ValueError("button_width must fit the flat side wall (depth - 2 * edge_radius)")
        if not 0 <= self.lenses <= 4:
            raise ValueError("lenses must be 0 to 4")
        _positive(self, "button_width", "button_protrusion")
        if self.glass_gap < 0:
            raise ValueError("glass_gap must not be negative")
        if self.glass_recess < 0.0003:
            raise ValueError("glass_recess must be at least 0.0003 to hold the glass")
        if self.bump_height and not 0.0006 <= self.bump_height:
            raise ValueError("bump_height must be 0 (no bump) or at least 0.0006")
        if self.bump_height and not 0.01 <= self.bump_size <= min(self.width, self.length) - 0.009:
            raise ValueError("bump_size must be 0.01 or more and leave 4.5 mm on each side of the back")
        if self.ports:
            if self.depth - 2 * self.edge_radius < 0.0034:
                raise ValueError("the USB slot needs a flat side wall of 3.4 mm: raise depth or set ports=false")
            if self.width / 2 - pg.squircle_extent(self.corner_radius, self.exponent) < 0.0195:
                raise ValueError("width leaves no straight edge for the speaker holes: set ports=false")
        phone_body_meshes(self)                 # raises if any loft is impossible


@dataclass
class LaptopParams:
    width: float = 0.312
    depth: float = 0.221
    base_height: float = 0.0105
    lid_height: float = 0.0045
    corner_radius: float = 0.011
    edge_radius: float = 0.0014
    open_angle: float = 105.0
    lid_gap: float = 0.0004
    well_depth: float = 0.0016
    key_gap: float = 0.0028
    bezel: float = 0.006
    hinge_radius: float = 0.0026    # barrel; the shells end at its axis, so depth includes the barrel
    corner_segments: int = 12
    edge_segments: int = 4
    rows: list = field(default_factory=lambda: [
        [1.0] * 14,
        [1.0] * 13 + [1.5],
        [1.5] + [1.0] * 13,
        [1.75] + [1.0] * 11 + [1.75],
        [2.25] + [1.0] * 10 + [2.25],
        [1.25, 1.0, 1.0, 1.25, 5.0, 1.25, 1.0, 1.0, 1.0, 1.0],
    ])

    def validate(self):
        _positive(self, "width", "depth", "base_height", "lid_height", "corner_radius", "edge_radius",
                  "lid_gap", "key_gap", "bezel", "hinge_radius")
        if self.hinge_radius >= self.base_height / 2:
            raise ValueError("hinge_radius must be less than half the base height")
        if self.well_depth < 0.0008:
            raise ValueError("well_depth must be at least 0.0008 to hold the keys")
        if not 0 <= self.open_angle <= 160:
            raise ValueError("open_angle must be between 0 and 160 degrees")
        if self.well_depth >= self.base_height - 2 * self.edge_radius:
            raise ValueError("well_depth is too deep for the base")
        layout = laptop_layout(self)
        if layout["well_y"] - layout["well_d"] / 2 - (layout["pad_y"] + layout["pad_d"] / 2) < 0.001:
            raise ValueError("depth is too small: the trackpad would run into the keyboard")
        if any(not isinstance(u, (int, float)) or isinstance(u, bool) or u <= 0
               for row in self.rows if isinstance(row, list) for u in row) \
                or not all(isinstance(row, list) for row in self.rows):
            raise ValueError("rows must be lists of positive key widths")
        if min(min(k["width"], k["depth"]) for k in laptop_keys(self, layout)) < 0.004:
            raise ValueError("a key is smaller than 4 mm: reduce key_gap or the number of keys")
        laptop_shell_meshes(self)               # raises if any loft is impossible


@dataclass
class ButtonsParams:
    radius: float = 0.007
    height: float = 0.0035
    edge_radius: float = 0.0008
    dish: float = 0.0005
    pill_length: float = 0.028
    ring_width: float = 0.0016
    clearance: float = 0.00025      # gap between a button and its bezel ring
    spacing: float = 0.024
    segments: int = 96

    def validate(self):
        _positive(self, "radius", "height", "edge_radius", "ring_width", "clearance")
        if self.pill_length <= 2 * self.radius:
            raise ValueError("pill_length must exceed the button diameter")
        if self.dish < 0:
            raise ValueError("dish must not be negative")
        if self.segments < 12:
            raise ValueError("segments must be 12 or more")
        outer = self.radius + self.clearance + self.ring_width
        if self.spacing < 2 * outer or self.spacing - self.pill_length / 4 < outer:
            raise ValueError("spacing is too small: the buttons would overlap")
        pg.disc_profile(self.radius, self.height, self.edge_radius, dish=self.dish)
        pg.rounded_slab(self.pill_length, self.radius * 2, self.height, self.radius - 0.00001,
                        self.edge_radius, 0.0002)


@dataclass
class DialParams:
    diameter: float = 0.032
    height: float = 0.014
    edge_radius: float = 0.0012
    chamfer: float = 0.0006
    knurl_pitch: float = 0.0016
    knurl_depth: float = 0.0004
    dish: float = 0.0008
    indicator: bool = True

    def validate(self):
        _positive(self, "diameter", "height", "edge_radius", "chamfer", "knurl_pitch")
        if self.knurl_depth < 0 or self.dish < 0:
            raise ValueError("knurl_depth and dish must not be negative")
        if self.knurl_depth >= self.diameter / 4:
            raise ValueError("knurl_depth is too large for the diameter")
        if self.height <= 2 * (self.edge_radius + self.chamfer):
            raise ValueError("height is too small for the edge radius and chamfer")
        if self.height <= self.edge_radius + self.chamfer + 4 * self.knurl_depth:
            raise ValueError("height leaves no room for the knurl")
        if self.edge_radius + self.chamfer >= self.diameter / 4:
            raise ValueError("edge_radius and chamfer are too large for the diameter")
        if self.dish >= min(self.height / 3, self.diameter / 8):
            raise ValueError("dish is too deep for the dial")


def _positive(params, *names):
    for name in names:
        if getattr(params, name) <= 0:
            raise ValueError(f"{name} must be positive")


MODELS = {"slab": SlabParams, "phone": PhoneParams, "laptop": LaptopParams,
          "buttons": ButtonsParams, "dial": DialParams}


def make_params(model: str, overrides: dict | None = None):
    """Build and validate a parameter set, rejecting unknown names and wrong types."""
    if model not in MODELS:
        raise ValueError(f"unknown model {model!r}; choose from {sorted(MODELS)}")
    cls = MODELS[model]
    defaults = cls()
    known = {f.name for f in dataclasses.fields(cls)}
    values = {}
    for key, value in (overrides or {}).items():
        if key not in known:
            raise ValueError(f"{model} has no parameter {key!r}")
        current = getattr(defaults, key)
        if isinstance(current, bool):
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
        elif isinstance(current, (int, float)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{key} must be a number")
            if isinstance(current, int):
                if value != int(value):
                    raise ValueError(f"{key} must be a whole number")
                value = int(value)
        elif not isinstance(value, type(current)):
            raise ValueError(f"{key} must be a {type(current).__name__}")
        values[key] = value
    params = cls(**values)
    params.validate()
    return params


# --------------------------------------------------------------------------- pure part meshes

def phone_body_meshes(p: PhoneParams) -> dict:
    """The boolean-free parts of the phone as pure meshes, keyed by object name."""
    front = p.edge_radius + p.rail
    glass_radius = p.corner_radius - front - p.glass_gap
    glass_w = p.width - 2 * (front + p.glass_gap)
    glass_l = p.length - 2 * (front + p.glass_gap)
    common = {"corner_segments": p.corner_segments, "exponent": p.exponent}
    parts = {
        "body": pg.recessed_slab(p.width, p.length, p.depth, p.corner_radius, p.edge_radius, p.rail,
                                 p.glass_recess, edge_segments=p.edge_segments, **common),
        "glass": pg.rounded_slab(glass_w, glass_l, p.glass_recess - 0.00002, glass_radius, 0.0002,
                                 0.0, edge_segments=2, **common).translated(0, 0, p.depth - p.glass_recess),
        "display": pg.plate(glass_w - 2 * p.bezel, glass_l - 2 * p.bezel, 0.00002, glass_radius - p.bezel,
                            **common).translated(0, 0, p.depth - 0.00001),
    }
    return parts


def laptop_layout(p: LaptopParams) -> dict:
    """Shell depth and the positions of the keyboard well and trackpad, in metres from the centre.

    The shells end at the hinge axis and the barrel adds its radius behind them. With the axis on
    the lid's rear lower edge, no part of the lid can swing into the base at any opening angle.
    """
    shell = p.depth - p.hinge_radius
    centre = -p.hinge_radius / 2
    well_d, pad_d = shell * 0.50, shell * 0.34
    return {"shell_d": shell, "centre_y": centre, "axis_y": centre + shell / 2,
            "well_w": p.width - 0.036, "well_d": well_d, "well_y": centre + shell / 2 - 0.022 - well_d / 2,
            "pad_w": p.width * 0.40, "pad_d": pad_d, "pad_y": centre - shell / 2 + 0.008 + pad_d / 2}


def laptop_keys(p: LaptopParams, layout: dict) -> list[dict]:
    margin = 0.0025
    heights = [0.62] + [1.0] * (len(p.rows) - 1)
    return pg.key_layout(p.rows, layout["well_w"] - 2 * margin, layout["well_d"] - 2 * margin, p.key_gap, heights)


def laptop_shell_meshes(p: LaptopParams) -> dict:
    """Base, lid, glass and display before cutting and placing; each centred on the origin."""
    common = {"corner_segments": p.corner_segments, "edge_segments": p.edge_segments}
    shell = laptop_layout(p)["shell_d"]
    rim = 0.0009
    inner = p.edge_radius + rim + 0.0001
    return {
        "base": pg.rounded_slab(p.width, shell, p.base_height, p.corner_radius, p.edge_radius, **common),
        "lid": pg.recessed_slab(p.width, shell, p.lid_height, p.corner_radius, p.edge_radius, rim, 0.0007, **common),
        "glass": pg.plate(p.width - 2 * inner, shell - 2 * inner, 0.0006, p.corner_radius - inner,
                          corner_segments=p.corner_segments),
        "display": pg.plate(p.width - 2 * (inner + p.bezel), shell - 2 * (inner + p.bezel), 0.00002,
                            max(p.corner_radius - inner - p.bezel, 0.002), corner_segments=8),
    }


def dial_profile(p: DialParams):
    """Lathe profile of the dial and the indices of the knurled rings."""
    r, h, c, e = p.diameter / 2, p.height, p.chamfer, p.edge_radius
    ramp = p.knurl_depth
    z0, z1 = c + ramp, h - e - ramp
    s = 1 / math.sqrt(2)
    profile = [(r - c, 0.0, s, -s), (r, c, s, -s), (r, c, 1, 0), (r, z0, 1, 0), (r, z0 + ramp, 1, 0),
               (r, z1 - ramp, 1, 0), (r, z1, 1, 0)]
    for i in range(7):
        a = math.pi / 2 * i / 6
        profile.append((r - e * (1 - math.cos(a)), h - e * (1 - math.sin(a)), math.cos(a), math.sin(a)))
    if p.dish > 0:
        rim = (r - e) * 0.88
        sphere = (rim * rim + p.dish * p.dish) / (2 * p.dish)
        profile.append((rim, h, 0, 1))
        profile.append((rim, h, -rim / sphere, math.sqrt(1 - (rim / sphere) ** 2)))
        for i in range(1, 7):
            q = rim * (1 - i / 7)
            profile.append((q, h - p.dish + sphere - math.sqrt(sphere ** 2 - q ** 2), -q / sphere,
                            math.sqrt(1 - (q / sphere) ** 2)))
    return profile, {4, 5}


def dial_top(p: DialParams, radius: float) -> float:
    """Height of the dished top at a distance from the axis."""
    rim = (p.diameter / 2 - p.edge_radius) * 0.88
    if p.dish <= 0 or radius >= rim:
        return p.height
    sphere = (rim * rim + p.dish * p.dish) / (2 * p.dish)
    return p.height - p.dish + sphere - math.sqrt(sphere ** 2 - radius ** 2)


def dial_mesh(p: DialParams) -> pg.Mesh:
    profile, knurled = dial_profile(p)
    teeth = pg.knurl_teeth(p.diameter, p.knurl_pitch)
    valley = 1 - p.knurl_depth / (p.diameter / 2)
    # Four segments per tooth: crest, flank, valley, flank.
    return pg.lathe(profile, teeth * 4, radius_scale=lambda k, i: valley if k in knurled and i % 4 >= 2 else 1.0)


def bezel_ring(inner: float, outer: float, height: float, edge: float, segments: int) -> pg.Mesh:
    """Closed ring with filleted top edges, used around push buttons."""
    section = [(inner, 0.0, 0, -1), (outer, 0.0, 0, -1), (outer, 0.0, 1, 0)]
    for i in range(5):
        a = math.pi / 2 * i / 4
        section.append((outer - edge * (1 - math.cos(a)), height - edge * (1 - math.sin(a)),
                        math.cos(a), math.sin(a)))
    for i in range(5):
        a = math.pi / 2 * i / 4
        section.append((inner + edge * (1 - math.sin(a)), height - edge * (1 - math.cos(a)),
                        -math.sin(a), math.cos(a)))
    section += [(inner, 0.0, -1, 0), (inner, 0.0, 0, -1)]
    return pg.lathe(section, segments, closed=True)


# --------------------------------------------------------------------------- Blender builders

def material(name: str, colour, metallic=0.0, roughness=0.35):
    """Preview material so parts can be told apart; real materials belong to photorealistic-materials."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        if bpy.app.version < (5, 0, 0):      # always on from 5.0; the property is deprecated
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def _materials():
    return {
        "metal": material("preview_metal", (0.55, 0.56, 0.58), 1.0, 0.32),
        "dark": material("preview_dark", (0.012, 0.012, 0.014), 0.0, 0.08),
        "screen": material("preview_screen", (0.02, 0.035, 0.08), 0.0, 0.15),
        "key": material("preview_key", (0.018, 0.018, 0.02), 0.0, 0.45),
        "accent": material("preview_accent", (0.7, 0.16, 0.04), 0.0, 0.3),
    }


def _root(name, collection):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_size = 0.01
    collection.objects.link(empty)
    return empty


def _parent(child, parent):
    child.parent = parent
    return child


def build_slab(p: SlabParams, collection, bu, mats):
    root = _root("slab", collection)
    mesh = pg.rounded_slab(p.width, p.depth, p.height, p.corner_radius, p.edge_radius,
                           corner_segments=p.corner_segments, edge_segments=p.edge_segments,
                           exponent=p.exponent)
    _parent(bu.to_object(mesh, "slab_body", collection, material=mats["metal"]), root)
    return root


def build_phone(p: PhoneParams, collection, bu, mats):
    root = _root("phone", collection)
    parts = phone_body_meshes(p)
    body = bu.to_object(parts["body"], "phone_body", collection, material=mats["metal"])
    _parent(body, root)
    _parent(bu.to_object(parts["glass"], "phone_glass", collection, material=mats["dark"]), root)
    display = bu.to_object(parts["display"], "phone_display", collection, material=mats["screen"])
    bu.planar_uv(display)
    _parent(display, root)

    mid = p.depth / 2
    for name, y, length in (("phone_button_power", p.length * 0.16, p.length * 0.115),
                            ("phone_button_volume_up", -p.length * 0.02, p.length * 0.0745),
                            ("phone_button_volume_down", -p.length * 0.11, p.length * 0.0745)):
        t = p.button_width
        sink = 0.0006
        mesh = pg.rounded_slab(t, length, p.button_protrusion + sink, t / 2 - 0.00001, 0.00025, 0.0,
                               corner_segments=12, edge_segments=4)
        mesh = mesh.rotated("y", 90).translated(p.width / 2 - sink, y, mid)
        _parent(bu.to_object(mesh, name, collection, material=mats["metal"]), root)

    if p.ports:
        cutters = []
        slot = pg.rounded_slab(0.009, 0.0032, 0.012, 0.0015, 0.0, corner_segments=8)
        slot = slot.rotated("x", 90).translated(0, -p.length / 2 + 0.008, mid)
        cutters.append(bu.to_object(slot, "cut_usb", collection, shading="flat"))
        for side in (-1, 1):
            for i in range(5):
                hole = pg.lathe([(0.0006, 0.0, 1, 0), (0.0006, 0.008, 1, 0)], 24)
                hole = hole.rotated("x", 90).translated(side * (0.0095 + i * 0.0022), -p.length / 2 + 0.005, mid)
                cutters.append(bu.to_object(hole, f"cut_speaker_{side}_{i}", collection, shading="flat"))
        bu.boolean(body, cutters)
        bu.shade_hard_surface(body, angle=30.0)

    if p.bump_height > 0:
        size = p.bump_size
        cx = p.width / 2 - size / 2 - 0.0045           # top left seen from the back is +X from the front
        cy = p.length / 2 - size / 2 - 0.0045
        overlap = 0.0001
        bump = pg.rounded_slab(size, size, p.bump_height + overlap, min(0.009, size * 0.3), 0.0, 0.0006,
                               corner_segments=p.corner_segments, edge_segments=5)
        _parent(bu.to_object(bump.translated(cx, cy, -p.bump_height), "phone_bump", collection,
                             material=mats["metal"]), root)
        spots = [(-0.22, 0.22), (-0.22, -0.22), (0.22, 0.0), (0.22, 0.24)][: p.lenses]
        for i, (dx, dy) in enumerate(spots):
            r = size * 0.19
            ring = bezel_ring(r * 0.72, r, 0.0012, 0.00035, 72)
            glass = pg.lathe(pg.disc_profile(r * 0.72 - 0.00005, 0.0009, 0.00025, dish=0.0002), 72)
            for mesh, label, mat in ((ring, "ring", "metal"), (glass, "glass", "dark")):
                placed = mesh.rotated("x", 180).translated(cx + dx * size, cy + dy * size, -p.bump_height)
                _parent(bu.to_object(placed, f"phone_lens{i + 1}_{label}", collection, material=mats[mat]), root)
    return root


def build_laptop(p: LaptopParams, collection, bu, mats):
    root = _root("laptop", collection)
    layout, shells = laptop_layout(p), laptop_shell_meshes(p)
    base = bu.to_object(shells["base"].translated(0, layout["centre_y"], 0), "laptop_base", collection,
                        material=mats["metal"])
    _parent(base, root)

    kw, kd, ky = layout["well_w"], layout["well_d"], layout["well_y"]
    pad_w, pad_d, pad_y = layout["pad_w"], layout["pad_d"], layout["pad_y"]
    pad_depth = 0.0004
    cutters = []
    for name, w, d, y, deep, radius in (("cut_well", kw, kd, ky, p.well_depth, 0.004),
                                        ("cut_pad", pad_w, pad_d, pad_y, pad_depth, 0.005)):
        cutter = pg.rounded_slab(w, d, deep + 0.002, radius, 0.0, corner_segments=8)
        cutter = cutter.translated(0, y, p.base_height - deep)
        cutters.append(bu.to_object(cutter, name, collection, shading="flat"))
    bu.boolean(base, cutters)
    bu.shade_hard_surface(base)

    pad = pg.rounded_slab(pad_w - 0.0006, pad_d - 0.0006, pad_depth - 0.00005, 0.0047, 0.0001, 0.0,
                          corner_segments=8, edge_segments=2)
    _parent(bu.to_object(pad.translated(0, pad_y, p.base_height - pad_depth), "laptop_trackpad", collection,
                         material=mats["metal"]), root)

    shared: dict[tuple, object] = {}
    for key in laptop_keys(p, layout):
        size = (round(key["width"], 6), round(key["depth"], 6))
        name = f"laptop_key_r{key['row']}_{key['column']:02d}"
        if size not in shared:
            mesh = pg.rounded_slab(size[0], size[1], p.well_depth - 0.0002, 0.0018, 0.00035, 0.0,
                                   corner_segments=4, edge_segments=3)
            obj = bu.to_object(mesh, name, collection, material=mats["key"])
            shared[size] = obj.data
        else:
            obj = bpy.data.objects.new(name, shared[size])        # linked mesh data: one edit, all keys
            collection.objects.link(obj)
        obj.location = (key["x"], ky + key["y"], p.base_height - p.well_depth)
        _parent(obj, root)

    # Lid: modelled closed in hinge space, then rotated about its own origin.
    hinge = bpy.data.objects.new("laptop_hinge", None)
    hinge.empty_display_type = "SINGLE_ARROW"
    hinge.empty_display_size = 0.02
    collection.objects.link(hinge)
    hinge.location = (0.0, layout["axis_y"], p.base_height + p.lid_gap)
    _parent(hinge, root)
    lid_offset = -layout["shell_d"] / 2
    lid = shells["lid"].rotated("y", 180).translated(0, lid_offset, p.lid_height)       # screen side faces down
    _parent(bu.to_object(lid, "laptop_lid", collection, material=mats["metal"]), hinge)
    _parent(bu.to_object(shells["glass"].translated(0, lid_offset, 0.00006), "laptop_glass", collection,
                         material=mats["dark"]), hinge)
    screen = bu.to_object(shells["display"], "laptop_display", collection, material=mats["screen"])
    bu.planar_uv(screen)
    # Flip the plane so it faces down when the lid is closed, keeping UVs upright when open.
    screen.data.transform(Matrix.Rotation(math.pi, 4, "X"))
    screen.location = (0.0, lid_offset, 0.00005)
    _parent(screen, hinge)
    hinge.rotation_euler = (-math.radians(p.open_angle), 0.0, 0.0)

    barrel = pg.lathe(pg.disc_profile(p.hinge_radius, p.width * 0.62, p.hinge_radius / 4), 48)
    barrel = barrel.rotated("y", 90).translated(-p.width * 0.31, *hinge.location[1:])      # centred on the axis
    _parent(bu.to_object(barrel, "laptop_hinge_barrel", collection, material=mats["dark"]), root)
    return root


def build_buttons(p: ButtonsParams, collection, bu, mats):
    root = _root("buttons", collection)
    inner = p.radius + p.clearance
    outer = inner + p.ring_width
    for i, (name, dish, mat) in enumerate((("flat", 0.0, "metal"), ("dished", p.dish, "accent"))):
        x = (i - 1) * p.spacing
        cap = pg.lathe(pg.disc_profile(p.radius, p.height, p.edge_radius, dish=dish), p.segments)
        ring = bezel_ring(inner, outer, p.height * 0.45, min(p.ring_width * 0.3, 0.0005), p.segments)
        _parent(bu.to_object(cap.translated(x, 0, 0), f"button_{name}", collection, material=mats[mat]), root)
        _parent(bu.to_object(ring.translated(x, 0, 0), f"button_{name}_ring", collection,
                             material=mats["dark"]), root)
    pill = pg.rounded_slab(p.pill_length, p.radius * 2, p.height, p.radius - 0.00001, p.edge_radius, 0.0002,
                           corner_segments=32, edge_segments=6)
    _parent(bu.to_object(pill.translated(p.spacing + p.pill_length / 4, 0, 0), "button_pill", collection,
                         material=mats["metal"]), root)
    return root


def build_dial(p: DialParams, collection, bu, mats):
    root = _root("dial", collection)
    dial = bu.to_object(dial_mesh(p), "dial_knob", collection, shading="angle", angle=30.0,
                        material=mats["metal"])
    _parent(dial, root)
    if p.indicator:
        r = p.diameter / 2
        low, high = (dial_top(p, r * k) for k in (0.24, 0.66))        # dish surface under each end
        width = min(0.0012, r * 0.2)
        mark = pg.rounded_slab(width, r * 0.42, high - low + 0.0006, width / 2 - 0.00002, 0.0002, 0.0,
                               corner_segments=8, edge_segments=3)
        mark = mark.translated(0, r * 0.45, low - 0.0002)             # sunk 0.2 mm, 0.4 mm proud
        _parent(bu.to_object(mark, "dial_indicator", collection, material=mats["accent"]), dial)
    return root


BUILDERS = {"slab": build_slab, "phone": build_phone, "laptop": build_laptop,
            "buttons": build_buttons, "dial": build_dial}


def build(model: str, overrides: dict | None = None, collection=None):
    """Create a model in the current scene and return its root empty. Blender only."""
    import bmesh_utils as bu

    params = make_params(model, overrides)
    if collection is None:
        collection = bpy.data.collections.new(model)
        bpy.context.scene.collection.children.link(collection)
    root = BUILDERS[model](params, collection, bu, _materials())
    root["generator"] = model
    root["params"] = json.dumps(dataclasses.asdict(params))
    bpy.context.view_layer.update()
    return root


def descendants(obj):
    for child in obj.children:
        yield child
        yield from descendants(child)


def parse_set(items: list[str]) -> dict:
    values = {}
    for item in items:
        key, sep, raw = item.partition("=")
        if not sep:
            raise ValueError(f"--set expects name=value, got {item!r}")
        try:
            values[key] = json.loads(raw)
        except json.JSONDecodeError:
            raise ValueError(f"--set {key}: {raw!r} is not a number, true/false or JSON list") from None
    return values


def load_preset(path: str) -> tuple[str, dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "model" not in data:
        raise ValueError("preset needs a 'model' key")
    return data["model"], data.get("params", {})


def main(argv=None) -> int:
    if argv is None:
        if bpy is not None:
            argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        else:
            argv = sys.argv[1:]
    parser = argparse.ArgumentParser(prog="generators.py", description="Generate a parametric model in Blender.")
    parser.add_argument("--model", choices=sorted(MODELS))
    parser.add_argument("--preset", help="JSON file with model and params (see templates/)")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override a parameter")
    parser.add_argument("--blend", help="save a .blend here")
    parser.add_argument("--glb", help="export glTF binary here (modifiers applied)")
    parser.add_argument("--check", action="store_true", help="run the hygiene checker; exit 1 on errors")
    parser.add_argument("--list", action="store_true", help="print models and default parameters")
    args = parser.parse_args(argv)
    if args.list:
        print(json.dumps({name: dataclasses.asdict(cls()) for name, cls in MODELS.items()}, indent=2))
        return 0
    try:
        model, overrides = load_preset(args.preset) if args.preset else (args.model, {})
        model = args.model or model
        if model is None:
            raise ValueError("give --model or --preset")
        overrides = {**overrides, **parse_set(args.set)}
        make_params(model, overrides)
        if bpy is None:
            raise ValueError("building needs Blender: blender -b --python generators.py -- ... (--list works here)")
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2

    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        root = build(model, overrides)
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    objects = [o for o in descendants(root) if o.type == "MESH"]
    print(f"built {model}: {len(objects)} mesh objects")
    status = 0
    if args.check:
        import meshcheck
        summary = meshcheck.summarise(meshcheck.check_blender_objects(objects, meshcheck.DEFAULTS))
        print(meshcheck.format_text(summary))
        status = 1 if summary["errors"] else 0
    for target in (args.blend, args.glb):
        if target:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend).resolve()))
        print(f"saved {args.blend}")
    if args.glb:
        bpy.ops.export_scene.gltf(filepath=str(Path(args.glb).resolve()), export_format="GLB", export_apply=True)
        print(f"exported {args.glb}")
    return status


if __name__ == "__main__":
    code = main()
    if code:
        sys.exit(code)
