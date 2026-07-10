#!/usr/bin/env python3
"""Replay market data and ask a bot for trade decisions at each timestamp."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd

from bots import bot_choices, make_bot


VALID_ACTIONS = {"buy", "sell", "exit", "hold"}
DEFAULT_REPLAY_DIR = Path("data/replays")


@dataclass
class Position:
    side: str
    entry_price: float
    entry_time: pd.Timestamp


@dataclass
class ExecutionConfig:
    pip_size: float = 0.0001
    spread_pips: float = 1.0
    slippage_pips: float = 0.0
    commission_percent: float = 0.0
    lot_size: float = 0.1
    units_per_lot: float = 100_000.0
    quote_currency: str = "USD"


@dataclass
class ReplayState:
    timestamp: pd.Timestamp
    row: pd.Series
    position: Position | None
    realized_return: float
    trades: int
    history: pd.DataFrame
    bid: float
    ask: float
    exit_price: float | None
    pip_size: float
    relationships: dict[str, float]

    def price_to_pips(self, price_delta: float) -> float:
        return price_delta / self.pip_size

    def pips_to_price(self, pips: float) -> float:
        return pips * self.pip_size


class TradingBot(Protocol):
    def decide(self, state: ReplayState) -> str:
        """Return one of: buy, sell, exit, hold."""


def load_market_data(path: Path, time_column: str | None) -> pd.DataFrame:
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"{path} has no data rows")

    column_map = {column.lower(): column for column in df.columns}
    timestamp_column = time_column or column_map.get("timestamp") or df.columns[0]
    source_columns = {
        "Open": column_map.get("open"),
        "High": column_map.get("high"),
        "Low": column_map.get("low"),
        "Close": column_map.get("close"),
        "Volume": column_map.get("volume"),
    }
    missing = [target for target, source in source_columns.items() if source is None]
    if missing:
        raise ValueError(f"{path} is missing columns: {missing}")

    df = df[[timestamp_column, *source_columns.values()]].copy()
    df = df.rename(columns={source: target for target, source in source_columns.items()})
    df[timestamp_column] = parse_timestamp_series(df[timestamp_column])
    for column in source_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(subset=[timestamp_column, *source_columns])
    df = df.rename(columns={timestamp_column: "timestamp"})
    return df.set_index("timestamp").sort_index()


def parse_timestamp_series(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().all():
        median = float(numeric.median())
        unit = "ms" if median > 10_000_000_000 else "s"
        return pd.to_datetime(numeric, unit=unit, utc=True, errors="coerce")
    return pd.to_datetime(series, utc=True, errors="coerce")


def infer_quote_currency(path: Path) -> str:
    symbol = path.name.split("_", 1)[0]
    parts = symbol.split("-")
    return parts[1].upper() if len(parts) == 2 else "USD"


def infer_pip_size(path: Path) -> float:
    return 0.01 if infer_quote_currency(path) == "JPY" else 0.0001


def infer_symbol(path: Path) -> str:
    symbol = path.name.split("_", 1)[0].upper()
    if "-" not in symbol and len(symbol) == 6:
        return f"{symbol[:3]}-{symbol[3:]}"
    return symbol


def load_relationships(path: Path, symbol: str) -> dict[str, float]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    matrix = payload.get("matrix", {})
    relationships = matrix.get(symbol, {})
    return {
        other: float(correlation)
        for other, correlation in relationships.items()
        if other != symbol and correlation is not None
    }


def normalize_action(action: str) -> str:
    action = action.strip().lower()
    if action not in VALID_ACTIONS:
        return "hold"
    return action


def position_return(position: Position, exit_price: float) -> float:
    if position.side == "long":
        return (exit_price - position.entry_price) / position.entry_price
    return (position.entry_price - exit_price) / position.entry_price


def entry_execution_price(action: str, bid_price: float, config: ExecutionConfig) -> float:
    spread = config.spread_pips * config.pip_size
    slippage = config.slippage_pips * config.pip_size
    if action == "buy":
        return bid_price + spread + slippage
    if action == "sell":
        return bid_price - slippage
    raise ValueError(f"{action!r} is not an entry action")


def exit_execution_price(position: Position, bid_price: float, config: ExecutionConfig) -> float:
    spread = config.spread_pips * config.pip_size
    slippage = config.slippage_pips * config.pip_size
    if position.side == "long":
        return bid_price - slippage
    return bid_price + spread + slippage


def net_position_return(
    position: Position, exit_price: float, config: ExecutionConfig
) -> tuple[float, float, float, float]:
    gross_return = position_return(position, exit_price)
    net_return = gross_return - (config.commission_percent / 100)
    units = config.lot_size * config.units_per_lot
    if position.side == "long":
        gross_pnl = (exit_price - position.entry_price) * units
    else:
        gross_pnl = (position.entry_price - exit_price) * units

    if config.quote_currency.upper() == "JPY":
        gross_pnl = gross_pnl / exit_price

    commission_cost = abs(gross_pnl) * (config.commission_percent / 100)
    net_pnl = gross_pnl - commission_cost
    return gross_return, net_return, gross_pnl, net_pnl


def replay(
    data: pd.DataFrame,
    bot: TradingBot,
    starting_balance: float,
    config: ExecutionConfig | None = None,
    relationships: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, dict[str, float]]:
    config = config or ExecutionConfig()
    relationships = relationships or {}
    position: Position | None = None
    balance = starting_balance
    realized_return = 0.0
    trade_returns: list[float] = []
    trade_pnls: list[float] = []
    rows: list[dict[str, object]] = []

    for index, (timestamp, candle) in enumerate(data.iterrows(), start=1):
        bid_price = float(candle["Close"])
        ask_price = bid_price + (config.spread_pips * config.pip_size)
        liquidation_price = (
            exit_execution_price(position, bid_price, config) if position else None
        )
        state = ReplayState(
            timestamp=timestamp,
            row=candle,
            position=position,
            realized_return=realized_return,
            trades=len(trade_returns),
            history=data.iloc[:index],
            bid=bid_price,
            ask=ask_price,
            exit_price=liquidation_price,
            pip_size=config.pip_size,
            relationships=relationships,
        )
        requested_action = normalize_action(bot.decide(state))
        action = requested_action
        close_price = bid_price
        fill_price = np.nan
        gross_trade_return = np.nan
        trade_return = np.nan
        gross_trade_pnl = np.nan
        trade_pnl = np.nan

        if position is None:
            if requested_action == "buy":
                fill_price = entry_execution_price(requested_action, close_price, config)
                position = Position("long", fill_price, timestamp)
            elif requested_action == "sell":
                fill_price = entry_execution_price(requested_action, close_price, config)
                position = Position("short", fill_price, timestamp)
            else:
                action = "hold"
        else:
            if requested_action == "exit":
                fill_price = exit_execution_price(position, close_price, config)
                gross_trade_return, trade_return, gross_trade_pnl, trade_pnl = net_position_return(
                    position, fill_price, config
                )
                balance += trade_pnl
                realized_return = (balance / starting_balance) - 1
                trade_returns.append(trade_return)
                trade_pnls.append(trade_pnl)
                position = None
            elif requested_action in {"buy", "sell"}:
                action = "hold"
            else:
                action = "hold"

        unrealized_return = 0.0
        if position:
            current_exit_price = exit_execution_price(position, close_price, config)
            _, unrealized_return, _, unrealized_pnl = net_position_return(
                position, current_exit_price, config
            )
        else:
            unrealized_pnl = 0.0

        rows.append(
            {
                "timestamp": timestamp,
                "open": candle["Open"],
                "high": candle["High"],
                "low": candle["Low"],
                "close": close_price,
                "volume": candle["Volume"],
                "requested_action": requested_action,
                "action": action,
                "position": position.side if position else "flat",
                "entry_price": position.entry_price if position else np.nan,
                "fill_price": fill_price,
                "gross_trade_return": gross_trade_return,
                "gross_trade_pnl": gross_trade_pnl,
                "trade_return": trade_return,
                "trade_pnl": trade_pnl,
                "realized_return": realized_return,
                "unrealized_return": unrealized_return,
                "unrealized_pnl": unrealized_pnl,
                "equity": balance + unrealized_pnl,
            }
        )

    if position is not None:
        last_timestamp = data.index[-1]
        last_close = float(data.iloc[-1]["Close"])
        fill_price = exit_execution_price(position, last_close, config)
        gross_trade_return, trade_return, gross_trade_pnl, trade_pnl = net_position_return(
            position, fill_price, config
        )
        balance += trade_pnl
        realized_return = (balance / starting_balance) - 1
        trade_returns.append(trade_return)
        trade_pnls.append(trade_pnl)
        rows.append(
            {
                "timestamp": last_timestamp,
                "open": np.nan,
                "high": np.nan,
                "low": np.nan,
                "close": last_close,
                "volume": np.nan,
                "requested_action": "forced_exit_end",
                "action": "exit",
                "position": "flat",
                "entry_price": position.entry_price,
                "fill_price": fill_price,
                "gross_trade_return": gross_trade_return,
                "gross_trade_pnl": gross_trade_pnl,
                "trade_return": trade_return,
                "trade_pnl": trade_pnl,
                "realized_return": realized_return,
                "unrealized_return": 0.0,
                "unrealized_pnl": 0.0,
                "equity": balance,
            }
        )

    summary = {
        "starting_balance": starting_balance,
        "ending_balance": balance,
        "total_return": (balance / starting_balance) - 1,
        "trades": float(len(trade_returns)),
        "win_rate": float(np.mean([value > 0 for value in trade_returns])) if trade_returns else 0.0,
        "average_trade_return": float(np.mean(trade_returns)) if trade_returns else 0.0,
        "best_trade_return": float(np.max(trade_returns)) if trade_returns else 0.0,
        "worst_trade_return": float(np.min(trade_returns)) if trade_returns else 0.0,
        "net_pnl": balance - starting_balance,
        "average_trade_pnl": float(np.mean(trade_pnls)) if trade_pnls else 0.0,
        "best_trade_pnl": float(np.max(trade_pnls)) if trade_pnls else 0.0,
        "worst_trade_pnl": float(np.min(trade_pnls)) if trade_pnls else 0.0,
        "pip_size": config.pip_size,
        "spread_pips": config.spread_pips,
        "slippage_pips": config.slippage_pips,
        "commission_percent": config.commission_percent,
        "lot_size": config.lot_size,
        "units_per_lot": config.units_per_lot,
        "position_units": config.lot_size * config.units_per_lot,
        "quote_currency": config.quote_currency,
        "relationship_count": float(len(relationships)),
        "average_abs_relationship": (
            float(np.mean([abs(value) for value in relationships.values()]))
            if relationships
            else 0.0
        ),
    }
    return pd.DataFrame(rows), summary


def write_report(path: Path, trades: pd.DataFrame, summary: dict[str, float]) -> None:
    with path.open("w", newline="") as file:
        trades.to_csv(file, index=False)
        file.write("\nSUMMARY\n")
        for key, value in summary.items():
            file.write(f"{key},{value}\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Replay a CSV candle file and ask a bot for each trade decision."
    )
    parser.add_argument("csv_file", type=Path, help="OHLCV CSV file to replay")
    parser.add_argument(
        "--bot",
        choices=bot_choices(),
        default="ma",
        help=(
            "Bot to use. 'ma' is moving average, 'avg-pips' buys below/sells "
            "above running average and exits at 10 pips, 'mean-reversion' trades "
            "rolling z-score extremes, 'manual' asks you each candle."
        ),
    )
    parser.add_argument(
        "--time-column",
        default=None,
        help="Timestamp column. Default: first column in the CSV.",
    )
    parser.add_argument(
        "--starting-balance",
        type=float,
        default=10_000.0,
        help="Starting account balance. Default: 10000.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="CSV report path. Default: data/replays/<input-stem>_<bot>_replay.csv",
    )
    parser.add_argument(
        "--pip-size",
        type=float,
        default=None,
        help="Pip size for this instrument. Default: inferred from CSV symbol.",
    )
    parser.add_argument(
        "--spread-pips",
        type=float,
        default=1.0,
        help="Bid/ask spread in pips. Default: 1.0.",
    )
    parser.add_argument(
        "--slippage-pips",
        type=float,
        default=0.0,
        help="Adverse slippage per fill in pips. Default: 0.0.",
    )
    parser.add_argument(
        "--commission-percent",
        type=float,
        default=0.0,
        help="Commission percent charged per completed trade. Default: 0.0.",
    )
    parser.add_argument(
        "--lot-size",
        type=float,
        default=0.1,
        help="Position size in standard lots. Default: 0.1.",
    )
    parser.add_argument(
        "--units-per-lot",
        type=float,
        default=100_000.0,
        help="Units per standard lot. Default: 100000.",
    )
    parser.add_argument(
        "--quote-currency",
        default=None,
        help="Quote currency for P&L conversion. Default: inferred from CSV symbol.",
    )
    parser.add_argument(
        "--relationships",
        type=Path,
        default=Path("data/relationships/relationship_matrix.json"),
        help="Relationship matrix JSON. Default: data/relationships/relationship_matrix.json.",
    )
    args = parser.parse_args()

    data = load_market_data(args.csv_file, args.time_column)
    config = ExecutionConfig(
        pip_size=args.pip_size if args.pip_size is not None else infer_pip_size(args.csv_file),
        spread_pips=args.spread_pips,
        slippage_pips=args.slippage_pips,
        commission_percent=args.commission_percent,
        lot_size=args.lot_size,
        units_per_lot=args.units_per_lot,
        quote_currency=args.quote_currency or infer_quote_currency(args.csv_file),
    )
    symbol = infer_symbol(args.csv_file)
    relationships = load_relationships(args.relationships, symbol)
    trades, summary = replay(
        data, make_bot(args.bot), args.starting_balance, config, relationships
    )
    output = args.output or DEFAULT_REPLAY_DIR / f"{args.csv_file.stem}_{args.bot}_replay.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    write_report(output, trades, summary)

    print(f"Replay file: {args.csv_file}")
    print(f"Bot: {args.bot}")
    print(f"Rows replayed: {len(data)}")
    print(f"Trades: {int(summary['trades'])}")
    print(f"Starting balance: {summary['starting_balance']:.2f}")
    print(f"Ending balance: {summary['ending_balance']:.2f}")
    print(f"Total return: {summary['total_return']:.4%}")
    print(f"Net P&L: {summary['net_pnl']:.2f}")
    print(f"Lot size: {summary['lot_size']:.2f}")
    print(f"Position units: {summary['position_units']:.0f}")
    print(f"Spread: {summary['spread_pips']:.2f} pips")
    print(f"Slippage: {summary['slippage_pips']:.2f} pips per fill")
    print(f"Commission: {summary['commission_percent']:.4f}% per completed trade")
    print(f"Win rate: {summary['win_rate']:.2%}")
    print(f"Average trade return: {summary['average_trade_return']:.4%}")
    print(f"Best trade return: {summary['best_trade_return']:.4%}")
    print(f"Worst trade return: {summary['worst_trade_return']:.4%}")
    print(f"Report written to: {output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
