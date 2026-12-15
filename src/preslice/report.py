"""Show quotes as a terminal table, a customer-ready Markdown quote, JSON or CSV."""

from __future__ import annotations

import csv
import io
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .config import Shop
from .cost import Breakdown
from .estimate import Calibration, Estimate
from .mesh import MeshStats


@dataclass
class Line:
    path: Path
    quantity: int
    stats: MeshStats
    estimate: Estimate
    cost: Breakdown

    @property
    def name(self) -> str:
        return self.path.name


@dataclass
class Report:
    shop: Shop
    printer: str
    material: str
    calibration: Calibration
    lines: list[Line] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(line.cost.price for line in self.lines)

    @property
    def total_low(self) -> float:
        return sum(line.cost.price_low for line in self.lines)

    @property
    def total_high(self) -> float:
        return sum(line.cost.price_high for line in self.lines)


def money(value: float, shop: Shop) -> str:
    return f"{value:,.{shop.decimals}f} {shop.currency}"


def duration(hours: float) -> str:
    minutes = round(hours * 60)
    h, m = divmod(minutes, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def percent(x: float) -> str:
    return f"{x * 100:.0f}%" if x >= 0.095 else f"{x * 100:.1f}%"


def _color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    return bool(os.environ.get("FORCE_COLOR")) or sys.stdout.isatty()


def _paint(text: str, code: str, on: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if on else text


def accuracy(cal: Calibration) -> str:
    """One sentence on how far the estimates can be trusted."""
    n = len(cal.samples)
    if n == 0:
        return (
            "Uncalibrated estimate, it can be off by about 30%. "
            "Teach preslice your printer with `preslice learn` and a few parts you already sliced."
        )
    g, t = cal.grams_model, cal.time_model
    return (
        f"Calibrated on {n} part{'s' if n != 1 else ''} ({cal.name}): weight within {percent(g.error)} "
        f"on average (worst {percent(g.worst)}), time within {percent(t.error)} (worst {percent(t.worst)})."
    )


def table(report: Report, detail: bool = False, color: bool | None = None) -> str:
    on = _color() if color is None else color
    shop = report.shop
    rows = [("Part", "Qty", "Filament", "Print time", "Cost", "Price", "Range")]
    for line in report.lines:
        c = line.cost
        flag = "" if line.estimate.in_range else " *"
        rows.append(
            (
                line.name + flag,
                str(line.quantity),
                f"{c.grams:.1f} g",
                duration(c.hours),
                money(c.cost, shop),
                money(c.price, shop),
                f"{money(c.price_low, shop)} - {money(c.price_high, shop)}",
            )
        )
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    right = {1, 2, 3, 4, 5}

    def fmt(row, paint_price=False):
        cells = []
        for i, cell in enumerate(row):
            text = cell.rjust(widths[i]) if i in right else cell.ljust(widths[i])
            if paint_price and i == 5:
                text = _paint(text, "1;32", on)
            cells.append(text)
        return "  ".join(cells).rstrip()

    out = [_paint(fmt(rows[0]), "1", on)]
    out += [fmt(r, paint_price=True) for r in rows[1:]]
    if len(report.lines) > 1:
        out.append(
            f"Total: {_paint(money(report.total, shop), '1;32', on)}"
            f"  (range {money(report.total_low, shop)} - {money(report.total_high, shop)})"
        )
    if detail:
        for line in report.lines:
            c = line.cost
            out.append("")
            out.append(_paint(f"{line.name} x{line.quantity}", "1", on))
            for label, value in (
                ("Filament", c.material),
                ("Electricity", c.electricity),
                ("Printer wear", c.machine),
                ("Labor", c.labor),
                ("Failed prints", c.failures),
                ("Cost", c.cost),
                ("Margin", c.margin),
                ("Price", c.price),
            ):
                out.append(f"  {label:<14}{money(value, shop):>16}")
    out.append("")
    out.append(_paint(f"{report.printer} | {report.material} | {accuracy(report.calibration)}", "90", on))
    if any(not line.estimate.in_range for line in report.lines):
        out.append(_paint("* Bigger or smaller than every part you calibrated with: wider range.", "33", on))
    for path, message in report.errors:
        out.append(_paint(f"skipped {path}: {message}", "31", on))
    return "\n".join(out) + "\n"


def markdown(report: Report, title: str = "Quote") -> str:
    """A quote you can paste into an email or a chat with your customer."""
    shop = report.shop
    out = [f"# {title}", "", "| Part | Qty | Unit price | Total |", "|---|---:|---:|---:|"]
    for line in report.lines:
        c = line.cost
        out.append(
            f"| {line.name} | {line.quantity} | {money(c.unit_price, shop)} | {money(c.price, shop)} |"
        )
    out += ["", f"**Total: {money(report.total, shop)}**", ""]
    hours = sum(line.cost.hours for line in report.lines)
    out.append(f"Material: {report.material.upper()}. Estimated printer time: {duration(hours)}.")
    if report.total_low != report.total_high:
        out.append(
            f"Final price between {money(report.total_low, shop)} and {money(report.total_high, shop)} "
            "once the parts are sliced."
        )
    return "\n".join(out) + "\n"


def as_dict(report: Report) -> dict:
    cal = report.calibration
    return {
        "currency": report.shop.currency,
        "printer": report.printer,
        "material": report.material,
        "calibration": {
            "profile": cal.name,
            "samples": len(cal.samples),
            "weight_error": cal.grams_model.error,
            "weight_worst": cal.grams_model.worst,
            "time_error": cal.time_model.error,
            "time_worst": cal.time_model.worst,
        },
        "lines": [
            {
                "file": str(line.path),
                "quantity": line.quantity,
                "volume_cm3": round(line.stats.volume_cm3, 3),
                "surface_cm2": round(line.stats.area_cm2, 3),
                "size_mm": [round(x, 2) for x in line.stats.size_mm],
                "grams": round(line.cost.grams, 2),
                "hours": round(line.cost.hours, 3),
                "in_calibrated_range": line.estimate.in_range,
                "cost": {
                    "filament": round(line.cost.material, 4),
                    "electricity": round(line.cost.electricity, 4),
                    "printer_wear": round(line.cost.machine, 4),
                    "labor": round(line.cost.labor, 4),
                    "failed_prints": round(line.cost.failures, 4),
                    "total": round(line.cost.cost, 4),
                },
                "price": line.cost.price,
                "price_low": line.cost.price_low,
                "price_high": line.cost.price_high,
            }
            for line in report.lines
        ],
        "total": report.total,
        "total_low": report.total_low,
        "total_high": report.total_high,
        "errors": [{"file": str(p), "error": m} for p, m in report.errors],
    }


def as_json(report: Report) -> str:
    return json.dumps(as_dict(report), indent=2, ensure_ascii=False) + "\n"


def as_csv(report: Report) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        ["file", "quantity", "grams", "hours", "filament", "electricity", "printer_wear", "labor",
         "failed_prints", "cost", "price", "price_low", "price_high"]
    )  # fmt: skip
    for line in report.lines:
        c = line.cost
        writer.writerow(
            [line.name, line.quantity, f"{c.grams:.2f}", f"{c.hours:.3f}", f"{c.material:.4f}",
             f"{c.electricity:.4f}", f"{c.machine:.4f}", f"{c.labor:.4f}", f"{c.failures:.4f}",
             f"{c.cost:.4f}", c.price, c.price_low, c.price_high]
        )  # fmt: skip
    return buf.getvalue()
