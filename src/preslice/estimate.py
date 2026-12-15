"""Predict filament weight and print time from a mesh, and learn from your own prints.

Before calibration preslice uses a simple physical model: walls and solid top and bottom
layers follow the surface, infill fills the rest of the volume. After calibration it fits a
linear model on the same geometry to what your slicer reported for parts you already sliced,
and measures how wrong it would have been on each of them (leave-one-out), so every quote
comes with an honest error band.
"""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field

from .mesh import MeshStats

UNCALIBRATED_ERROR = 0.30
SINGLE_SAMPLE_ERROR = 0.20
CLAMP = (1 / 3, 3.0)
RANGE_SLACK = (0.5, 1.5)


@dataclass(frozen=True)
class Settings:
    """Rough print settings for the uncalibrated model. Calibration corrects them."""

    wall_mm: float = 0.9  # perimeters x extrusion width
    top_bottom_mm: float = 0.8  # solid layers x layer height
    infill: float = 0.15
    density: float = 1.24  # g/cm3, PLA
    flow_mm3_s: float = 4.0  # average volumetric flow, including slow first layer and travel
    layer_height: float = 0.2
    layer_seconds: float = 3.0  # travel, retraction and z hop per layer
    skirt_grams: float = 0.3


@dataclass(frozen=True)
class Geometry:
    """The four numbers the models use."""

    flat_cm2: float
    side_cm2: float
    volume_cm3: float
    height_mm: float

    @classmethod
    def of(cls, stats: MeshStats) -> Geometry:
        return cls(stats.flat_area_mm2 / 100, stats.side_area_mm2 / 100, stats.volume_cm3, stats.height_mm)

    def grams_row(self) -> list[float]:
        return [self.flat_cm2, self.side_cm2, self.volume_cm3, 1.0]

    def time_row(self) -> list[float]:
        return [self.flat_cm2, self.side_cm2, self.volume_cm3, self.height_mm, 1.0]


@dataclass(frozen=True)
class Estimate:
    grams: float
    seconds: float
    grams_error: float  # typical relative error on your history, 0.05 = 5%
    time_error: float
    grams_band: float  # worst relative error on your history: use it for the price range
    time_band: float
    method: str  # "uncalibrated", "scaled" or "fitted"
    samples: int = 0
    in_range: bool = True

    @property
    def hours(self) -> float:
        return self.seconds / 3600


def baseline(geo: Geometry, s: Settings = Settings()) -> tuple[float, float]:
    """Grams and seconds from the physical model."""
    shell = geo.flat_cm2 * s.top_bottom_mm / 10 + geo.side_cm2 * s.wall_mm / 10
    shell = min(geo.volume_cm3, shell)
    extruded = shell + s.infill * (geo.volume_cm3 - shell)
    grams = extruded * s.density + s.skirt_grams
    layers = geo.height_mm / s.layer_height
    seconds = extruded * 1000 / s.flow_mm3_s + layers * s.layer_seconds
    return grams, seconds


