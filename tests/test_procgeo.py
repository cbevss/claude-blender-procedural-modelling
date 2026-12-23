import math

import pytest

import meshcheck
import procgeo as pg


def codes(mesh, **settings):
    report = meshcheck.analyse(mesh.vertices, mesh.faces, settings=settings)
    return {i["code"] for i in report["issues"] if i["severity"] != "info"}


def corner_normal_disagreement(mesh):
    """Largest angle between a corner normal and its face normal, degrees."""
    worst = 0.0
    for face, normals in zip(mesh.faces, mesh.normals):
        n = meshcheck._newell([mesh.vertices[i] for i in face])
        length = math.sqrt(sum(c * c for c in n))
        for corner in normals:
            dot = sum(a * b for a, b in zip(n, corner)) / length
            worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, dot)))))
    return worst


def test_chord_sag_known_value():
    # one segment over 90 degrees of a unit circle: 1 - cos(45 degrees)
    assert pg.chord_sag(1.0, 1) == pytest.approx(1 - math.cos(math.pi / 4))


def test_segments_for_error_is_the_smallest_that_passes():
    ppm = pg.pixels_per_metre(0.45, 85, 1920)
    n = pg.segments_for_error(0.0008, ppm, 0.25)
    assert pg.chord_sag(0.0008, n) * ppm <= 0.25 < pg.chord_sag(0.0008, n - 1) * ppm


def test_pixels_per_metre():
    assert pg.pixels_per_metre(1.0, 36, 1920) == pytest.approx(1920)


def test_highlight_width_scales_linearly_and_with_cosine():
    base = pg.highlight_width(0.001, 20, 0)
    assert base == pytest.approx(2 * 0.001 * math.sin(math.radians(5)))
    assert pg.highlight_width(0.002, 20, 0) == pytest.approx(2 * base)
    assert pg.highlight_width(0.001, 20, 60) == pytest.approx(base * 0.5)


def test_radius_for_highlight_inverts_highlight_width():
    r = pg.radius_for_highlight(2.0, 5000, 20, 45)
    assert pg.highlight_width(r, 20, 45) * 5000 == pytest.approx(2.0)


def test_source_angle():
    assert pg.source_angle(2.0, 1.0) == pytest.approx(90.0)


def test_squircle_extent_keeps_the_diagonal_point():
    r = 0.01
    assert pg.squircle_extent(r, 2) == pytest.approx(r)
    e = pg.squircle_extent(r, 4)
    assert e * (1 - 2 ** -0.25) == pytest.approx(r * (1 - 2 ** -0.5))
    assert e / r == pytest.approx(1.841, abs=0.001)


def test_min_curvature_radius_matches_numeric_estimate():
    r, n = 0.01, 4.0
    e = pg.squircle_extent(r, n)
    d, h = math.pi / 4, 1e-4

    def p(t):
        return e * math.cos(t) ** (2 / n), e * math.sin(t) ** (2 / n)

    a, b, c = p(d - h), p(d), p(d + h)
    area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
    circum = math.dist(a, b) * math.dist(b, c) * math.dist(a, c) / (4 * area)
    assert pg.min_curvature_radius(r, n) == pytest.approx(circum, rel=1e-3)


@pytest.mark.parametrize("exponent", [2.0, 4.0])
def test_slab_is_clean_all_quads_and_exact_size(exponent):
    mesh = pg.rounded_slab(0.07, 0.15, 0.008, 0.012, 0.002, exponent=exponent)
    assert codes(mesh) == set()
    assert all(len(f) == 4 for f in mesh.faces)
    assert mesh.size() == pytest.approx((0.07, 0.15, 0.008))
    assert mesh.volume() > 0
    assert corner_normal_disagreement(mesh) < 20


def test_sharp_slab_volume_matches_analytic_area():
    w, d, h, r, s = 0.1, 0.06, 0.01, 0.01, 64
    mesh = pg.rounded_slab(w, d, h, r, 0.0, corner_segments=s)
    polygon_corner = 4 * 0.5 * s * r * r * math.sin(math.pi / 2 / s)
    area = w * d - 4 * r * r + polygon_corner
    assert mesh.volume() == pytest.approx(area * h, rel=1e-9)
    assert codes(mesh) == set()


