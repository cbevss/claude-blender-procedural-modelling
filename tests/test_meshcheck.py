"""The checker against deliberately broken meshes."""
import json

import pytest

import meshcheck

V = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
F = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def codes(vertices=V, faces=F, edges=(), **settings):
    report = meshcheck.analyse(vertices, faces, edges, settings)
    return {i["code"]: i for i in report["issues"]}


def test_clean_cube():
    assert codes() == {}


def test_hole():
    found = codes(faces=F[:-1])
    assert found["boundary_edge"]["count"] == 4 and found["boundary_edge"]["severity"] == "error"
    assert codes(faces=F[:-1], allow_open=True)["boundary_edge"]["severity"] == "warning"


def test_one_flipped_face():
    faces = [F[0][::-1]] + F[1:]
    assert codes(faces=faces)["inconsistent_winding"]["count"] == 4


def test_inside_out_shell():
    found = codes(faces=[f[::-1] for f in F])
    assert set(found) == {"inverted_shell"}


def test_inverted_shell_far_from_origin_is_still_found():
    moved = [(x + 500, y - 300, z + 90) for x, y, z in V]
    assert codes(moved) == {}
    assert "inverted_shell" in codes(moved, [f[::-1] for f in F])


def test_three_faces_on_one_edge():
    vertices = V + [(0.5, -1, 0.5), (0.5, -1, 1.5)]
    found = codes(vertices, F + [(0, 1, 8)])
    assert "non_manifold_edge" in found


def test_bowtie_vertex():
    vertices = V + [(2, 2, 2), (3, 2, 2), (2, 3, 2), (2, 2, 3)]
    second = [(6, 9, 8), (6, 8, 11), (6, 11, 9), (8, 9, 11)]
    found = codes(vertices[:8] + vertices[8:], F + second)
    assert found["non_manifold_vertex"]["examples"] == [6]


def test_unmerged_seam():
    vertices = V + [(1.0000001, 1, 1)]
    faces = [F[0], (4, 5, 8, 7)] + F[2:]
    found = codes(vertices, faces)
    assert found["duplicate_vertex"]["count"] == 1 and "boundary_edge" in found


def test_loose_vertex_and_edge():
    found = codes(V + [(5, 5, 5), (6, 5, 5), (9, 9, 9)], edges=[(8, 9)])
    assert found["loose_edge"]["count"] == 1
    assert found["loose_vertex"]["examples"] == [10]


def test_duplicate_face():
    assert "duplicate_face" in codes(faces=F + [F[0]])


def test_zero_area_face():
    vertices = V + [(0.5, 0, 0)]
    assert "zero_area_face" in codes(vertices, F + [(0, 8, 1)])


def test_ngon_policies():
    flat = [(0, 0, 0), (2, 0, 0), (2, 1, 0), (1, 2, 0), (0, 1, 0)]
    bent = flat[:4] + [(0, 1, 0.1)]
    face = [(0, 1, 2, 3, 4)]
    assert "non_planar_ngon" not in codes(flat, face, allow_open=True)
    assert codes(bent, face)["non_planar_ngon"]["severity"] == "warning"
    assert codes(flat, face, ngon_policy="forbid")["ngon"]["severity"] == "error"
    assert "non_planar_ngon" not in codes(bent, face, ngon_policy="allow")


def test_transform_issues():
    def found(scale, det, size=(0.1, 0.1, 0.1)):
        return {i["code"] for i in meshcheck.transform_issues(scale, det, size)}

    assert found((1, 1, 1), 1) == set()
    assert found((2, 1, 1), 2) == {"unapplied_scale"}
    assert found((-1, 1, 1), -1) == {"negative_scale"}
    assert found((1, 1, 1), 1, (0.0716, 0.1476, 0.0078)) == set()
    assert found((1, 1, 1), 1, (71.6, 147.6, 7.8)) == {"suspect_units"}


def test_invalid_face_index():
    with pytest.raises(ValueError):
        meshcheck.analyse(V, [(0, 1, 99)])


def write_obj(path, faces):
    lines = [f"v {x} {y} {z}" for x, y, z in V] + ["f " + " ".join(str(i + 1) for i in f) for f in faces]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_cli_exit_codes_and_report(tmp_path, capsys):
    good, holed = tmp_path / "good.obj", tmp_path / "holed.obj"
    write_obj(good, F)
    write_obj(holed, F[:-1])
    assert meshcheck.main([str(good)]) == 0
    assert meshcheck.main([str(holed), "--report", str(tmp_path / "r.json")]) == 1
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["errors"] == 1
    assert meshcheck.main([str(holed), "--allow-open"]) == 0
    assert meshcheck.main([str(holed), "--allow-open", "--strict"]) == 1
    assert meshcheck.main([str(tmp_path / "missing.obj")]) == 2
    capsys.readouterr()


def test_obj_negative_indices_and_slashes():
    text = "v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3/1/1 -2/2/1 -1/3/1\n"
    vertices, faces, _ = meshcheck.read_obj(text)
    assert faces == [(0, 1, 2)] and len(vertices) == 3


def test_profile_rejects_unknown_keys(tmp_path):
    path = tmp_path / "p.json"
    path.write_text('{"merge_distanse": 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        meshcheck.load_profile(str(path))
