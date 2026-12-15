import pytest

from preslice.config import Material, Printer, Shop
from preslice.cost import quote, round_price
from preslice.estimate import Estimate

SHOP = Shop(
    electricity_per_kwh=0.2,
    labor_per_hour=30,
    setup_minutes=10,
    post_minutes_per_part=2,
    failure_rate=0.1,
    markup=0.5,
    minimum_price=0,
)
PRINTER = Printer(power_w=100, price=1000, lifetime_hours=5000, maintenance_per_hour=0.05)
PLA = Material(price_per_kg=20, waste=0.0)


def est(grams=50.0, hours=2.0, band=0.0):
    return Estimate(grams, hours * 3600, band, band, band, band, "fitted")


def test_breakdown_adds_up():
    b = quote(est(), 1, SHOP, PRINTER, PLA)
    assert b.material == pytest.approx(1.0)  # 50 g at 20/kg
    assert b.electricity == pytest.approx(0.04)  # 0.1 kW x 2 h x 0.2
    assert b.machine == pytest.approx(0.5)  # 2 h x (0.2 + 0.05)
    assert b.labor == pytest.approx(6.0)  # 12 min at 30/h
    assert b.failures == pytest.approx(1.54 * 0.1 / 0.9)
    assert b.cost == pytest.approx(1.0 + 0.04 + 0.5 + 6.0 + 1.54 / 9)
    assert b.price == pytest.approx(round(b.cost * 1.5, 2))
    assert b.margin == pytest.approx(b.price - b.cost)


def test_setup_is_paid_once_per_job():
    one = quote(est(), 1, SHOP, PRINTER, PLA)
    ten = quote(est(), 10, SHOP, PRINTER, PLA)
    assert ten.material == pytest.approx(10 * one.material)
    assert ten.labor == pytest.approx((10 + 2 * 10) / 60 * 30)
    assert ten.unit_price < one.unit_price


def test_waste_adds_filament():
    b = quote(est(), 1, SHOP, PRINTER, Material(price_per_kg=20, waste=0.1))
    assert b.grams == pytest.approx(55)


def test_price_range_follows_the_error_band():
    b = quote(est(band=0.1), 1, SHOP, PRINTER, PLA)
    assert b.price_low < b.price < b.price_high
    flat = quote(est(band=0.0), 1, SHOP, PRINTER, PLA)
    assert flat.price_low == flat.price == flat.price_high


def test_minimum_price_and_rounding_for_clp():
    clp = Shop(currency="CLP", decimals=0, round_to=100, minimum_price=3000, markup=0.4)
    tiny = quote(est(grams=2, hours=0.1), 1, clp, PRINTER, PLA)
    assert tiny.price == 3000
    assert round_price(12301, clp) == 12400
    assert round_price(12300, clp) == 12300
    assert round_price(9.876, Shop()) == 9.88


def test_quantity_must_be_positive():
    with pytest.raises(ValueError):
        quote(est(), 0, SHOP, PRINTER, PLA)
