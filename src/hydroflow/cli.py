"""HydroFlow command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from hydroflow.qc import audit_file

from hydroflow.core import (
    detect_events,
    read_observations,
    to_geojson,
    write_json,
)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hydroflow",
        description="Validate hydrological observations and detect threshold exceedance events.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="Validate a station observation CSV")
    validate.add_argument("input", type=Path)

    audit = subparsers.add_parser("audit", help="Emit a reproducible JSON CSV quality report")
    audit.add_argument("input", type=Path)
    audit.add_argument("--output", type=Path, required=True)
    audit.add_argument(
        "--max-gap-hours", type=float, default=24.0, help="Gap warning threshold (hours)"
    )

    detect = subparsers.add_parser("detect", help="Export threshold events as GeoJSON")
    detect.add_argument("input", type=Path)
    detect.add_argument("--threshold", type=float, required=True, help="Water-level threshold (m)")
    detect.add_argument(
        "--max-gap-hours",
        type=float,
        default=24.0,
        help="Maximum time between readings in one event (default: 24)",
    )
    detect.add_argument("--output", type=Path, required=True, help="Output GeoJSON file")
    detect.add_argument("--summary", type=Path, help="Optional JSON summary output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "audit":
            report = audit_file(args.input, max_gap_hours=args.max_gap_hours)
            write_json(args.output, report)
            print(
                json.dumps(
                    {
                        "passed": report["passed"],
                        "output": str(args.output),
                        "issues": report["issues"],
                        "warnings": report["warnings"],
                    }
                )
            )
            return 0 if report["passed"] else 2

        observations = read_observations(args.input)
        stations = len({obs.station_id for obs in observations})

        if args.command == "validate":
            print(json.dumps({"valid": True, "stations": stations, "observations": len(observations)}))
            return 0

        events = detect_events(observations, args.threshold, args.max_gap_hours)
        write_json(args.output, to_geojson(events, args.threshold))
        summary = {
            "stations": stations,
            "observations": len(observations),
            "events": len(events),
            "threshold_m": args.threshold,
            "max_gap_hours": args.max_gap_hours,
        }
        if args.summary:
            write_json(args.summary, summary)
        print(json.dumps({"success": True, "output": str(args.output), **summary}))
        return 0
    except (ValueError, OSError) as exc:
        print(f"hydroflow: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
