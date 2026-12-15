"""Turn grams and hours into a cost breakdown and a price, with a low/high range."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Material, Printer, Shop
from .estimate import Estimate


@dataclass(frozen=True)
class Breakdown:
    """Cost of one job: ``quantity`` copies of a part, printed one after another."""

    quantity: int
    grams: float  # total filament, waste included
    hours: float  # total printer time
    material: float
    electricity: float
    machine: float
    labor: float
    failures: float
    cost: float
    price: float
    price_low: float
    price_high: float

    @property
    def unit_price(self) -> float:
        return self.price / self.quantity

    @property
    def margin(self) -> float:
        return self.price - self.cost


def round_price(value: float, shop: Shop) -> float:
    """Round up to ``round_to`` when set, otherwise to the currency's decimals."""
    if shop.round_to:
        return math.ceil(value / shop.round_to - 1e-9) * shop.round_to
    return round(value, shop.decimals)


def _costs(grams: float, hours: float, qty: int, shop: Shop, printer: Printer, material: Material):
    used = grams * qty * (1 + material.waste)
    total_hours = hours * qty
    mat = used / 1000 * material.price_per_kg
    power = printer.power_w / 1000 * total_hours * shop.electricity_per_kwh
    machine = total_hours * printer.per_hour
    labor = (shop.setup_minutes + shop.post_minutes_per_part * qty) / 60 * shop.labor_per_hour
    # A failed print burns filament, power and printer time again before it succeeds.
    failures = (mat + power + machine) * shop.failure_rate / (1 - shop.failure_rate)
    cost = mat + power + machine + labor + failures
    return used, total_hours, mat, power, machine, labor, failures, cost


def _price(cost: float, shop: Shop) -> float:
    return round_price(max(shop.minimum_price, cost * (1 + shop.markup)), shop)


def quote(estimate: Estimate, quantity: int, shop: Shop, printer: Printer, material: Material) -> Breakdown:
    """Price ``quantity`` copies of the estimated part."""
    if quantity < 1:
        raise ValueError("quantity must be at least 1")
    used, hours, mat, power, machine, labor, failures, cost = _costs(
        estimate.grams, estimate.hours, quantity, shop, printer, material
    )
    low = _costs(
        estimate.grams * (1 - estimate.grams_band),
        estimate.hours * (1 - estimate.time_band),
        quantity,
        shop,
        printer,
        material,
    )[-1]
    high = _costs(
        estimate.grams * (1 + estimate.grams_band),
        estimate.hours * (1 + estimate.time_band),
        quantity,
        shop,
        printer,
        material,
    )[-1]
    return Breakdown(
        quantity=quantity,
        grams=used,
        hours=hours,
        material=mat,
        electricity=power,
        machine=machine,
        labor=labor,
        failures=failures,
        cost=cost,
        price=_price(cost, shop),
        price_low=_price(low, shop),
        price_high=_price(high, shop),
    )