def test_recessed_slab_loses_the_recess_volume():
    full = pg.rounded_slab(0.07, 0.15, 0.008, 0.012, 0.002)
    sunk = pg.recessed_slab(0.07, 0.15, 0.008, 0.012, 0.002, 0.002, 0.001)
    assert codes(sunk) == set()
    removed = full.volume() - sunk.volume()
    assert removed == pytest.approx((0.07 - 0.008) * (0.15 - 0.008) * 0.001, rel=0.02)


def test_full_round_side_has_no_zero_height_band():
    assert codes(pg.rounded_slab(0.07, 0.15, 0.004, 0.01, 0.002)) == set()


def test_ngon_caps():
    mesh = pg.rounded_slab(0.07, 0.15, 0.008, 0.01, 0.001, cap="ngon")
    assert codes(mesh) == set()
    assert sum(1 for f in mesh.faces if len(f) > 4) == 2


def test_rounded_box_surface_is_exact():
    w, d, h, r = 0.1, 0.06, 0.03, 0.005
    mesh = pg.rounded_box(w, d, h, r, 8)
    assert codes(mesh) <= set()
    for v, in zip(mesh.vertices):
        clamped = [max(-(s / 2 - r), min(s / 2 - r, c)) for c, s in zip(v, (w, d, h))]
        assert math.dist(v, clamped) == pytest.approx(r)
    assert mesh.size() == pytest.approx((w, d, h))


@pytest.mark.parametrize("kwargs", [
    dict(corner_segments=7),
    dict(edge_radius=0.012),            # larger than the corner radius: offset would self-intersect
    dict(edge_radius=0.005),            # top and bottom together exceed the height
    dict(corner_radius=0.04),           # no straight side left
])
def test_impossible_slabs_are_refused(kwargs):
    params = dict(width=0.07, depth=0.15, height=0.008, corner_radius=0.01, edge_radius=0.001)
    params.update(kwargs)
    with pytest.raises(ValueError):
        pg.rounded_slab(**params)


def test_lathe_and_closed_ring_are_manifold():
    cap = pg.lathe(pg.disc_profile(0.006, 0.003, 0.0006, dish=0.0004), 48)
    assert codes(cap) == set() and cap.volume() > 0
    ring = pg.lathe([(0.008, 0, 0, -1), (0.01, 0, 0, -1), (0.01, 0, 1, 0), (0.01, 0.002, 1, 0),
                     (0.01, 0.002, 0, 1), (0.008, 0.002, 0, 1), (0.008, 0.002, -1, 0), (0.008, 0, -1, 0),
                     (0.008, 0, 0, -1)], 48, closed=True)
    assert codes(ring) == set()
    area = 48 / 2 * math.sin(2 * math.pi / 48) * (0.01 ** 2 - 0.008 ** 2)
    assert ring.volume() == pytest.approx(area * 0.002, rel=1e-6)


def test_key_layout_fills_the_area_without_overlap():
    keys = pg.key_layout([[1, 1, 2], [1.5, 1, 1.5]], 0.1, 0.04, 0.002)
    assert len(keys) == 6
    for row in (0, 1):
        items = [k for k in keys if k["row"] == row]
        assert items[0]["x"] - items[0]["width"] / 2 == pytest.approx(-0.05)
        assert items[-1]["x"] + items[-1]["width"] / 2 == pytest.approx(0.05)
        for a, b in zip(items, items[1:]):
            assert b["x"] - b["width"] / 2 - (a["x"] + a["width"] / 2) == pytest.approx(0.002)


def test_knurl_teeth():
    assert pg.knurl_teeth(0.032, 0.0016) == 63


def test_advise_command(capsys):
    assert pg.main(["advise", "--radius", "0.0008", "--distance", "0.45"]) == 0
    assert '"segments_per_90deg": 4' in capsys.readouterr().out
    assert pg.main(["advise", "--radius", "0.001", "--distance", "0"]) == 2
