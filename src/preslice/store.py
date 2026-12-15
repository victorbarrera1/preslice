"""Keep calibrations on disk and pair meshes with the G-code sliced from them."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .estimate import Calibration, Geometry, Sample
from .mesh import load as load_mesh
from .sliced import load as load_sliced

CALIBRATION_NAME = "preslice-calibration.json"
MESH_SUFFIXES = (".stl", ".3mf")
SLICED_SUFFIXES = (".gcode", ".gco", ".g", ".gcode.3mf")


def calibration_path(explicit: str | Path | None = None, config_source: Path | None = None) -> Path:
    """Where calibrations live: the --calibration option, $PRESLICE_CALIBRATION,
    next to preslice.toml, or the current folder."""
    if explicit:
        return Path(explicit)
    if os.environ.get("PRESLICE_CALIBRATION"):
        return Path(os.environ["PRESLICE_CALIBRATION"])
    if config_source is not None:
        return config_source.parent / CALIBRATION_NAME
    return Path.cwd() / CALIBRATION_NAME


def load_all(path: Path) -> dict[str, Calibration]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {name: Calibration.from_dict(item) for name, item in data.get("profiles", {}).items()}


def save_all(path: Path, calibrations: dict[str, Calibration]) -> None:
    data = {"version": 1, "profiles": {name: cal.to_dict() for name, cal in sorted(calibrations.items())}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _kind(path: Path) -> str | None:
    name = path.name.lower()
    if name.endswith(".gcode.3mf"):
        return "both"
    if name.endswith(SLICED_SUFFIXES):
        return "sliced"
    if name.endswith(MESH_SUFFIXES):
        return "mesh"
    return None


def _stem(path: Path) -> str:
    name = path.name.lower()
    for suffix in (".gcode.3mf", *SLICED_SUFFIXES, *MESH_SUFFIXES):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return path.stem.lower()


def expand(inputs: list[str | Path], kinds: tuple[str, ...]) -> list[Path]:
    """Files given directly, plus the matching files inside any folder given."""
    out: list[Path] = []
    for item in inputs:
        path = Path(item)
        if path.is_dir():
            out.extend(sorted(p for p in path.rglob("*") if p.is_file() and _kind(p) in kinds))
        else:
            out.append(path)
    return out


@dataclass
class Pairing:
    pairs: list[tuple[Path, Path]]
    unpaired: list[Path]


def pair(files: list[Path]) -> Pairing:
    """Match each mesh with the G-code sliced from it.

    ``part.stl`` pairs with ``part.gcode`` or with PrusaSlicer's default
    ``part_0.2mm_PLA_MK4_1h2m.gcode``. A sliced ``.gcode.3mf`` holds both and pairs with itself.
    """
    meshes = {_stem(f): f for f in files if _kind(f) == "mesh"}
    pairs: list[tuple[Path, Path]] = []
    used: set[Path] = set()
    unpaired: list[Path] = []
    for f in files:
        kind = _kind(f)
        if kind == "both":
            pairs.append((f, f))
        elif kind == "sliced":
            stem = _stem(f)
            match = meshes.get(stem)
            if match is None:
                prefixes = [s for s in meshes if stem.startswith(s + "_")]
                match = meshes[max(prefixes, key=len)] if prefixes else None
            if match is None:
                unpaired.append(f)
            else:
                pairs.append((match, f))
                used.add(match)
    unpaired.extend(m for m in meshes.values() if m not in used)
    return Pairing(pairs, unpaired)


def sample_from(mesh_path: Path, sliced_path: Path, density: float = 1.24) -> Sample:
    stats = load_mesh(mesh_path)
    result = load_sliced(sliced_path, density=density)
    return Sample(_stem(mesh_path), Geometry.of(stats), result.grams, result.seconds)
