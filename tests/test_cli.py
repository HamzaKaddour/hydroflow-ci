"""End-to-end CLI tests on a synthetic fixture."""

import json
from pathlib import Path

from hydroflow.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "stations.csv"


def test_validate_command(capsys):
    assert main(["validate", str(EXAMPLE)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"valid": True, "stations": 2, "observations": 8}


def test_detect_command(tmp_path, capsys):
    destination = tmp_path / "nested" / "events.geojson"
    summary_path = tmp_path / "summary.json"
    status = main(
        [
            "detect",
            str(EXAMPLE),
            "--threshold",
            "2.5",
            "--output",
            str(destination),
            "--summary",
            str(summary_path),
        ]
    )
    assert status == 0
    result = json.loads(destination.read_text())
    assert len(result["features"]) == 3
    assert json.loads(summary_path.read_text())["events"] == 3
    assert json.loads(capsys.readouterr().out)["success"] is True


def test_cli_reports_error(tmp_path, capsys):
    assert main(["validate", str(tmp_path / "missing.csv")]) == 2
    assert "hydroflow: error:" in capsys.readouterr().err
