#!/usr/bin/env python3
"""Download a basket of Dukascopy FX CSVs and import them into data/charts."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from import_dukascopy import import_file


DEFAULT_INSTRUMENTS = [
    "eurusd",
    "gbpusd",
    "usdjpy",
    "usdchf",
    "audusd",
    "usdcad",
    "nzdusd",
    "eurjpy",
    "gbpjpy",
    "audjpy",
    "cadjpy",
    "chfjpy",
    "eurgbp",
    "eurchf",
    "euraud",
    "eurcad",
    "gbpchf",
    "gbpaud",
    "gbpcad",
    "audcad",
    "audchf",
    "audnzd",
    "cadchf",
    "nzdjpy",
    "nzdchf",
    "nzdcad",
]


def run_download(
    cli: Path,
    instrument: str,
    date_from: str,
    date_to: str,
    timeframe: str,
    download_dir: Path,
) -> None:
    command = [
        str(cli),
        "-i",
        instrument,
        "-from",
        date_from,
        "-to",
        date_to,
        "-t",
        timeframe,
        "-p",
        "bid",
        "-f",
        "csv",
        "-dir",
        str(download_dir),
        "-s",
        "-r",
        "2",
        "-rp",
        "1000",
    ]
    subprocess.run(command, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download common FX pairs from Dukascopy.")
    parser.add_argument("--from-date", default="2026-05-21")
    parser.add_argument("--to-date", default="2026-05-22")
    parser.add_argument("--timeframe", default="m1")
    parser.add_argument("--download-dir", type=Path, default=Path("dukascopy-node/download"))
    parser.add_argument("--charts-dir", type=Path, default=Path("data/charts"))
    parser.add_argument(
        "--cli",
        type=Path,
        default=Path("dukascopy-node/node_modules/.bin/dukascopy-node"),
    )
    parser.add_argument(
        "instruments",
        nargs="*",
        help="Instrument ids, e.g. eurusd gbpusd. Default: common FX basket.",
    )
    args = parser.parse_args()

    instruments = args.instruments or DEFAULT_INSTRUMENTS
    args.download_dir.mkdir(parents=True, exist_ok=True)
    args.charts_dir.mkdir(parents=True, exist_ok=True)

    for instrument in instruments:
        print(f"Downloading {instrument}...")
        run_download(
            args.cli,
            instrument,
            args.from_date,
            args.to_date,
            args.timeframe,
            args.download_dir,
        )

    for path in sorted(args.download_dir.glob("*.csv")):
        try:
            output_path = import_file(path, args.charts_dir, "1min")
            print(f"Imported {output_path}")
        except Exception as exc:
            print(f"Skipped {path}: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
