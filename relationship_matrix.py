#!/usr/bin/env python3
"""Build a return-correlation relationship matrix from chart CSVs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from trade_replayer import load_market_data


DEFAULT_CHARTS_DIR = Path("data/charts")
DEFAULT_OUTPUT_DIR = Path("data/relationships")


def symbol_from_chart(path: Path) -> str:
    symbol = path.name.split("_", 1)[0].upper()
    if "-" not in symbol and len(symbol) == 6:
        return f"{symbol[:3]}-{symbol[3:]}"
    return symbol


def load_returns(path: Path, interval: str) -> pd.Series:
    data = load_market_data(path, None)
    closes = data["Close"].resample(interval).last().dropna()
    returns = closes.pct_change().dropna()
    return returns.rename(symbol_from_chart(path))


def strongest_relationships(matrix: pd.DataFrame, top_n: int) -> dict[str, list[dict[str, float]]]:
    relationships: dict[str, list[dict[str, float]]] = {}
    for symbol in matrix.columns:
        ranked = (
            matrix[symbol]
            .drop(labels=[symbol], errors="ignore")
            .dropna()
            .sort_values(key=lambda values: values.abs(), ascending=False)
            .head(top_n)
        )
        relationships[symbol] = [
            {"symbol": other, "correlation": float(correlation)}
            for other, correlation in ranked.items()
        ]
    return relationships


def build_matrix(charts_dir: Path, interval: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    series_by_symbol = {}
    for path in sorted(charts_dir.glob("*.csv")):
        try:
            returns = load_returns(path, interval)
        except Exception as exc:
            print(f"Skipped {path}: {exc}")
            continue
        if len(returns) >= 3:
            symbol = returns.name
            if symbol in series_by_symbol:
                series_by_symbol[symbol] = pd.concat(
                    [series_by_symbol[symbol], returns]
                ).sort_index()
                series_by_symbol[symbol] = series_by_symbol[symbol][
                    ~series_by_symbol[symbol].index.duplicated(keep="last")
                ]
            else:
                series_by_symbol[symbol] = returns

    if len(series_by_symbol) < 2:
        raise ValueError("need at least two chart CSVs with returns")

    symbols = sorted(series_by_symbol)
    matrix = pd.DataFrame(index=symbols, columns=symbols, dtype=float)
    observations = pd.DataFrame(index=symbols, columns=symbols, dtype=float)

    for left in symbols:
        for right in symbols:
            if left == right:
                matrix.loc[left, right] = 1.0
                observations.loc[left, right] = len(series_by_symbol[left])
                continue

            aligned = pd.concat(
                [series_by_symbol[left], series_by_symbol[right]],
                axis=1,
                join="inner",
            ).dropna()
            observations.loc[left, right] = len(aligned)
            matrix.loc[left, right] = (
                float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1]))
                if len(aligned) >= 3
                else float("nan")
            )

    return matrix, observations


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute correlation matrix for chart CSVs.")
    parser.add_argument("--charts-dir", type=Path, default=DEFAULT_CHARTS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--interval", default="5min")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    matrix, observations = build_matrix(args.charts_dir, args.interval)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = args.output_dir / "relationship_matrix.csv"
    json_path = args.output_dir / "relationship_matrix.json"
    matrix.to_csv(csv_path)

    payload = {
        "interval": args.interval,
        "observations": {
            symbol: {
                other: int(value)
                for other, value in observations[symbol].dropna().items()
            }
            for symbol in observations.columns
        },
        "symbols": list(matrix.columns),
        "matrix": {
            symbol: {
                other: float(correlation)
                for other, correlation in matrix[symbol].dropna().items()
            }
            for symbol in matrix.columns
        },
        "strongest": strongest_relationships(matrix, args.top),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"Wrote {csv_path}")
    print(f"Wrote {json_path}")
    print(f"Symbols: {len(matrix.columns)}")
    print(f"Pairwise observation max: {int(observations.max().max())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
