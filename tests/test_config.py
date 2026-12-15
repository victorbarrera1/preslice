import pytest

from preslice import config


def test_defaults_without_a_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = config.load()
    assert cfg.source is None
    assert cfg.shop.currency == "USD"
    assert cfg.printer(None)[0] == "default"
    assert cfg.material("PLA")[1].density == 1.24


def test_template_is_valid_and_found_from_a_subfolder(tmp_path, monkeypatch):
    (tmp_path / "preslice.toml").write_text(config.TEMPLATE)
    sub = tmp_path / "orders" / "march"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    cfg = config.load()
    assert cfg.source == tmp_path / "preslice.toml"
    assert cfg.shop.markup == 0.4
    assert cfg.material("petg")[1].density == 1.27


def test_chilean_shop_with_its_own_printer_and_material():
    cfg = config.parse(
        """
        currency = "CLP"
        decimals = 0
        round_to = 100
        electricity_per_kwh = 210
        [printers.bambu-a1]
        power_w = 95
        price = 400000
        lifetime_hours = 4000
        [materials.pla-silk]
        price_per_kg = 18990
        """
    )
    assert cfg.shop.decimals == 0
    assert cfg.shop.round_to == 100
    name, printer = cfg.printer(None)
    assert name == "bambu-a1"
    assert printer.per_hour == pytest.approx(100 + 0.05)
    assert cfg.material("pla-silk")[1].price_per_kg == 18990
    assert "pla" in cfg.materials  # the built-in materials stay


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[shop]\nmarkup = 'lots'", "must be a number"),
        ("[shop]\nfailure_rate = 5", "is a share"),
        ("[shop]\nmarkpu = 0.3", "unknown setting"),
        ("[printers.x]\nlifetime_hours = 0", "more than 0"),
        ("[shop]\nlabor_per_hour = -1", "negative"),
        ("[extras]\na = 1", "unknown section"),
        ("currency = ", "settings"),
    ],
)
def test_mistakes_are_explained(text, message):
    with pytest.raises(config.ConfigError, match=message):
        config.parse(text)


def test_unknown_material_lists_the_known_ones():
    with pytest.raises(config.ConfigError, match="known: pla, petg"):
        config.Config().material("nylon")
