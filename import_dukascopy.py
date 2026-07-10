#!/usr/bin/env python3
"""Import dukascopy-node CSV downloads into data/charts candles."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from trade_replayer import parse_timestamp_series


DEFAULT_SOURCE = Path("dukascopy-node/download")
DEFAULT_OUTPUT = Path("data/charts")


def symbol_from_filename(path: Path) -> str:
    token = path.stem.split("-", 1)[0].upper()
    if len(token) == 6:
        return f"{token[:3]}-{token[3:]}"
    return token


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def read_source(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"{path} has no data rows")
    df.columns = [column.strip() for column in df.columns]
    return df


def ticks_to_candles(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    columns = {column.lower(): column for column in df.columns}
    timestamp_column = columns.get("timestamp") or df.columns[0]
    bid_column = columns.get("bidprice")
    if bid_column is None:
        raise ValueError("tick import requires bidPrice column")

    ticks = df[[timestamp_column, bid_column]].copy()
    ticks[timestamp_column] = parse_timestamp_series(ticks[timestamp_column])
    ticks[bid_column] = pd.to_numeric(ticks[bid_column], errors="coerce")
    ticks = ticks.dropna().set_index(timestamp_column).sort_index()

    ohlc = ticks[bid_column].resample(interval).ohlc()
    volume = ticks[bid_column].resample(interval).count().rename("Volume")
    candles = pd.concat([ohlc, volume], axis=1).dropna()
    candles = candles.rename(
        columns={"open": "Open", "high": "High", "low": "Low", "close": "Close"}
    )
    return candles


def normalize_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    columns = {column.lower(): column for column in df.columns}
    timestamp_column = columns.get("timestamp") or df.columns[0]
    required = ["open", "high", "low", "close"]
    missing = [column for column in required if column not in columns]
    if missing:
        raise ValueError(f"OHLC import missing columns: {missing}")

    candles = df[
        [timestamp_column, *(columns[column] for column in required)]
    ].copy()
    if "volume" in columns:
        candles[columns["volume"]] = df[columns["volume"]]
    else:
        candles["Volume"] = 0
    candles[timestamp_column] = parse_timestamp_series(candles[timestamp_column])
    rename_map = {
        timestamp_column: "timestamp",
        columns["open"]: "Open",
        columns["high"]: "High",
        columns["low"]: "Low",
        columns["close"]: "Close",
    }
    if "volume" in columns:
        rename_map[columns["volume"]] = "Volume"
    candles = candles.rename(columns=rename_map)
    for column in ["Open", "High", "Low", "Close", "Volume"]:
        candles[column] = pd.to_numeric(candles[column], errors="coerce")
    return candles.dropna().set_index("timestamp").sort_index()


def import_file(path: Path, output_dir: Path, interval: str) -> Path:
    df = read_source(path)
    columns = {column.lower() for column in df.columns}
    if {"askprice", "bidprice"}.issubset(columns):
        candles = ticks_to_candles(df, interval)
    else:
        candles = normalize_ohlc(df)

    if candles.empty:
        raise ValueError(f"{path} produced no candles")

    symbol = symbol_from_filename(path)
    start = candles.index[0].strftime("%Y-%m-%d_%H_%M")
    end = candles.index[-1].strftime("%Y-%m-%d_%H_%M")
    output_name = safe_name(f"{symbol}_{interval}_BID_{start}-{end}_Dukascopy.csv")
    output_path = output_dir / output_name

    output_dir.mkdir(parents=True, exist_ok=True)
    candles = candles.reset_index().rename(columns={candles.index.name or "index": "Etc/UTC"})
    candles.to_csv(output_path, index=False)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert dukascopy-node CSV downloads into chart OHLCV CSVs."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="CSV files to import. Default: dukascopy-node/download/*.csv",
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--interval", default="1min", help="Pandas resample interval")
    args = parser.parse_args()

    paths = args.paths or sorted(args.source.glob("*.csv"))
    if not paths:
        raise ValueError(f"no CSV files found in {args.source}")

    for path in paths:
        output_path = import_file(path, args.output, args.interval)
        print(f"Imported {path} -> {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
