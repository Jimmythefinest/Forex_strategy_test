#!/usr/bin/env python3
"""Test correlation between two CSV files using pandas and numpy."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def load_csv(path: Path, time_column: str | None, value_column: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"{path} has no data rows")

    timestamp_column = time_column or df.columns[0]
    missing = [column for column in (timestamp_column, value_column) if column not in df]
    if missing:
        raise ValueError(
            f"{path} is missing {missing}; available columns: {list(df.columns)}"
        )

    df = df[[timestamp_column, value_column]].copy()
    df[timestamp_column] = pd.to_datetime(df[timestamp_column], errors="coerce")
    df[value_column] = pd.to_numeric(df[value_column], errors="coerce")
    df = df.dropna(subset=[timestamp_column, value_column])
    df = df.rename(columns={timestamp_column: "timestamp", value_column: "value"})
    return df.set_index("timestamp").sort_index()


def describe(value: float) -> str:
    if value >= 0.8:
        label = "strong positive"
    elif value >= 0.5:
        label = "moderate positive"
    elif value > -0.5:
        label = "weak or no linear"
    elif value > -0.8:
        label = "moderate negative"
    else:
        label = "strong negative"
    return f"{value:.6f} ({label})"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Align two CSV files by timestamp and calculate correlation."
    )
    parser.add_argument("file1", type=Path, help="First CSV file")
    parser.add_argument("file2", type=Path, help="Second CSV file")
    parser.add_argument(
        "-c",
        "--column",
        default="Close",
        help="Numeric column to compare. Default: Close",
    )
    parser.add_argument(
        "-t",
        "--time-column",
        default=None,
        help="Timestamp column. Default: first column in each CSV",
    )
    args = parser.parse_args()

    first = load_csv(args.file1, args.time_column, args.column)
    second = load_csv(args.file2, args.time_column, args.column)

    aligned = pd.concat(
        [first["value"].rename("file1"), second["value"].rename("file2")],
        axis=1,
        join="inner",
    ).dropna()

    if len(aligned) < 2:
        raise ValueError("need at least two matching timestamps between the files")

    price_correlation = aligned["file1"].corr(aligned["file2"])
    returns = aligned.pct_change().replace([np.inf, -np.inf], np.nan).dropna()

    if len(returns) < 2:
        raise ValueError("need at least two return values to calculate return correlation")

    return_correlation = returns["file1"].corr(returns["file2"])

    print(f"File 1: {args.file1}")
    print(f"File 2: {args.file2}")
    print(f"Compared column: {args.column}")
    print(f"Aligned timestamps: {len(aligned)}")
    print(f"First timestamp: {aligned.index[0]}")
    print(f"Last timestamp: {aligned.index[-1]}")
    print()
    print(f"{args.column} price correlation: {describe(price_correlation)}")
    print(f"{args.column} return correlation: {describe(return_correlation)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
