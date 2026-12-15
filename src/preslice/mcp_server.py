"""MCP server: lets an AI agent (Claude, Codex, Cursor...) quote 3D prints for you.

Start it with ``preslice mcp``. It reads the same preslice.toml and calibration as the
command line: the nearest one to the folder the agent starts it in, or $PRESLICE_CONFIG.
"""

from __future__ import annotations

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__
from .config import Config, ConfigError
from .config import load as load_config
from .estimate import Calibration, Geometry
from .mesh import MeshError
from .mesh import load as load_mesh
from .quoting import ProfileError, choose_calibration, make_report
from .report import accuracy, as_dict
from .store import calibration_path, load_all

INSTRUCTIONS = """\
Quote FDM 3D prints from STL or 3MF files without slicing them.
- Call shop_settings first to learn the currency, materials, printers and calibration profiles.
- quote_parts prices one or more files with quantities and returns the cost breakdown, the
  price and a low/high range. Give the customer the price and the range, not the internal costs.
- Prices are only as good as the calibration: when shop_settings says a profile is
  uncalibrated or a part is outside the calibrated range, tell the user the quote is rough.
"""

server = MCPServer(
    name="preslice",
    title="preslice: 3D print quotes",
    instructions=INSTRUCTIONS,
    version=__version__,
    website_url="https://github.com/victorbarrera1/preslice",
)

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False, idempotent_hint=True)


def _context() -> tuple[Config, dict[str, Calibration]]:
    try:
        cfg = load_config(os.environ.get("PRESLICE_CONFIG"))
    except ConfigError as exc:
        raise ToolError(str(exc)) from exc
    return cfg, load_all(calibration_path(None, cfg.source))


@server.tool(annotations=_READ)
def shop_settings() -> dict:
    """Currency, materials, printers and calibration profiles (with their accuracy)."""
    cfg, cals = _context()
    return {
        "currency": cfg.shop.currency,
        "settings_file": str(cfg.source) if cfg.source else None,
        "materials": {k: {"price_per_kg": m.price_per_kg} for k, m in cfg.materials.items()},
        "printers": list(cfg.printers),
        "markup": cfg.shop.markup,
        "failure_rate": cfg.shop.failure_rate,
        "profiles": {name: accuracy(cal) for name, cal in cals.items()},
    }


@server.tool(annotations=_READ)
def quote_parts(
    files: list[str],
    quantities: list[int] | None = None,
    material: str | None = None,
    printer: str | None = None,
    profile: str | None = None,
) -> dict:
    """Price STL or 3MF files. ``quantities`` matches ``files`` one to one (default 1 each).

    Returns per-part grams, hours, cost breakdown, price and price range, and the total.
    """
    if not files:
        raise ToolError("give at least one STL or 3MF file")
    quantities = quantities or [1] * len(files)
    if len(quantities) != len(files) or any(q < 1 for q in quantities):
        raise ToolError("quantities must have one positive number per file")
    cfg, cals = _context()
    try:
        cal = choose_calibration(cals, profile)
        rep = make_report(
            [(Path(f).expanduser(), q) for f, q in zip(files, quantities, strict=True)],
            cfg,
            cal,
            printer,
            material,
        )
    except (ConfigError, ProfileError) as exc:
        raise ToolError(str(exc)) from exc
    result = as_dict(rep)
    result["accuracy"] = accuracy(rep.calibration)
    return result


@server.tool(annotations=_READ)
def measure_part(file: str) -> dict:
    """Size, volume and surface of an STL or 3MF, and the filament and time preslice expects."""
    cfg, cals = _context()
    try:
        stats = load_mesh(Path(file).expanduser())
    except (MeshError, OSError) as exc:
        raise ToolError(str(exc)) from exc
    cal = choose_calibration(cals, None)
    est = cal.predict(stats)
    geo = Geometry.of(stats)
    return {
        "size_mm": [round(x, 2) for x in stats.size_mm],
        "volume_cm3": round(geo.volume_cm3, 3),
        "surface_cm2": round(stats.area_cm2, 3),
        "grams": round(est.grams, 2),
        "hours": round(est.hours, 3),
        "in_calibrated_range": est.in_range,
        "accuracy": accuracy(cal),
    }


def run() -> None:
    server.run("stdio")
