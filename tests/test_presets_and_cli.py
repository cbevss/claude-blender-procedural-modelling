import dataclasses
import json
import subprocess
import sys

import pytest

import generators
import meshcheck
import turnaround
from conftest import ROOT

PRESETS = sorted(p for p in (ROOT / "templates").glob("*.json")
                 if p.name not in ("preset.schema.json", "hygiene-profile.json"))


def test_there_are_presets():
    assert {p.stem for p in PRESETS} == {"phone", "laptop", "dial", "slab"}


@pytest.mark.parametrize("path", PRESETS, ids=lambda p: p.stem)
def test_preset_builds_valid_parameters(path):
    model, params = generators.load_preset(path)
    generators.make_params(model, params)


def test_schema_lists_exactly_the_generator_parameters():
    schema = json.loads((ROOT / "templates" / "preset.schema.json").read_text(encoding="utf-8"))
    listed = {rule["if"]["properties"]["model"]["const"]:
              set(rule["then"]["properties"]["params"]["properties"]) for rule in schema["allOf"]}
    assert listed == {name: {f.name for f in dataclasses.fields(cls)} for name, cls in generators.MODELS.items()}


def test_hygiene_template_matches_defaults():
    assert meshcheck.load_profile(str(ROOT / "templates" / "hygiene-profile.json")) == meshcheck.DEFAULTS


@pytest.mark.parametrize("model, bad", [
    ("phone", {"widht": 0.07}), ("phone", {"width": "wide"}), ("phone", {"ports": 1}),
    ("phone", {"corner_radius": 0.003}), ("phone", {"button_width": 0.006}),
    ("laptop", {"open_angle": 200}), ("dial", {"knurl_depth": 0.02}), ("teapot", {}),
    ("slab", {"edge_radius": 0.007}), ("slab", {"corner_radius": 0.05}), ("slab", {"corner_segments": 5}),
    ("slab", {"edge_radius": -0.001}), ("slab", {"edge_segments": 0}),
    ("phone", {"bump_size": 0.08}), ("phone", {"bump_height": 0.0004}), ("phone", {"glass_gap": -0.001}),
    ("phone", {"width": 0.03}), ("phone", {"glass_recess": 0.00001}),
    ("laptop", {"rows": []}), ("laptop", {"rows": [["a"]]}), ("laptop", {"key_gap": 0.05}),
    ("laptop", {"edge_radius": 0.0025}), ("laptop", {"depth": 0.15}), ("laptop", {"hinge_radius": 0.006}),
    ("buttons", {"edge_radius": 0.003}), ("buttons", {"spacing": 0.005}),
    ("dial", {"knurl_depth": -0.001}), ("dial", {"dish": 0.02}),
])
def test_bad_parameters_are_refused(model, bad):
    with pytest.raises(ValueError):
        generators.make_params(model, bad)


@pytest.mark.parametrize("name", ["phone_body_meshes", "dial", "ring"])
def test_pure_part_meshes_are_clean(name):
    if name == "phone_body_meshes":
        meshes = list(generators.phone_body_meshes(generators.make_params("phone")).values())
    elif name == "dial":
        meshes = [generators.dial_mesh(generators.make_params("dial"))]
    else:
        meshes = [generators.bezel_ring(0.007, 0.009, 0.0015, 0.0005, 48)]
    for mesh in meshes:
        report = meshcheck.analyse(mesh.vertices, mesh.faces)
        assert [i for i in report["issues"] if i["severity"] != "info"] == []
        assert mesh.volume() > 0


def test_laptop_shells_end_at_the_hinge_axis():
    p = generators.make_params("laptop")
    layout = generators.laptop_layout(p)
    assert layout["axis_y"] + p.hinge_radius == pytest.approx(p.depth / 2)
    assert layout["centre_y"] - layout["shell_d"] / 2 == pytest.approx(-p.depth / 2)


def test_parse_set_and_views():
    assert generators.parse_set(["depth=0.008", "ports=false"]) == {"depth": 0.008, "ports": False}
    with pytest.raises(ValueError):
        generators.parse_set(["depth"])
    assert turnaround.parse_views("-35:32,0:88") == [(-35.0, 32.0), (0.0, 88.0)]
    with pytest.raises(ValueError):
        turnaround.parse_views("0:90")


@pytest.mark.parametrize("script", ["procgeo", "meshcheck", "bmesh_utils", "generators", "studio", "turnaround"])
def test_help_exits_zero_without_blender(script):
    done = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / f"{script}.py"), "--help"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout.lower()


def test_generator_cli_without_blender(capsys):
    assert generators.main(["--list"]) == 0
    assert generators.main(["--model", "phone"]) == 2
    capsys.readouterr()
