"""CSV validation and deterministic hydrological threshold-event detection.

Input records are point observations, not inundation maps or flood forecasts.
Thresholds are user-defined and should not be interpreted as operational flood stages.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = (
    "station_id",
    "timestamp",
    "latitude",
    "longitude",
    "water_level_m",
)


@dataclass(frozen=True)
class Observation:
    station_id: str
    timestamp: datetime
    latitude: float
    longitude: float
    water_level_m: float


@dataclass(frozen=True)
class ThresholdEvent:
    station_id: str
    start: datetime
    end: datetime
    latitude: float
    longitude: float
    peak_water_level_m: float
    observation_count: int


def _parse_timestamp(value: str, line: int) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError(f"Line {line}: invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"Line {line}: timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _parse_float(value: str, label: str, line: int) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Line {line}: invalid {label}") from exc
    if not math.isfinite(number):
        raise ValueError(f"Line {line}: {label} must be finite")
    return number


def read_observations(filename: str | Path) -> list[Observation]:
    """Load, validate, and sort station observations.

    Rejects incomplete rows, duplicate station/timestamp pairs, missing time zones,
    invalid coordinates, and changes in a station's nominal coordinates.
    """
    observations: list[Observation] = []
    seen: set[tuple[str, datetime]] = set()
    station_locations: dict[str, tuple[float, float]] = {}

    with Path(filename).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")
        missing = set(REQUIRED_COLUMNS) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"CSV missing columns: {', '.join(sorted(missing))}")

        for line, row in enumerate(reader, start=2):
            station = (row.get("station_id") or "").strip()
            if not station:
                raise ValueError(f"Line {line}: station_id is required")

            timestamp = _parse_timestamp(row.get("timestamp") or "", line)
            latitude = _parse_float(row.get("latitude"), "latitude", line)
            longitude = _parse_float(row.get("longitude"), "longitude", line)
            level = _parse_float(row.get("water_level_m"), "water_level_m", line)

            if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                raise ValueError(f"Line {line}: latitude/longitude out of range")

            unique_key = (station, timestamp)
            if unique_key in seen:
                raise ValueError(f"Line {line}: duplicate station/timestamp")
            seen.add(unique_key)

            location = station_locations.setdefault(station, (latitude, longitude))
            if abs(location[0] - latitude) > 1e-6 or abs(location[1] - longitude) > 1e-6:
                raise ValueError(f"Line {line}: inconsistent coordinates for {station}")

            observations.append(
                Observation(station, timestamp, latitude, longitude, level)
            )

    if not observations:
        raise ValueError("CSV contains no observations")
    return sorted(observations, key=lambda obs: (obs.station_id, obs.timestamp))


def validate_parameters(threshold: float, max_gap_hours: float) -> None:
    if not math.isfinite(threshold):
        raise ValueError("threshold must be finite")
    if not math.isfinite(max_gap_hours) or max_gap_hours <= 0:
        raise ValueError("max-gap-hours must be positive and finite")


def detect_events(
    observations: list[Observation],
    threshold: float,
    max_gap_hours: float = 24.0,
) -> list[ThresholdEvent]:
    """Group consecutive above-threshold readings within a maximum observation gap.

    A reading below threshold closes an event. Missing observations do not imply
    a flood/non-flood state; a gap longer than the limit splits any active event.
    """
    validate_parameters(threshold, max_gap_hours)
    max_gap = timedelta(hours=max_gap_hours)
    events: list[ThresholdEvent] = []
    by_station: dict[str, list[Observation]] = {}
    for obs in observations:
        by_station.setdefault(obs.station_id, []).append(obs)

    for station, measurements in by_station.items():
        measurements.sort(key=lambda obs: obs.timestamp)
        active: list[Observation] = []

        def finish_event() -> None:
            if not active:
                return
            first = active[0]
            last = active[-1]
            events.append(
                ThresholdEvent(
                    station_id=station,
                    start=first.timestamp,
                    end=last.timestamp,
                    latitude=first.latitude,
                    longitude=first.longitude,
                    peak_water_level_m=max(item.water_level_m for item in active),
                    observation_count=len(active),
                )
            )
            active.clear()

        for observation in measurements:
            if active and observation.timestamp - active[-1].timestamp > max_gap:
                finish_event()

            if observation.water_level_m >= threshold:
                active.append(observation)
            else:
                finish_event()
        finish_event()

    return sorted(events, key=lambda event: (event.start, event.station_id))


def _utc_string(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def to_geojson(events: list[ThresholdEvent], threshold: float) -> dict[str, Any]:
    """Export event summaries as GeoJSON point features in WGS 84."""
    features = []
    for event in events:
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [event.longitude, event.latitude],
                },
                "properties": {
                    "station_id": event.station_id,
                    "start_utc": _utc_string(event.start),
                    "end_utc": _utc_string(event.end),
                    "peak_water_level_m": event.peak_water_level_m,
                    "observation_count": event.observation_count,
                    "threshold_m": threshold,
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def write_json(filename: str | Path, payload: dict[str, Any]) -> None:
    destination = Path(filename)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
