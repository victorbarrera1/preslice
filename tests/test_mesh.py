import pytest

from preslice import mesh
from tests.shapes import ascii_stl, binary_stl, box, write_3mf


def test_box_volume_area_and_size():
    stats = mesh.measure(box(20, 10, 5))
    assert stats.volume_mm3 == pytest.approx(1000)
    assert stats.area_mm2 == pytest.approx(2 * (200 + 100 + 50))
    assert stats.size_mm == pytest.approx((20, 10, 5))
    assert stats.triangles == 12
    assert stats.volume_cm3 == pytest.approx(1)
    assert stats.height_mm == pytest.approx(5)
    assert stats.flat_area_mm2 == pytest.approx(400)
    assert stats.side_area_mm2 == pytest.approx(300)


def test_volume_does_not_depend_on_position_or_winding():
    shifted = mesh.measure(box(10, 10, 10, origin=(50, -30, 7)))
    flipped = mesh.measure([(a, c, b) for a, b, c in box(10, 10, 10)])
    assert shifted.volume_mm3 == pytest.approx(1000)
    assert flipped.volume_mm3 == pytest.approx(1000)


def test_binary_and_ascii_stl(tmp_path):
    (tmp_path / "b.stl").write_bytes(binary_stl(box(10, 20, 30)))
    (tmp_path / "a.stl").write_text(ascii_stl(box(10, 20, 30)))
    for name in ("a.stl", "b.stl"):
        assert mesh.load(tmp_path / name).volume_mm3 == pytest.approx(6000, rel=1e-5)


def test_binary_stl_whose_header_starts_with_solid(tmp_path):
    data = b"solid but binary".ljust(80) + binary_stl(box(10, 10, 10))[80:]
    (tmp_path / "x.stl").write_bytes(data)
    assert mesh.load(tmp_path / "x.stl").volume_mm3 == pytest.approx(1000)


def test_3mf_with_transform_scales_the_mesh(tmp_path):
    path = write_3mf(tmp_path / "m.3mf", box(10, 10, 10), transform="2 0 0 0 2 0 0 0 2 5 5 0")
    stats = mesh.load(path)
    assert stats.volume_mm3 == pytest.approx(8000)
    assert stats.size_mm == pytest.approx((20, 20, 20))


def test_3mf_with_components_in_another_part(tmp_path):
    path = write_3mf(tmp_path / "plate.gcode.3mf", box(10, 10, 10), split=True)
    assert mesh.load(path).volume_mm3 == pytest.approx(1000)


def test_3mf_rotation_moves_height(tmp_path):
    # rotate 90 degrees around X: a 10x10x40 bar lies down and is 10 mm tall
    path = write_3mf(tmp_path / "r.3mf", box(10, 10, 40), transform="1 0 0 0 0 1 0 -1 0 0 0 0")
    assert mesh.load(path).height_mm == pytest.approx(10)


def test_rejects_other_formats_and_broken_files(tmp_path):
    (tmp_path / "a.obj").write_text("v 0 0 0")
    (tmp_path / "b.stl").write_bytes(b"\x00\x01garbage")
    (tmp_path / "c.3mf").write_bytes(b"not a zip")
    for name in ("a.obj", "b.stl", "c.3mf"):
        with pytest.raises(mesh.MeshError):
            mesh.load(tmp_path / name)


def test_a_thin_slab_is_mostly_flat_surface():
    slab = mesh.measure(box(100, 100, 2))
    assert slab.flat_area_mm2 / slab.area_mm2 > 0.95
