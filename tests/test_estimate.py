import pytest

from preslice import mesh
from preslice.estimate import (
    UNCALIBRATED_ERROR,
    Calibration,
    Geometry,
    Sample,
    Settings,
    baseline,
    solve,
    uncalibrated,
)
from tests.shapes import box

SIZES = [(20, 20, 20), (40, 40, 40), (80, 50, 3), (120, 15, 10), (15, 15, 80), (30, 30, 10),
         (60, 20, 20), (10, 10, 50), (50, 50, 5), (25, 25, 25), (70, 10, 30), (35, 35, 35)]  # fmt: skip


def law(geo: Geometry) -> tuple[float, float]:
    """A made-up printer whose weight and time are exactly linear in the geometry."""
    grams = 0.07 * geo.flat_cm2 + 0.09 * geo.side_cm2 + 0.19 * geo.volume_cm3 + 0.3
    seconds = 30 * geo.flat_cm2 + 33 * geo.side_cm2 + 20 * geo.volume_cm3 + 5 * geo.height_mm + 60
    return grams, seconds


def sample(size, name=None, rule=law):
    geo = Geometry.of(mesh.measure(box(*size)))
    return Sample(name or "x".join(map(str, size)), geo, *rule(geo))


def test_solve_recovers_exact_coefficients():
    rows = [[1, x, x * x] for x in range(6)]
    ys = [2 + 3 * x - 0.5 * x * x for x in range(6)]
    assert solve(rows, ys, ridge=0) == pytest.approx([2, 3, -0.5], abs=1e-9)
    assert solve(rows, ys) == pytest.approx([2, 3, -0.5], abs=1e-2)


def test_baseline_grows_with_volume_and_is_positive():
    small = baseline(Geometry.of(mesh.measure(box(20, 20, 20))))
    big = baseline(Geometry.of(mesh.measure(box(40, 40, 40))))
    assert 0 < small[0] < big[0]
    assert 0 < small[1] < big[1]


def test_baseline_never_extrudes_more_than_the_solid_part():
    geo = Geometry.of(mesh.measure(box(100, 100, 0.6)))
    grams, _ = baseline(geo, Settings(skirt_grams=0))
    assert grams <= geo.volume_cm3 * Settings().density + 1e-9


def test_uncalibrated_estimate_says_so():
    est = uncalibrated().predict(mesh.measure(box(20, 20, 20)))
    assert est.method == "uncalibrated"
    assert est.samples == 0
    assert est.grams_band == UNCALIBRATED_ERROR


def test_enough_samples_fit_the_printer_exactly():
    cal = Calibration("law")
    for size in SIZES:
        cal.add(sample(size))
    cal.fit()
    assert cal.grams_model.method == "fitted"
    assert cal.time_model.method == "fitted"
    assert cal.grams_model.error < 1e-3
    est = cal.predict(mesh.measure(box(45, 30, 15)))
    grams, seconds = law(Geometry.of(mesh.measure(box(45, 30, 15))))
    assert est.grams == pytest.approx(grams, rel=1e-3)
    assert est.seconds == pytest.approx(seconds, rel=1e-3)
    assert est.in_range


def test_few_samples_scale_the_physical_model():
    def double(geo):
        grams, seconds = baseline(geo)
        return 2 * grams, 2 * seconds

    cal = Calibration("few")
    for size in SIZES[:3]:
        cal.add(sample(size, rule=double))
    cal.fit()
    assert cal.grams_model.method == "scaled"
    assert cal.grams_model.coef[0] == pytest.approx(2)
    assert cal.grams_model.error == pytest.approx(0, abs=1e-9)


def test_one_sample_gets_a_wide_band():
    cal = Calibration("one")
    cal.add(sample(SIZES[0]))
    cal.fit()
    est = cal.predict(mesh.measure(box(20, 20, 20)))
    assert est.method == "scaled"
    assert est.grams_band == pytest.approx(0.20)


def test_parts_far_outside_the_history_get_a_wider_band():
    cal = Calibration("law")
    for size in SIZES:
        cal.add(sample(size))
    cal.fit()
    est = cal.predict(mesh.measure(box(200, 200, 150)))
    assert not est.in_range
    assert est.grams_band >= 0.15


def test_noisy_history_reports_its_error():
    cal = Calibration("noisy")
    for i, size in enumerate(SIZES):
        noise = 1.1 if i % 2 else 0.9
        cal.add(sample(size, rule=lambda g, n=noise: (law(g)[0] * n, law(g)[1] * n)))
    cal.fit()
    assert 0.05 < cal.grams_model.error < 0.3
    assert cal.grams_model.worst >= cal.grams_model.error


def test_adding_a_sample_with_the_same_name_replaces_it():
    cal = Calibration("dup")
    cal.add(sample(SIZES[0], name="a"))
    cal.add(sample(SIZES[1], name="a"))
    assert len(cal.samples) == 1
    assert cal.samples[0].geometry.volume_cm3 == pytest.approx(64)


def test_round_trip_through_a_dict():
    cal = Calibration("mk4-pla", settings=Settings(infill=0.2))
    for size in SIZES:
        cal.add(sample(size))
    cal.fit()
    again = Calibration.from_dict(cal.to_dict())
    assert again.settings.infill == 0.2
    part = mesh.measure(box(33, 22, 11))
    assert again.predict(part) == cal.predict(part)
