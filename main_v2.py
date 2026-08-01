"""CLI for the educational well-log and geomechanics screening prototype."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from src.visualizer_v2 import VisualizerV2
from src.well_log_v2 import WellLogV2

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "config_v2.yaml"


def load_config(config_path: Path) -> dict:
    """Load a YAML configuration file and fail clearly if it is invalid."""
    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except FileNotFoundError as exc:
        raise ValueError(f"Configuration file not found: {config_path}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML configuration: {config_path}") from exc
    if not isinstance(config, dict):
        raise TypeError("The configuration must contain a YAML mapping.")
    return config


def resolve_project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Educational well-log processing and geomechanics screening prototype."
    )
    parser.add_argument(
        "--config", type=Path, default=DEFAULT_CONFIG, help="YAML configuration file."
    )
    parser.add_argument("--input-dir", help="Optional directory containing LAS files.")
    parser.add_argument("--output-dir", help="Optional directory for generated outputs.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = args.config if args.config.is_absolute() else PROJECT_ROOT / args.config
    try:
        config = load_config(config_path)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    input_dir = resolve_project_path(args.input_dir or config.get("input_dir", "data/example"))
    output_dir = resolve_project_path(args.output_dir or config.get("output_dir", "outputs"))
    if not input_dir.is_dir():
        print(f"Error: input directory does not exist: {input_dir}")
        return 2

    las_files = sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() == ".las"
    )
    if not las_files:
        print(f"Error: no LAS files found in {input_dir}")
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    print("Educational prototype only: outputs are screening estimates, not operational decisions.")
    print(f"Processing {len(las_files)} LAS file(s) from {input_dir}")
    visualizer = VisualizerV2()
    processed = 0

    for filepath in las_files:
        print(f"Processing {filepath.name}...")
        well = WellLogV2(filepath, config)
        well.load_data()
        if well.get_data() is None:
            continue
        well.preprocess()
        well.run_screening()
        visualizer.plot_geomech_log(well, output_dir, config.get("lithology_rules"))
        visualizer.save_report(well.generate_report_text(), output_dir, well.well_name)
        if config.get("export_geomech_csv", False):
            well.save_geomech_csv(output_dir)
        processed += 1

    print(
        f"Completed: {processed}/{len(las_files)} file(s) produced screening outputs in {output_dir}"
    )
    return 0 if processed else 1


if __name__ == "__main__":
    raise SystemExit(main())
