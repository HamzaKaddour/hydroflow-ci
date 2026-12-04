"""Machine-readable observation quality reports for reproducible research.

This is a CSV quality gate, not a hydrological model, datum conversion,
NGIAB validator, or NOAA operational data quality certification.
"""

from __future__ import annotations

import hashlib
import math
from datetime import timezone
from pathlib import Path
from typing import Any

from hydroflow.core import Observation, read_observations


def _time_utc(value: Any) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def audit_file(filename: str | Path, max_gap_hours: float = 24.0) -> dict[str, Any]:
    """Audit a CSV and summarize temporal coverage, stations and provenance.

    Returns an explicit failure report for invalid input so CI can archive it.
    Large gaps are warnings; scientific suitability and vertical datum remain
    the responsibility of the data provider.
    """
    if not math.isfinite(max_gap_hours) or max_gap_hours <= 0:
        raise ValueError("max-gap-hours must be positive and finite")

    path = Path(filename)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "passed": False,
        "source_file": path.name,
        "source_sha256": None,
        "checks": [
            "required_columns",
            "timezone_aware_timestamps",
            "finite_water_levels",
            "valid_coordinates",
            "consistent_station_coordinates",
            "unique_station_timestamps",
        ],
        "issues": [],
        "warnings": [],
        "summary": None,
        "limitations": [
            "Input levels and threshold must share a vertical datum and units",
            "This audit does not certify sensor accuracy or hydrologic suitability",
            "NGIAB/NRDS streamflow outputs require a separate discharge adapter",
        ],
    }

    try:
        report["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        observations = read_observations(path)
    except (OSError, ValueError, UnicodeError) as exc:
        report["issues"].append(str(exc))
        return report

    by_station: dict[str, list[Observation]] = {}
    for obs in observations:
        by_station.setdefault(obs.station_id, []).append(obs)

    stations = []
    for station_id, readings in sorted(by_station.items()):
        readings.sort(key=lambda obs: obs.timestamp)
        gaps = [
            (current.timestamp - previous.timestamp).total_seconds() / 3600
            for previous, current in zip(readings, readings[1:])
            if (current.timestamp - previous.timestamp).total_seconds() / 3600 > max_gap_hours
        ]
        if gaps:
            report["warnings"].append(
                f"{station_id}: {len(gaps)} observation gap(s) exceed {max_gap_hours:g} h"
            )
        stations.append(
            {
                "station_id": station_id,
                "latitude": readings[0].latitude,
                "longitude": readings[0].longitude,
                "observations": len(readings),
                "first_utc": _time_utc(readings[0].timestamp),
                "last_utc": _time_utc(readings[-1].timestamp),
                "min_water_level_m": min(obs.water_level_m for obs in readings),
                "max_water_level_m": max(obs.water_level_m for obs in readings),
                "long_gaps": len(gaps),
            }
        )

    report["summary"] = {
        "observations": len(observations),
        "stations": len(stations),
        "start_utc": _time_utc(min(obs.timestamp for obs in observations)),
        "end_utc": _time_utc(max(obs.timestamp for obs in observations)),
        "station_details": stations,
    }
    report["passed"] = True
    return report
