"""Integration tests that need Blender. They skip when none is found.

Blender is located through BLENDER_CMD (a full command line, for a wrapper), then BLENDER (path to
the executable), then `blender` on PATH.
"""
import json
import os
import shlex
import shutil
import subprocess

import pytest

from conftest import ROOT


def blender_command():
    if os.environ.get("BLENDER_CMD"):
        return shlex.split(os.environ["BLENDER_CMD"])
    path = os.environ.get("BLENDER") or shutil.which("blender")
    return [path, "-b"] if path else None


pytestmark = pytest.mark.skipif(blender_command() is None, reason="Blender not found")


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    out = tmp_path_factory.mktemp("blender") / "results.json"
    command = blender_command() + ["--factory-startup", "--python-exit-code", "1", "--python",
                                   str(ROOT / "tests" / "blender_checks.py"), "--", str(out)]
    done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=3000)
    assert done.returncode == 0 and out.is_file(), done.stdout[-4000:] + done.stderr[-4000:]
    return json.loads(out.read_text(encoding="utf-8"))


def test_every_generator_passes_the_hygiene_gate(measured):
    assert set(measured["models"]) == {"slab", "phone", "laptop", "buttons", "dial"}
    for name, result in measured["models"].items():
        assert result["errors"] == 0 and result["warnings"] == 0, name


def test_closed_lid_does_not_touch_the_keys(measured):
    assert measured["closed_lid_clearance_m"] > 0


def test_lid_never_enters_the_base(measured):
    assert set(measured["lid_base_crossings"].values()) == {0}
    assert measured["closed_laptop_depth_m"] == pytest.approx(0.221, abs=2e-5)


def test_apply_scale_spares_linked_objects_and_children(measured):
    assert measured["scaled_size"] == pytest.approx([0.14, 0.15, 0.008], rel=1e-4)
    assert measured["twin_size"] == pytest.approx([0.07, 0.15, 0.008], rel=1e-4)
    assert measured["child_shift"] < 1e-7
    assert measured["scaled_flat_drift_deg"] < 0.1 and measured["mirrored_flat_drift_deg"] < 0.1
    assert measured["mirrored_custom_codes"] == []


def test_unapplied_scale_distorts_a_bevel(measured):
    assert measured["scaled_bevel_m"] == pytest.approx([0.006, 0.002], rel=1e-3)


def test_screen_uvs_are_upright(measured):
    assert measured["laptop_uv_up"] > 0.9
    assert measured["laptop_uv_right"] > 0.9


def test_transform_faults(measured):
    assert measured["unapplied_scale"] == ["unapplied_scale"]
    assert measured["after_apply"] == []
    assert "negative_scale" in measured["mirrored"]
    assert measured["mirrored_applied"] == []
    assert measured["holed"] == ["boundary_edge"]


def test_bmesh_helpers(measured):
    assert measured["bevel_codes"] == [] and measured["bevel_new_faces"] > 0
    assert measured["ring_edges"] == 4 and measured["cut_counts"] == [16, 14]


def test_bevel_width_types(measured):
    s = measured["setback_m"]
    assert s["OFFSET"] == pytest.approx(0.002, rel=1e-4)
    assert s["WIDTH"] == pytest.approx(0.002 / 2 ** 0.5, rel=1e-4)
    assert s["DEPTH"] == pytest.approx(0.002 * 2 ** 0.5, rel=1e-4)


def test_boolean_solvers_on_flush_faces(measured):
    for solver in ("EXACT", "MANIFOLD"):
        assert measured["booleans"][solver]["codes"] == []
        assert measured["booleans"][solver]["mesh_name"] == "target"
        assert measured["booleans"][solver]["volume_mm3"] == pytest.approx(7750, rel=1e-4)
    assert "non_manifold_edge" in measured["booleans"]["FLOAT"]["codes"]


def test_shading(measured):
    drift = measured["flat_face_drift_deg"]
    assert drift["plain"] > 5 and drift["harden"] < 0.1 and drift["weighted"] < 3
    assert measured["custom_normal_error_deg"] < 0.1


def test_glb_keeps_metres(measured):
    assert measured["glb_body_size_m"] == pytest.approx([0.0078, 0.0716, 0.1476], rel=1e-3)


def test_curve_sweep(measured):
    assert measured["cable_codes"] == [] and measured["loop_codes"] == []
    assert "duplicate_vertex" in measured["raw_curve_codes"]
    assert "self_intersection" in measured["folded_codes"]
