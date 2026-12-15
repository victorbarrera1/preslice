"""Shop settings: what your filament, electricity, printer time and labor cost."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

CONFIG_NAME = "preslice.toml"


class ConfigError(ValueError):
    """The settings file has a mistake."""


@dataclass(frozen=True)
class Printer:
    power_w: float = 120.0  # average draw while printing
    price: float = 800.0  # what the printer cost you
    lifetime_hours: float = 5000.0  # hours before you expect to replace it
    maintenance_per_hour: float = 0.05  # nozzles, belts, PEI sheets...

    @property
    def per_hour(self) -> float:
        return self.price / self.lifetime_hours + self.maintenance_per_hour


@dataclass(frozen=True)
class Material:
    price_per_kg: float = 20.0
    density: float = 1.24  # g/cm3
    waste: float = 0.05  # purges, supports you did not model, spool ends


@dataclass(frozen=True)
class Shop:
    currency: str = "USD"
    decimals: int = 2  # 0 for CLP or JPY
    round_to: float = 0  # round prices up to a multiple of this (e.g. 100 for CLP), 0 = off
    electricity_per_kwh: float = 0.18
    labor_per_hour: float = 20.0
    setup_minutes: float = 10.0  # once per job: slicing, bed prep, starting the print
    post_minutes_per_part: float = 2.0  # removing, cleaning, packing each part
    failure_rate: float = 0.05  # share of prints you have to redo
    markup: float = 0.4  # 0.4 = price is cost plus 40%
    minimum_price: float = 5.0


@dataclass(frozen=True)
class Config:
    shop: Shop = field(default_factory=Shop)
    printers: dict[str, Printer] = field(default_factory=lambda: {"default": Printer()})
    materials: dict[str, Material] = field(
        default_factory=lambda: {
            "pla": Material(20.0, 1.24),
            "petg": Material(22.0, 1.27),
            "abs": Material(22.0, 1.04),
            "asa": Material(28.0, 1.07),
            "tpu": Material(35.0, 1.21),
        }
    )
    source: Path | None = None

    def printer(self, name: str | None) -> tuple[str, Printer]:
        return _pick(self.printers, name, "printer")

    def material(self, name: str | None) -> tuple[str, Material]:
        return _pick(self.materials, name, "material")


def _pick(table: dict, name: str | None, kind: str):
    if name is None:
        key = next(iter(table))
        return key, table[key]
    key = name.lower()
    if key not in table:
        raise ConfigError(f"unknown {kind} {name!r}; known: {', '.join(table)}")
    return key, table[key]


def _build(cls, data: dict, where: str):
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"{where}: unknown setting(s) {', '.join(sorted(unknown))}")
    values = {}
    for f in fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        if f.type == "str":
            if not isinstance(value, str):
                raise ConfigError(f"{where}.{f.name} must be text")
        elif isinstance(value, bool) or not isinstance(value, int | float):
            raise ConfigError(f"{where}.{f.name} must be a number")
        elif value < 0:
            raise ConfigError(f"{where}.{f.name} can't be negative")
        values[f.name] = int(value) if f.type == "int" else value
    item = cls(**values)
    for rate in ("failure_rate", "waste"):
        if getattr(item, rate, 0) >= 1:
            raise ConfigError(f"{where}.{rate} is a share: use 0.05 for 5%")
    for positive in ("lifetime_hours", "density"):
        if getattr(item, positive, 1) == 0:
            raise ConfigError(f"{where}.{positive} must be more than 0")
    return item


def parse(text: str, source: Path | None = None) -> Config:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{source or 'settings'}: {exc}") from exc
    defaults = Config()
    shop_data = {k: v for k, v in data.items() if not isinstance(v, dict)}
    shop_data.update(data.get("shop", {}))
    unknown = set(data) - {"shop", "printers", "materials"} - set(shop_data)
    if unknown:
        raise ConfigError(f"unknown section(s) {', '.join(sorted(unknown))}")
    printers = {k.lower(): _build(Printer, v, f"printers.{k}") for k, v in data.get("printers", {}).items()}
    materials = dict(defaults.materials)
    materials.update(
        {k.lower(): _build(Material, v, f"materials.{k}") for k, v in data.get("materials", {}).items()}
    )
    return Config(
        shop=_build(Shop, shop_data, "shop"),
        printers=printers or defaults.printers,
        materials=materials,
        source=source,
    )


def find(start: Path | None = None) -> Path | None:
    """The nearest preslice.toml in this folder or a parent."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        candidate = folder / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def load(path: str | Path | None = None) -> Config:
    """Read the settings file, or use the defaults when there is none."""
    if path is None:
        path = find()
        if path is None:
            return Config()
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"settings file not found: {path}")
    return parse(path.read_text(encoding="utf-8"), path)


TEMPLATE = """\
# preslice settings. Every number is in your currency and your units.
# Docs: https://github.com/victorbarrera1/preslice#settings

[shop]
currency = "USD"
decimals = 2               # 0 for CLP, JPY...
round_to = 0               # round prices up to a multiple, e.g. 100 for CLP; 0 = off
electricity_per_kwh = 0.18
labor_per_hour = 20
setup_minutes = 10         # once per job: slicing, bed prep, starting the print
post_minutes_per_part = 2  # removing, cleaning and packing each part
failure_rate = 0.05        # share of prints you have to redo
markup = 0.40              # price = cost + 40%
minimum_price = 5

[printers.default]
power_w = 120              # average draw while printing
price = 800                # what the printer cost you
lifetime_hours = 5000
maintenance_per_hour = 0.05

[materials.pla]
price_per_kg = 20
density = 1.24
waste = 0.05

[materials.petg]
price_per_kg = 22
density = 1.27
waste = 0.05
"""
