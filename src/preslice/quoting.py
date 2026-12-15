"""Quote a list of parts: the glue between meshes, calibration, costs and reports."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from .config import Config
from .cost import quote
from .estimate import Calibration, uncalibrated
from .mesh import MeshError
from .mesh import load as load_mesh
from .report import Line, Report
from .store import MESH_SUFFIXES

_QTY = re.compile(r"^(?P<path>.+):(?P<qty>\d+)$")


class ProfileError(ValueError):
    """The calibration profile asked for doesn't exist."""


def parse_item(text: str, default_qty: int = 1) -> tuple[Path, int]:
    """``part.stl`` or ``part.stl:4`` (four copies). Paths with a drive letter still work."""
    match = _QTY.match(text)
    try:
        exists = Path(text).exists()
    except OSError:  # Windows refuses ":" in a file name
        exists = False
    if match and not exists:
        return Path(match["path"]), int(match["qty"])
    return Path(text), default_qty


def expand_items(texts: list[str], default_qty: int = 1) -> list[tuple[Path, int]]:
    items: list[tuple[Path, int]] = []
    for text in texts:
        path, qty = parse_item(text, default_qty)
        if path.is_dir():
            items.extend(
                (p, qty)
                for p in sorted(path.rglob("*"))
                if p.is_file() and p.name.lower().endswith(MESH_SUFFIXES)
            )
        else:
            items.append((path, qty))
    return items


def choose_calibration(calibrations: dict[str, Calibration], profile: str | None) -> Calibration:
    """The profile asked for, or the only one there is, or none."""
    if profile:
        if profile not in calibrations:
            known = ", ".join(calibrations) or "none yet"
            raise ProfileError(f"no calibration profile {profile!r} (known: {known})")
        return calibrations[profile]
    if len(calibrations) == 1:
        return next(iter(calibrations.values()))
    return uncalibrated()


def make_report(
    items: list[tuple[Path, int]],
    cfg: Config,
    calibration: Calibration,
    printer: str | None = None,
    material: str | None = None,
) -> Report:
    printer_name, printer_cfg = cfg.printer(printer)
    material_name, material_cfg = cfg.material(material)
    if not calibration.samples:
        calibration = replace(
            calibration, settings=replace(calibration.settings, density=material_cfg.density)
        )
    report = Report(cfg.shop, printer_name, material_name, calibration)
    for path, qty in items:
        try:
            stats = load_mesh(path)
        except (MeshError, OSError) as exc:
            report.errors.append((path, str(exc)))
            continue
        estimate = calibration.predict(stats)
        report.lines.append(
            Line(path, qty, stats, estimate, quote(estimate, qty, cfg.shop, printer_cfg, material_cfg))
        )
    return report
