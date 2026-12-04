# HydroFlow CI

A small, functional **open-source hydrological research software demonstration** combining Python packaging, Docker, automated testing, CI/CD, versioned releases, and GitHub Pages.

**Repository:** https://github.com/HamzaKaddour/hydroflow-ci  
**Documentation site (after Pages deployment):** https://hamzakaddour.github.io/hydroflow-ci/  
**CI:** https://github.com/HamzaKaddour/hydroflow-ci/actions/workflows/ci.yml

> This is an independent technical demonstration, **not an official CIROH tool** and **not a flood forecasting or warning system**. The input dataset is synthetic. Water-level thresholds are user-provided and have no regulatory significance.

## Why it exists

Open-source research workflows should be installable, reproducible, tested and easy to run. HydroFlow makes that workflow concrete using a small station-data application:

1. Validate hydrological observations in CSV format.
2. Identify contiguous water-level readings meeting or exceeding a specified threshold.
3. Split events at below-threshold readings and time gaps exceeding a configurable duration.
4. Write machine-readable GeoJSON point features and optionally a JSON summary.

This is **threshold-exceedance detection**, not hydrodynamic modeling or predictive flood mapping.

## Data contract

Input CSV columns:

| Column | Meaning |
| --- | --- |
| `station_id` | Nonempty station identifier |
| `timestamp` | ISO-8601 timestamp with an explicit UTC offset or `Z` |
| `latitude` | Latitude in decimal degrees, WGS 84 |
| `longitude` | Longitude in decimal degrees, WGS 84 |
| `water_level_m` | Finite water-level measurement in meters; assumed comparable to the chosen threshold |

The CLI rejects missing columns, invalid coordinates, non-finite values, duplicate station/timestamp pairs, missing time zones, or inconsistent station locations. Data should use a consistent vertical datum for meaningful comparisons.

## Run locally using uv

Install Python 3.11+ and [uv](https://docs.astral.sh/uv/). Then:

```bash
git clone https://github.com/HamzaKaddour/hydroflow-ci.git
cd hydroflow-ci

uv sync --extra dev
uv run hydroflow validate examples/stations.csv
uv run hydroflow detect examples/stations.csv --threshold 2.5 --output output/events.geojson --summary output/summary.json

uv run --extra dev ruff check .
uv run --extra dev pytest --cov=hydroflow --cov-report=term-missing
uv build
```

Sample input contains **8 observations, 2 stations**. With `--threshold 2.5`, the tool finds **3 events**. Open `output/events.geojson` in a GIS application or inspect it with `python -m json.tool output/events.geojson`.

To capture a reproducible development dependency resolution, run `uv lock` and commit the generated `uv.lock` in a follow-up change. The initial bootstrap intentionally does not include a lockfile; CI resolves the bounded development dependencies. For stricter repeatability after the first green run, use `uv sync --locked --extra dev` in CI once the lockfile is committed.

## Run with Docker

```bash
docker build -t hydroflow-ci:local .
docker run --rm hydroflow-ci:local validate /examples/stations.csv
```

On Linux/macOS, save output to a mounted local directory:

```bash
mkdir -p output
docker run --rm \
  --mount "type=bind,source=$PWD/examples,target=/data,readonly" \
  --mount "type=bind,source=$PWD/output,target=/output" \
  hydroflow-ci:local detect /data/stations.csv \
  --threshold 2.5 --output /output/events.geojson
```

On Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force output | Out-Null
docker run --rm -v "${PWD}:/workspace" hydroflow-ci:local detect /workspace/examples/stations.csv --threshold 2.5 --output /workspace/output/events.geojson
```

The Docker image includes only a tiny synthetic example and executable code. Real research datasets should be mounted read-only from host storage; do not bake large rasters, model weights or credentials into the image.

## CI/CD design

| Trigger | Gate / delivery |
| --- | --- |
| Pull request | Install, lint, pytest with minimum 80% coverage, build wheel/sdist, CLI and Docker smoke tests |
| Push to `main` | Repeat checks; deploy `docs/` to GitHub Pages **only after** quality checks pass |
| Version tag `vX.Y.Z` | Re-run checks, build wheel/sdist, push versioned image to GHCR, publish GitHub release artifacts |

**Note:** Pushing a version tag is an explicit release action. Package publication and an image release do not deploy a continuously running API or service.

### Enable GitHub Pages (repository owner action)

1. Open **Settings → Pages**.
2. Under **Build and deployment → Source**, select **GitHub Actions**.
3. Merge the feature PR after checks pass; the `main` workflow will publish the site.
4. View the published URL in the deployment environment or at https://hamzakaddour.github.io/hydroflow-ci/.

### Create a release (only after verifying CI)

Keep the release tag aligned with `project.version` in `pyproject.toml`.

```bash
git checkout main
git pull
git tag v0.1.0
git push origin v0.1.0
```

The release workflow publishes `ghcr.io/hamzakaddour/hydroflow-ci:v0.1.0`, plus a Python wheel and source distribution in GitHub Releases. GHCR package visibility must be reviewed separately; new packages may be private by default.

## Contributing

Create a feature branch, add tests for any behavior changes, and open a pull request. CI should pass before merge. Never commit credentials, institution-specific private configurations or restricted data.

## License

Apache-2.0.
