"""Command line: python -m evaluation --out <dir> [options]"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from evaluation.runner import Config, Evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the controlled evaluation of the Image Integrity system.")
    parser.add_argument("--out", type=Path, required=True, help="Directory for metrics.json, report.md and CSV files")
    parser.add_argument("--seed", type=int, default=20261202)
    parser.add_argument("--registered", type=int, default=24, help="Number of generated registered images")
    parser.add_argument("--unregistered", type=int, default=12, help="Number of generated held-out images")
    parser.add_argument("--images-dir", type=Path, help="Use your own images instead of generated ones")
    parser.add_argument("--quick", action="store_true", help="Tiny images for a fast smoke run")
    parser.add_argument("--no-outside-lab", action="store_true", help="Skip mode C (second instance)")
    args = parser.parse_args()
    logging.disable(logging.INFO)  # keep the application's per-request logs out of the console
    result = Evaluation(Config(
        out_dir=args.out, seed=args.seed, registered=args.registered, unregistered=args.unregistered,
        quick=args.quick, images_dir=args.images_dir, outside_lab=not args.no_outside_lab,
    )).run()
    print(f"Detection rate (mode A): {result['detection']['A_explicit']['detection_rate']['value']}")


if __name__ == "__main__":
    main()
