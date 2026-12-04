"""Machine-readable quality gate tests, including intentional failures."""

import hashlib
import json
from pathlib import Path

from hydroflow.cli import main
from hydroflow.qc import audit_file

ROOT = Path(__file__).resolve().parents[1]
GOOD = ROOT / "examples" / "stations.csv"
BAD = ROOT / "examples" / "invalid_stations.csv"


def test_audit_valid_provenance_and_summary(tmp_path, capsys):
    out = tmp_path / "qc-report.json"
    assert main(["audit", str(GOOD), "--output", str(out)]) == 0
    report = json.loads(out.read_text())
    assert report["passed"] is True
    assert report["issues"] == []
    assert report["summary"]["observations"] == 8
    assert report["summary"]["stations"] == 2
    assert report["source_sha256"] == hashlib.sha256(GOOD.read_bytes()).hexdigest()
    assert len(report["summary"]["station_details"]) == 2
    assert report["summary"]["start_utc"] == "2026-03-01T00:00:00Z"
    assert json.loads(capsys.readouterr().out)["passed"] is True


def test_audit_invalid_csv_writes_failure_report(tmp_path, capsys):
    out = tmp_path / "failed-audit.json"
    assert main(["audit", str(BAD), "--output", str(out)]) == 2
    report = json.loads(out.read_text())
    assert report["passed"] is False
    assert report["summary"] is None
    assert any("duplicate station/timestamp" in issue for issue in report["issues"])
    assert json.loads(capsys.readouterr().out)["passed"] is False


def test_audit_missing_file_still_produces_report(tmp_path):
    path = tmp_path / "missing.csv"
    report = audit_file(path)
    assert report["passed"] is False
    assert report["source_sha256"] is None
    assert report["issues"]


def test_audit_long_gap_warns_but_passes(tmp_path):
    source = tmp_path / "gaps.csv"
    source.write_text(
        "station_id,timestamp,latitude,longitude,water_level_m\n"
        "A,2026-03-01T00:00:00Z,40,-72,1\n"
        "A,2026-03-03T00:00:00Z,40,-72,2\n"
    )
    report = audit_file(source, max_gap_hours=24)
    assert report["passed"] is True
    assert report["summary"]["station_details"][0]["long_gaps"] == 1
    assert len(report["warnings"]) == 1


def test_invalid_audit_gap_parameter():
    import pytest

    for value in [0.0, -1.0, float("inf"), float("nan")]:
        with pytest.raises(ValueError, match="max-gap-hours"):
            audit_file(GOOD, max_gap_hours=value)
