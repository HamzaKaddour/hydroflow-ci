"""Unit tests for validation and event grouping."""

import csv
from pathlib import Path

import pytest

from hydroflow.core import detect_events, read_observations, to_geojson

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "stations.csv"


def test_sample_csv_is_valid():
    observations = read_observations(EXAMPLE)
    assert len(observations) == 8
    assert {obs.station_id for obs in observations} == {"ST001", "ST002"}


def test_detect_events():
    events = detect_events(read_observations(EXAMPLE), threshold=2.5)
    assert len(events) == 3
    first = [event for event in events if event.station_id == "ST001"]
    assert len(first) == 1
    assert first[0].observation_count == 2
    assert first[0].peak_water_level_m == 3.2


def test_geojson_coordinates_and_properties():
    events = detect_events(read_observations(EXAMPLE), threshold=2.5)
    data = to_geojson(events, threshold=2.5)
    assert data["type"] == "FeatureCollection"
    assert all(feature["geometry"]["type"] == "Point" for feature in data["features"])
    st1 = next(f for f in data["features"] if f["properties"]["station_id"] == "ST001")
    assert st1["geometry"]["coordinates"] == [-71.1, 42.3]
    assert st1["properties"]["start_utc"].endswith("Z")


def test_duplicate_rows_rejected(tmp_path):
    original = EXAMPLE.read_text()
    lines = original.splitlines()
    sample = tmp_path / "duplicate.csv"
    sample.write_text(original + lines[1] + "\n")
    with pytest.raises(ValueError, match="duplicate station/timestamp"):
        read_observations(sample)


def test_missing_columns_rejected(tmp_path):
    path = tmp_path / "missing.csv"
    path.write_text("station_id,timestamp\nST001,2026-03-01T00:00:00Z\n")
    with pytest.raises(ValueError, match="missing columns"):
        read_observations(path)


def test_invalid_latitude_rejected(tmp_path):
    path = tmp_path / "invalid.csv"
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["station_id", "timestamp", "latitude", "longitude", "water_level_m"])
        writer.writerow(["X", "2026-03-01T00:00:00Z", "100", "-70", "2.5"])
    with pytest.raises(ValueError, match="out of range"):
        read_observations(path)


def test_timezone_is_required(tmp_path):
    path = tmp_path / "timezone.csv"
    path.write_text(
        "station_id,timestamp,latitude,longitude,water_level_m\n"
        "X,2026-03-01T00:00:00,40,-70,2.5\n"
    )
    with pytest.raises(ValueError, match="timezone"):
        read_observations(path)


def test_gap_splits_event():
    from datetime import datetime, timezone

    from hydroflow.core import Observation

    base = datetime(2026, 3, 1, tzinfo=timezone.utc)
    observations = [
        Observation("X", base, 40.0, -70.0, 3.0),
        Observation("X", base.replace(day=3), 40.0, -70.0, 3.1),
    ]
    assert len(detect_events(observations, threshold=2.5, max_gap_hours=24)) == 2


@pytest.mark.parametrize("threshold,gap", [(float("nan"), 24), (2.5, 0), (2.5, -1)])
def test_invalid_detection_parameters(threshold, gap):
    with pytest.raises(ValueError):
        detect_events(read_observations(EXAMPLE), threshold, gap)
