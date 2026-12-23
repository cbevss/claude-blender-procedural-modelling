#!/usr/bin/env python3
"""Pure-Python procedural geometry: clean lofted shells, rounded boxes, lathes and the bevel maths.

No bpy here, so everything can be imported and tested without Blender. Units are metres,
+Z is up, faces wind counter-clockwise seen from outside, and every mesh carries analytic
normals per face corner so that flat faces stay flat and fillets shade without a modifier.

Run as a tool to size a bevel for a shot:

    python procgeo.py advise --radius 0.0008 --distance 0.45 --focal 85 --res-x 1920
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]


# --------------------------------------------------------------------------- mesh

@dataclass
class Mesh:
    """Indexed polygon mesh with per-face-corner normals (parallel to faces)."""

    vertices: list[Vec3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)
    normals: list[tuple[Vec3, ...]] = field(default_factory=list)

    def add_vertex(self, co: Vec3) -> int:
        self.vertices.append(co)
        return len(self.vertices) - 1

    def add_face(self, indices, corner_normals) -> None:
        self.faces.append(tuple(indices))
        self.normals.append(tuple(corner_normals))

    def extend(self, other: "Mesh") -> "Mesh":
        offset = len(self.vertices)
        self.vertices.extend(other.vertices)
        self.faces.extend(tuple(i + offset for i in f) for f in other.faces)
        self.normals.extend(other.normals)
        return self

    def translated(self, dx: float, dy: float, dz: float) -> "Mesh":
        return Mesh([(x + dx, y + dy, z + dz) for x, y, z in self.vertices], list(self.faces), list(self.normals))

    def rotated(self, axis: str, degrees: float) -> "Mesh":
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

        def turn(p: Vec3) -> Vec3:
            x, y, z = p
            if axis == "x":
                return (x, c * y - s * z, s * y + c * z)
            if axis == "y":
                return (c * x + s * z, y, -s * x + c * z)
            if axis == "z":
                return (c * x - s * y, s * x + c * y, z)
            raise ValueError("axis must be 'x', 'y' or 'z'")

        return Mesh([turn(v) for v in self.vertices], list(self.faces),
                    [tuple(turn(n) for n in corners) for corners in self.normals])

    def bounds(self) -> tuple[Vec3, Vec3]:
        xs, ys, zs = zip(*self.vertices)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def size(self) -> Vec3:
        lo, hi = self.bounds()
        return (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])

    def volume(self) -> float:
        """Signed volume by the divergence theorem; negative means the shell is inside out."""
        total = 0.0
        for face in self.faces:
            ax, ay, az = self.vertices[face[0]]
            for i in range(1, len(face) - 1):
                bx, by, bz = self.vertices[face[i]]
                cx, cy, cz = self.vertices[face[i + 1]]
                total += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
        return total / 6.0


# --------------------------------------------------------------------------- maths

def squircle_extent(radius: float, exponent: float) -> float:
    """Corner extent of a superellipse corner that passes through the same 45 degree point as a
    circular fillet of `radius`. Exponent 2 returns `radius`; exponent 4 returns about 1.84 radius."""
    if exponent < 2:
        raise ValueError("exponent must be 2 (circular) or larger")
    return radius * (1 - 2 ** -0.5) / (1 - 2 ** (-1 / exponent))


def chord_sag(radius: float, segments: int, sweep_degrees: float = 90.0) -> float:
    """Largest gap between an arc and its polyline with `segments` equal segments."""
    if segments < 1:
        raise ValueError("segments must be at least 1")
    return radius * (1 - math.cos(math.radians(sweep_degrees) / segments / 2))


def pixels_per_metre(distance: float, focal_mm: float, res_x: int, sensor_mm: float = 36.0) -> float:
    """Screen pixels covered by one metre facing the camera at `distance` (horizontal sensor fit)."""
    if min(distance, focal_mm, res_x, sensor_mm) <= 0:
        raise ValueError("distance, focal length, resolution and sensor width must be positive")
    return focal_mm / sensor_mm * res_x / distance


def segments_for_error(radius: float, ppm: float, max_error_px: float = 0.25,
                       sweep_degrees: float = 90.0, cap: int = 64) -> int:
    """Smallest segment count whose silhouette error is at most `max_error_px`."""
    for segments in range(1, cap + 1):
        if chord_sag(radius, segments, sweep_degrees) * ppm <= max_error_px:
            return segments
    return cap


def highlight_width(radius: float, source_degrees: float, view_degrees: float = 0.0) -> float:
    """Width of the mirror image of a distant source on a fillet, projected towards the camera.

    A reflected ray turns twice as fast as the normal, so a source of angular diameter a covers
    a/2 of normal angle. `view_degrees` is the angle between the camera direction and the normal
    at the centre of the highlight. Valid for a smooth surface, a distant source and camera, and
    a source centred in the plane of the fillet's cross-section.
    """
    half = math.radians(source_degrees) / 4
    theta = math.radians(view_degrees)
    return radius * (math.sin(theta + half) - math.sin(theta - half))


def radius_for_highlight(width_px: float, ppm: float, source_degrees: float, view_degrees: float = 45.0) -> float:
    """Fillet radius that makes a source of the given angular size `width_px` wide on screen."""
    return width_px / ppm / highlight_width(1.0, source_degrees, view_degrees)


def source_angle(size: float, distance: float) -> float:
    """Angular diameter in degrees of a light or card of `size` seen from `distance`."""
    return math.degrees(2 * math.atan(size / 2 / distance))


# --------------------------------------------------------------------------- 2D outlines

def _corner(extent: float, segments: int, exponent: float):
    """Points and outward normals of the first-quadrant corner, from angle 0 to 90 degrees,
    with the arc centre at the origin."""
    if exponent == 2:
        out = []
        for i in range(segments + 1):
            a = math.pi / 2 * i / segments
            out.append(((extent * math.cos(a), extent * math.sin(a)), (math.cos(a), math.sin(a))))
        return out

    def point(t):
        c = max(math.cos(t), 0.0) ** (2 / exponent)
        s = max(math.sin(t), 0.0) ** (2 / exponent)
        return extent * c, extent * s

    def normal(p):
        nx = (p[0] / extent) ** (exponent - 1)
        ny = (p[1] / extent) ** (exponent - 1)
        length = math.hypot(nx, ny)
        return nx / length, ny / length

    # Resample so that samples follow a blend of arc length and turning angle: arc length alone
    # starves the tight middle, turning angle alone starves the flat ends.
    dense = [point(math.pi / 2 * i / 2000) for i in range(2001)]
    dense[0], dense[-1] = (extent, 0.0), (0.0, extent)
    lengths, turns = [0.0], [0.0]
    for a, b in zip(dense, dense[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
        na, nb = normal(a), normal(b)
        turns.append(turns[-1] + abs(math.atan2(na[0] * nb[1] - na[1] * nb[0], na[0] * nb[0] + na[1] * nb[1])))
    blend = [0.5 * s / lengths[-1] + 0.5 * a / turns[-1] for s, a in zip(lengths, turns)]
    out, j = [], 0
    for i in range(segments + 1):
        target = i / segments
        while j < 2000 and blend[j] < target - 1e-12:
            j += 1
        p = dense[j]
        out.append((p, normal(p)))
    return out


def min_curvature_radius(radius: float, exponent: float = 2.0) -> float:
    """Tightest radius anywhere on a corner: the limit for an inward parallel offset."""
    if exponent == 2:
        return radius
    extent = squircle_extent(radius, exponent)
    # The superellipse is tightest on its diagonal.
    return extent * 2 ** (0.5 - 1 / exponent) / (exponent - 1)


@dataclass
class Outline:
    """Closed counter-clockwise outline: points with their outward unit normals."""

    points: list[Vec2]
    normals: list[Vec2]
    corner_segments: int
    min_radius: float

    def offset(self, inset: float) -> list[Vec2]:
        """Parallel curve `inset` metres inside the outline."""
        if inset >= self.min_radius - 1e-9:
            raise ValueError(f"inset {inset:g} m reaches the tightest corner radius {self.min_radius:g} m; "
                             "use a larger corner radius or a smaller edge radius, bezel or lip")
        return [(x - nx * inset, y - ny * inset) for (x, y), (nx, ny) in zip(self.points, self.normals)]


def rounded_rect(width: float, depth: float, radius: float, segments: int = 8, exponent: float = 2.0) -> Outline:
    """Rounded rectangle centred on the origin, `segments` edges per corner, one edge per straight side.

    `segments` must be even so that the outline can be filled with quads. `exponent` above 2 gives
    a curvature-continuous (superellipse) corner; see `squircle_extent`.
    """
    if segments < 2 or segments % 2:
        raise ValueError("corner segments must be an even number, 2 or more")
    if radius <= 0:
        raise ValueError("corner radius must be positive")
    extent = squircle_extent(radius, exponent)
    if 2 * extent >= min(width, depth) - 1e-9:
        raise ValueError(f"corner extent {extent:g} m leaves no straight side on a {width:g} x {depth:g} m outline")
    base = _corner(extent, segments, exponent)
    cx, cy = width / 2 - extent, depth / 2 - extent
    points, normals = [], []
    # Quadrants in counter-clockwise order; each is the base corner turned by 90 degrees.
    for quadrant, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for (px, py), (nx, ny) in base:
            for _ in range(quadrant):
                px, py, nx, ny = -py, px, -ny, nx
            points.append((px + sx * cx, py + sy * cy))
            normals.append((nx, ny))
    return Outline(points, normals, segments, min_curvature_radius(radius, exponent))


def strip_fill_indices(count: int, segments: int) -> list[tuple[int, int, int, int]]:
    """Quads that fill a rounded_rect ring of `count` points with strips running along Y."""
    if count != 4 * (segments + 1):
        raise ValueError("ring does not match the corner segment count")
    half = count // 2
    upper = range(half)                                        # right end to left end, counter-clockwise
    mirror = [(3 * (segments + 1) + segments - i) % count if i <= segments else
              (2 * (segments + 1) + segments - (i - segments - 1)) for i in upper]
    return [(i, i + 1, mirror[i + 1], mirror[i]) for i in range(half - 1)]


# --------------------------------------------------------------------------- lofting

@dataclass
class Station:
    """One ring of a loft: how far inside the outline, at what height, and the profile normal.

    `n_out` is the component along the outline's outward normal and `n_z` the vertical one. Two
    consecutive stations at the same place with different normals make a hard crease.
    """

    inset: float
    z: float
    n_out: float
    n_z: float


def fillet(radius: float, z_face: float, segments: int, top: bool, base_inset: float = 0.0) -> list[Station]:
    """Stations of a quarter-round edge between a side wall and a horizontal face, ordered bottom to top."""
    if radius < 0:
        raise ValueError("edge radius must not be negative")
    if segments < 1:
        raise ValueError("edge segments must be 1 or more")
    if radius == 0:
        return ([Station(base_inset, z_face, 1, 0), Station(base_inset, z_face, 0, 1)] if top
                else [Station(base_inset, z_face, 0, -1), Station(base_inset, z_face, 1, 0)])
    out = []
    for i in range(segments + 1):
        a = math.pi / 2 * i / segments
        if top:      # from the wall (a = 0) up to the face (a = 90)
            out.append(Station(base_inset + radius * (1 - math.cos(a)), z_face - radius * (1 - math.sin(a)),
                               math.cos(a), math.sin(a)))
        else:        # from the face (a = 0) round to the wall (a = 90)
            out.append(Station(base_inset + radius * (1 - math.sin(a)), z_face + radius * (1 - math.cos(a)),
                               math.sin(a), -math.cos(a)))
    return out


def loft(outline: Outline, stations: list[Station], cap_bottom: str = "strip", cap_top: str = "strip") -> Mesh:
    """Sweep an outline through a list of stations and close both ends.

    Caps are "strip" (all quads), "ngon" (one face) or "none". The first station is the bottom cap
    ring and the last is the top cap ring; both must be flat (normal along Z) when capped.
    """
    mesh = Mesh()
    count = len(outline.points)
    rings: list[list[int]] = []
    normals: list[list[Vec3]] = []
    previous = None
    for st in stations:
        if previous is not None and math.isclose(st.inset, previous.inset, abs_tol=1e-12) \
                and math.isclose(st.z, previous.z, abs_tol=1e-12):
            ring = rings[-1]                                    # crease: share vertices, new normals
        else:
            ring = [mesh.add_vertex((x, y, st.z)) for x, y in outline.offset(st.inset)]
        ring_normals = []
        for nx, ny in outline.normals:
            v = (nx * st.n_out, ny * st.n_out, st.n_z)
            length = math.sqrt(sum(c * c for c in v))
            ring_normals.append((v[0] / length, v[1] / length, v[2] / length))
        rings.append(ring)
        normals.append(ring_normals)
        previous = st

    for k in range(len(rings) - 1):
        low, high = rings[k], rings[k + 1]
        if low is high:
            continue
        for i in range(count):
            j = (i + 1) % count
            mesh.add_face((low[i], low[j], high[j], high[i]),
                          (normals[k][i], normals[k][j], normals[k + 1][j], normals[k + 1][i]))

    for ring, ring_normals, style, up in ((rings[0], normals[0], cap_bottom, False),
                                          (rings[-1], normals[-1], cap_top, True)):
        if style == "none":
            continue
        if style == "ngon":
            order = list(range(count)) if up else list(range(count))[::-1]
            mesh.add_face([ring[i] for i in order], [ring_normals[i] for i in order])
        elif style == "strip":
            for quad in strip_fill_indices(count, outline.corner_segments):
                order = quad if up else quad[::-1]
                mesh.add_face([ring[i] for i in order], [ring_normals[i] for i in order])
        else:
            raise ValueError("cap style must be 'strip', 'ngon' or 'none'")
    return mesh


def rounded_slab(width: float, depth: float, height: float, corner_radius: float, edge_radius: float = 0.0,
                 edge_radius_bottom: float | None = None, corner_segments: int = 12, edge_segments: int = 6,
                 exponent: float = 2.0, cap: str = "strip") -> Mesh:
    """Device-shell slab: plan-view corner radius and a separate, smaller edge radius. Sits on Z = 0."""
    bottom = edge_radius if edge_radius_bottom is None else edge_radius_bottom
    if edge_radius + bottom > height + 1e-12:
        raise ValueError("top and bottom edge radii are together larger than the height")
    outline = rounded_rect(width, depth, corner_radius, corner_segments, exponent)
    lower = fillet(bottom, 0.0, edge_segments, top=False)
    upper = fillet(edge_radius, height, edge_segments, top=True)
    if lower[-1].z >= upper[0].z - 1e-12 and lower[-1].inset == upper[0].inset:
        lower = lower[:-1]                                      # full round side: no flat wall band
    return loft(outline, lower + upper, cap, cap)


def recessed_slab(width: float, depth: float, height: float, corner_radius: float, edge_radius: float,
                  rim: float, recess: float, corner_segments: int = 12, edge_segments: int = 6,
                  exponent: float = 2.0, cap: str = "strip") -> Mesh:
    """Slab whose top face has a sunk panel `rim` metres inside the edge fillet and `recess` deep.

    This is a screen bezel or a deck well without a boolean: the recess is just more loft stations.
    """
    if 2 * edge_radius > height + 1e-12:
        raise ValueError("top and bottom edge radii are together larger than the height")
    if rim <= 0 or recess <= 0 or recess >= height:
        raise ValueError("rim must be positive and recess between 0 and the height")
    outline = rounded_rect(width, depth, corner_radius, corner_segments, exponent)
    wall = edge_radius + rim
    stations = fillet(edge_radius, 0.0, edge_segments, top=False) + fillet(edge_radius, height, edge_segments, True)
    stations += [
        Station(wall, height, 0, 1),            # rim, flat
        Station(wall, height, -1, 0),           # crease, down the recess wall
        Station(wall, height - recess, -1, 0),
        Station(wall, height - recess, 0, 1),   # crease, floor
    ]
    return loft(outline, stations, cap, cap)


def plate(width: float, depth: float, height: float, corner_radius: float, **kwargs) -> Mesh:
    """Thin rounded plate with sharp top and bottom edges, for screen glass, decals and labels."""
    return rounded_slab(width, depth, height, corner_radius, 0.0, **kwargs)


# --------------------------------------------------------------------------- rounded box

def rounded_box(width: float, depth: float, height: float, radius: float, segments: int = 8) -> Mesh:
    """Box with every edge and corner rounded to the same radius, centred on the origin, all quads.

    Built by laying grid lines on a box, clamping each point to the inner box and pushing it out by
    the radius along the difference, which is also the exact normal. Segment angles are equal along
    the edges. `segments` is per 90 degrees and must be even.
    """
    if segments < 2 or segments % 2:
        raise ValueError("segments must be an even number, 2 or more")
    if radius <= 0 or 2 * radius >= min(width, depth, height) - 1e-9:
        raise ValueError("radius must be positive and less than half the smallest dimension")
    half = (width / 2, depth / 2, height / 2)
    offsets = [radius * math.tan(math.radians(90 * i / segments)) for i in range(segments // 2 + 1)]

    def lines(h):
        inner = h - radius
        upper = [inner + o for o in offsets]
        upper[-1] = h
        return [-v for v in reversed(upper)] + upper

    axes = [lines(h) for h in half]
    mesh = Mesh()
    index: dict[tuple[int, int, int], int] = {}
    normal_of: dict[int, Vec3] = {}

    def vertex(key):
        if key not in index:
            p = [axes[a][key[a]] for a in range(3)]
            c = [max(-(half[a] - radius), min(half[a] - radius, p[a])) for a in range(3)]
            d = [p[a] - c[a] for a in range(3)]
            length = math.sqrt(sum(v * v for v in d))
            n = tuple(v / length for v in d)
            index[key] = mesh.add_vertex(tuple(c[a] + radius * n[a] for a in range(3)))
            normal_of[index[key]] = n
        return index[key]

    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for side in (0, len(axes[axis]) - 1):
            for i in range(len(axes[u]) - 1):
                for j in range(len(axes[v]) - 1):
                    quad = []
                    for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        key = [0, 0, 0]
                        key[axis], key[u], key[v] = side, i + di, j + dj
                        quad.append(vertex(tuple(key)))
                    if side == 0:
                        quad.reverse()
                    mesh.add_face(quad, [normal_of[q] for q in quad])
    return mesh


# --------------------------------------------------------------------------- lathe

def lathe(profile: list[tuple[float, float, float, float]], segments: int = 64,
          radius_scale=None, cap_bottom: bool = True, cap_top: bool = True, closed: bool = False) -> Mesh:
    """Revolve a profile about Z. Each profile entry is (radius, z, normal_radial, normal_z),
    listed bottom to top. Repeat a point with another normal for a crease.

    `radius_scale(profile_index, segment_index)` may return a factor for knurls and flutes; the
    normals are then left to the caller's shading settings. Ends are closed with n-gons, which are
    flat by construction; end radii must be positive. With `closed=True` the last ring joins the
    first and there are no caps: list the section counter-clockwise in the (radius, z) half-plane
    to make a ring such as a button bezel.
    """
    if segments < 3:
        raise ValueError("segments must be at least 3")
    if any(p[0] <= 0 for p in profile):
        raise ValueError("profile radii must be positive (the axis is closed with a flat face)")
    mesh = Mesh()
    rings, normals, previous = [], [], None
    for k, (r, z, nr, nz) in enumerate(profile):
        angles = [2 * math.pi * i / segments for i in range(segments)]
        if previous and math.isclose(r, previous[0], abs_tol=1e-12) and math.isclose(z, previous[1], abs_tol=1e-12):
            ring = rings[-1]                                    # crease: share vertices, new normals
        elif closed and k and math.isclose(r, profile[0][0], abs_tol=1e-12) \
                and math.isclose(z, profile[0][1], abs_tol=1e-12):
            ring = rings[0]                                     # the section has closed on itself
        else:
            ring = []
            for i, a in enumerate(angles):
                scale = radius_scale(k, i) if radius_scale else 1.0
                ring.append(mesh.add_vertex((r * scale * math.cos(a), r * scale * math.sin(a), z)))
        length = math.hypot(nr, nz)
        rings.append(ring)
        normals.append([(math.cos(a) * nr / length, math.sin(a) * nr / length, nz / length) for a in angles])
        previous = (r, z)
    for k in range(len(rings) - 1):
        low, high = rings[k], rings[k + 1]
        if low is high:
            continue
        for i in range(segments):
            j = (i + 1) % segments
            mesh.add_face((low[i], low[j], high[j], high[i]),
                          (normals[k][i], normals[k][j], normals[k + 1][j], normals[k + 1][i]))
    if closed:
        low, high = rings[-1], rings[0]
        if low is not high:
            for i in range(segments):
                j = (i + 1) % segments
                mesh.add_face((low[i], low[j], high[j], high[i]),
                              (normals[-1][i], normals[-1][j], normals[0][j], normals[0][i]))
        return mesh
    if cap_bottom:
        mesh.add_face(rings[0][::-1], [(0.0, 0.0, -1.0)] * segments)
    if cap_top:
        mesh.add_face(rings[-1], [(0.0, 0.0, 1.0)] * segments)
    return mesh


def disc_profile(radius: float, height: float, edge: float, edge_segments: int = 4,
                 dish: float = 0.0, dish_steps: int = 5):
    """Lathe profile of a button cap or knob: chamfer-free filleted cylinder, optional dished top.

    `dish` is the depth at the centre of a spherical hollow inside the top fillet.
    """
    if not 0 < edge < min(radius, height / 2):
        raise ValueError("edge radius must be positive, below the radius and below half the height")
    out = []
    for i in range(edge_segments + 1):
        a = math.pi / 2 * i / edge_segments
        out.append((radius - edge * (1 - math.sin(a)), edge * (1 - math.cos(a)), math.sin(a), -math.cos(a)))
    for i in range(edge_segments + 1):
        a = math.pi / 2 * i / edge_segments
        out.append((radius - edge * (1 - math.cos(a)), height - edge * (1 - math.sin(a)), math.cos(a), math.sin(a)))
    if dish > 0:
        rim = (radius - edge) * 0.92
        if dish >= min(rim, height):
            raise ValueError("dish is deeper than the cap allows")
        sphere = (rim * rim + dish * dish) / (2 * dish)
        out.append((rim, height, 0.0, 1.0))
        out.append((rim, height, -rim / sphere, math.sqrt(1 - (rim / sphere) ** 2)))
        for i in range(1, dish_steps + 1):
            r = rim * (1 - i / (dish_steps + 1))
            z = height - dish + (sphere - math.sqrt(sphere * sphere - r * r))
            out.append((r, z, -r / sphere, math.sqrt(1 - (r / sphere) ** 2)))
    return out


def knurl_teeth(diameter: float, pitch: float) -> int:
    """Whole number of straight-knurl teeth closest to the requested circumferential pitch."""
    return max(3, round(math.pi * diameter / pitch))


# --------------------------------------------------------------------------- layout

def key_layout(rows: list[list[float]], width: float, depth: float, gap: float,
               row_heights: list[float] | None = None) -> list[dict]:
    """Place keys given as rows of unit widths (top row first) inside a width x depth area.

    Every row is stretched to the full width. Returns centre x, y and size per key, origin at the
    middle of the area, +Y towards the top row.
    """
    if not rows or any(not r for r in rows):
        raise ValueError("every keyboard row needs at least one key")
    heights = row_heights or [1.0] * len(rows)
    if len(heights) != len(rows):
        raise ValueError("row_heights must match the number of rows")
    unit_h = (depth - gap * (len(rows) - 1)) / sum(heights)
    keys, top = [], depth / 2
    for row_index, (row, h) in enumerate(zip(rows, heights)):
        unit_w = (width - gap * (len(row) - 1)) / sum(row)
        left = -width / 2
        for column, units in enumerate(row):
            w, d = unit_w * units, unit_h * h
            if w <= 0 or d <= 0:
                raise ValueError("gap is too large for this layout")
            keys.append({"row": row_index, "column": column, "x": left + w / 2, "y": top - d / 2,
                         "width": w, "depth": d})
            left += w + gap
        top -= unit_h * h + gap
    return keys


# --------------------------------------------------------------------------- CLI

def advise(radius: float, distance: float, focal: float, res_x: int, sensor: float,
           source: float, view: float, error_px: float) -> dict:
    ppm = pixels_per_metre(distance, focal, res_x, sensor)
    segments = segments_for_error(radius, ppm, error_px)
    width = highlight_width(radius, source, view) * ppm
    return {
        "pixels_per_mm": round(ppm / 1000, 3),
        "radius_px": round(radius * ppm, 2),
        "segments_per_90deg": segments,
        "silhouette_error_px": round(chord_sag(radius, segments) * ppm, 3),
        "highlight_width_px": round(width, 2),
        "radius_mm_for_2px_highlight": round(radius_for_highlight(2.0, ppm, source, view) * 1000, 3),
        "verdict": ("highlight under 1 px: it will flicker or vanish; enlarge the radius or the light" if width < 1
                    else "highlight 1 to 2 px: fine for stills, may shimmer in motion" if width < 2
                    else "highlight reads as a line"),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Bevel sizing calculator for a given shot.")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("advise", help="segments and highlight width for one edge radius")
    a.add_argument("--radius", type=float, required=True, help="edge radius in metres")
    a.add_argument("--distance", type=float, required=True, help="camera to edge distance in metres")
    a.add_argument("--focal", type=float, default=85.0, help="focal length in mm (default 85)")
    a.add_argument("--sensor", type=float, default=36.0, help="sensor width in mm (default 36)")
    a.add_argument("--res-x", type=int, default=1920, help="horizontal resolution in pixels")
    a.add_argument("--source-deg", type=float, default=20.0, help="angular size of the key softbox in degrees")
    a.add_argument("--view-deg", type=float, default=45.0, help="angle between view direction and highlight normal")
    a.add_argument("--max-error-px", type=float, default=0.25, help="allowed silhouette error in pixels")
    args = parser.parse_args(argv)
    try:
        report = advise(args.radius, args.distance, args.focal, args.res_x, args.sensor,
                        args.source_deg, args.view_deg, args.max_error_px)
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
