import asyncio
import json

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from preslice import mcp_server  # noqa: E402
from preslice.config import TEMPLATE  # noqa: E402
from tests.shapes import binary_stl, box  # noqa: E402


@pytest.fixture
def shop(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PRESLICE_CONFIG", raising=False)
    monkeypatch.delenv("PRESLICE_CALIBRATION", raising=False)
    (tmp_path / "preslice.toml").write_text(TEMPLATE)
    (tmp_path / "a.stl").write_bytes(binary_stl(box(30, 20, 10)))
    return tmp_path


def call(name, args=None):
    async def go():
        async with Client(mcp_server.server) as client:
            return await client.call_tool(name, args or {})

    return asyncio.run(go())


def data(result):
    s = result.structured_content
    if s is not None:
        return s.get("result", s) if isinstance(s, dict) and set(s) == {"result"} else s
    return json.loads(result.content[0].text)


def test_lists_the_tools():
    async def names():
        async with Client(mcp_server.server) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert asyncio.run(names()) == {"shop_settings", "quote_parts", "measure_part"}


def test_shop_settings(shop):
    result = call("shop_settings")
    assert not result.is_error
    assert data(result)["currency"] == "USD"
    assert "pla" in data(result)["materials"]


def test_quote_parts(shop):
    result = call("quote_parts", {"files": [str(shop / "a.stl")], "quantities": [3], "material": "petg"})
    assert not result.is_error
    body = data(result)
    assert body["lines"][0]["quantity"] == 3
    assert body["material"] == "petg"
    assert body["total"] > 0
    assert "Uncalibrated" in body["accuracy"]


def test_measure_part(shop):
    body = data(call("measure_part", {"file": str(shop / "a.stl")}))
    assert body["volume_cm3"] == pytest.approx(6)
    assert body["size_mm"] == [30, 20, 10]


def test_errors_come_back_as_tool_errors(shop):
    assert call("quote_parts", {"files": ["a.stl"], "quantities": [1, 2]}).is_error
    assert call("quote_parts", {"files": [str(shop / "a.stl")], "material": "nylon"}).is_error
    assert call("measure_part", {"file": str(shop / "missing.stl")}).is_error