def solve(rows: list[list[float]], ys: list[float], ridge: float = 1e-6) -> list[float]:
    """Least squares with a touch of ridge, by Gaussian elimination (no numpy needed)."""
    k = len(rows[0])
    a = [[sum(r[i] * r[j] for r in rows) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * y for r, y in zip(rows, ys, strict=True)) for i in range(k)]
    scale = max(a[i][i] for i in range(k)) or 1.0
    for i in range(k):
        a[i][i] += ridge * scale
    for col in range(k):
        pivot = max(range(col, k), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        b[col], b[pivot] = b[pivot], b[col]
        if abs(a[col][col]) < 1e-12:
            raise ValueError("singular system")
        for r in range(col + 1, k):
            f = a[r][col] / a[col][col]
            for c in range(col, k):
                a[r][c] -= f * a[col][c]
            b[r] -= f * b[col]
    x = [0.0] * k
    for i in range(k - 1, -1, -1):
        x[i] = (b[i] - sum(a[i][j] * x[j] for j in range(i + 1, k))) / a[i][i]
    return x


@dataclass
class Sample:
    """A part you already sliced: its geometry and what the slicer said."""

    name: str
    geometry: Geometry
    grams: float
    seconds: float

    def to_dict(self) -> dict:
        return {"name": self.name, **asdict(self.geometry), "grams": self.grams, "seconds": self.seconds}

    @classmethod
    def from_dict(cls, d: dict) -> Sample:
        geo = Geometry(d["flat_cm2"], d["side_cm2"], d["volume_cm3"], d["height_mm"])
        return cls(d["name"], geo, float(d["grams"]), float(d["seconds"]))


@dataclass
class Model:
    """One target (grams or seconds): how it is predicted and how wrong it tends to be."""

    method: str
    coef: list[float]
    error: float
    worst: float

    def predict(self, row: list[float], base: float) -> float:
        if self.method == "fitted":
            value = sum(c * x for c, x in zip(self.coef, row, strict=True))
        elif self.method == "scaled":
            value = base * self.coef[0]
        else:
            value = base
        lo, hi = CLAMP
        return min(max(value, base * lo), base * hi)


def _fit_target(rows: list[list[float]], bases: list[float], ys: list[float]) -> Model:
    n = len(ys)
    if n == 0:
        return _unfitted()
    k = len(rows[0])

    def build(idx: list[int]) -> Model:
        if len(idx) >= k + 3:
            try:
                return Model("fitted", solve([rows[i] for i in idx], [ys[i] for i in idx]), 0, 0)
            except ValueError:
                pass
        return Model("scaled", [statistics.median(ys[i] / bases[i] for i in idx)], 0, 0)

    model = build(list(range(n)))
    if n == 1:
        model.error = model.worst = SINGLE_SAMPLE_ERROR
        return model
    errors = []
    for out in range(n):
        held = build([i for i in range(n) if i != out])
        errors.append(abs(held.predict(rows[out], bases[out]) - ys[out]) / ys[out])
    model.error = statistics.fmean(errors)
    model.worst = max(errors)
    return model


def _unfitted() -> Model:
    return Model("uncalibrated", [], UNCALIBRATED_ERROR, UNCALIBRATED_ERROR)


@dataclass
class Calibration:
    """What preslice learned about one printer, material and profile."""

    name: str
    settings: Settings = field(default_factory=Settings)
    samples: list[Sample] = field(default_factory=list)
    grams_model: Model = field(default_factory=_unfitted)
    time_model: Model = field(default_factory=_unfitted)

    def add(self, sample: Sample) -> None:
        """Add or replace (by name) a sample. Call :meth:`fit` afterwards."""
        self.samples = [s for s in self.samples if s.name != sample.name] + [sample]

    def fit(self) -> Calibration:
        bases = [baseline(s.geometry, self.settings) for s in self.samples]
        self.grams_model = _fit_target(
            [s.geometry.grams_row() for s in self.samples],
            [b[0] for b in bases],
            [s.grams for s in self.samples],
        )
        self.time_model = _fit_target(
            [s.geometry.time_row() for s in self.samples],
            [b[1] for b in bases],
            [s.seconds for s in self.samples],
        )
        return self

    def in_range(self, geo: Geometry) -> bool:
        """Whether a part is about the size of the ones the calibration has seen."""
        if not self.samples:
            return False
        lo, hi = RANGE_SLACK
        for attr in ("volume_cm3", "height_mm"):
            seen = [getattr(s.geometry, attr) for s in self.samples]
            value = getattr(geo, attr)
            if value < min(seen) * lo or value > max(seen) * hi:
                return False
        return True

    def predict(self, stats: MeshStats) -> Estimate:
        geo = Geometry.of(stats)
        base_g, base_s = baseline(geo, self.settings)
        grams = self.grams_model.predict(geo.grams_row(), base_g)
        seconds = self.time_model.predict(geo.time_row(), base_s)
        inside = self.in_range(geo)
        g_band, t_band = self.grams_model.worst, self.time_model.worst
        if self.samples and not inside:
            g_band, t_band = max(2 * g_band, 0.15), max(2 * t_band, 0.15)
        return Estimate(
            grams=grams,
            seconds=seconds,
            grams_error=self.grams_model.error,
            time_error=self.time_model.error,
            grams_band=g_band,
            time_band=t_band,
            method=self.grams_model.method if self.grams_model.method == self.time_model.method else "mixed",
            samples=len(self.samples),
            in_range=inside or not self.samples,
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "settings": asdict(self.settings),
            "samples": [s.to_dict() for s in self.samples],
            "grams_model": asdict(self.grams_model),
            "time_model": asdict(self.time_model),
        }

    @classmethod
    def from_dict(cls, d: dict) -> Calibration:
        cal = cls(
            name=d["name"],
            settings=Settings(**d.get("settings", {})),
            samples=[Sample.from_dict(s) for s in d.get("samples", [])],
        )
        return cal.fit()


def uncalibrated(settings: Settings = Settings()) -> Calibration:
    return Calibration(name="uncalibrated", settings=settings)
