"""The shipped examples keep working: calibrate on history/, quote parts/."""

import json
import shutil
from pathlib import Path

import pytest

from preslice import cli

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "examples"
    shutil.copytree(EXAMPLES, target)
    monkeypatch.chdir(target)
    monkeypatch.delenv("PRESLICE_CALIBRATION", raising=False)
    return target


def test_learn_from_the_history_and_quote_the_new_parts(folder, capsys):
    assert cli.main(["learn", "history", "--profile", "mk4-pla"]) == 0
    out = capsys.readouterr().out
    assert "Calibrated on 12 parts (mk4-pla)" in out
    assert cli.main(["quote", "parts", "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["printer"] == "mk4"
    grams = {Path(line["file"]).stem: line["grams"] / 1.05 for line in data["lines"]}
    # slicing these parts for real with PrusaSlicer 2.7.2 gives 7.86, 49.26 and 26.41 g
    assert grams["knob"] == pytest.approx(7.86, rel=0.03)
    assert grams["pen-cup"] == pytest.approx(49.26, rel=0.07)
    assert grams["phone-stand"] == pytest.approx(26.41, rel=0.03)
