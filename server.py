#!/usr/bin/env python3
"""HTTP server for the trade replay React frontend."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

from bots import available_bots, make_bot
from trade_replayer import (
    ExecutionConfig,
    infer_symbol,
    load_market_data,
    load_relationships,
    replay,
)


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "frontend" / "dist"
CHARTS_DIR = ROOT / "data" / "charts"
RELATIONSHIPS_PATH = ROOT / "data" / "relationships" / "relationship_matrix.json"
DEFAULT_CSV = "EUR-USD_1Minute_BID_2026-05-22_23_59-23_59_Etc_UTC.csv"


def json_default(value: object) -> object:
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        if np.isnan(value):
            return None
        return float(value)
    if pd.isna(value):
        return None
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


def clean_json(value: object) -> object:
    if isinstance(value, dict):
        return {key: clean_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_json(item) for item in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if np.isnan(value) else float(value)
    if isinstance(value, float):
        return None if np.isnan(value) else value
    if pd.isna(value):
        return None
    return value


def csv_files() -> list[str]:
    return sorted(path.name for path in CHARTS_DIR.glob("*.csv"))


def safe_csv_path(name: str) -> Path:
    path = (CHARTS_DIR / name).resolve()
    if path.parent != CHARTS_DIR or path.suffix.lower() != ".csv" or not path.exists():
        raise ValueError(f"Unknown CSV file: {name}")
    return path


def parse_float(params: dict[str, list[str]], name: str, default: float) -> float:
    raw_value = params.get(name, [str(default)])[0]
    try:
        return float(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


def quote_currency(csv_name: str) -> str:
    symbol = csv_name.split("_", 1)[0]
    parts = symbol.split("-")
    return parts[1].upper() if len(parts) == 2 else "USD"


def default_pip_size(csv_name: str) -> float:
    return 0.01 if quote_currency(csv_name) == "JPY" else 0.0001


def build_replay_payload(
    csv_name: str, bot_name: str, config: ExecutionConfig
) -> dict[str, object]:
    csv_path = safe_csv_path(csv_name)
    data = load_market_data(csv_path, None)
    relationships = load_relationships(RELATIONSHIPS_PATH, infer_symbol(csv_path))
    replay_rows, summary = replay(
        data, make_bot(bot_name), 10_000.0, config, relationships
    )

    candles = [
        {
            "time": timestamp.isoformat(),
            "open": float(row["Open"]),
            "high": float(row["High"]),
            "low": float(row["Low"]),
            "close": float(row["Close"]),
            "volume": float(row["Volume"]),
        }
        for timestamp, row in data.iterrows()
    ]

    events = replay_rows[
        replay_rows["action"].isin(["buy", "sell", "exit"])
        | replay_rows["requested_action"].eq("forced_exit_end")
    ].copy()
    trades = clean_json(events.to_dict(orient="records"))

    return {
        "csv": csv_name,
        "bot": bot_name,
        "candles": candles,
        "trades": trades,
        "summary": clean_json(summary),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/files":
            self.send_json({"files": csv_files(), "default": DEFAULT_CSV})
            return

        if parsed.path == "/api/bots":
            self.send_json({"bots": available_bots(), "default": "avg-pips"})
            return

        if parsed.path == "/api/relationships":
            if RELATIONSHIPS_PATH.exists():
                self.send_json(json.loads(RELATIONSHIPS_PATH.read_text(encoding="utf-8")))
            else:
                self.send_json({"matrix": {}, "strongest": {}})
            return

        if parsed.path == "/api/replay":
            params = parse_qs(parsed.query)
            csv_name = params.get("csv", [DEFAULT_CSV])[0]
            bot_name = params.get("bot", ["ma"])[0]
            config = ExecutionConfig(
                pip_size=parse_float(params, "pipSize", default_pip_size(csv_name)),
                spread_pips=parse_float(params, "spreadPips", 1.0),
                slippage_pips=parse_float(params, "slippagePips", 0.0),
                commission_percent=parse_float(params, "commissionPercent", 0.0),
                lot_size=parse_float(params, "lotSize", 0.1),
                units_per_lot=parse_float(params, "unitsPerLot", 100_000.0),
                quote_currency=quote_currency(csv_name),
            )
            try:
                self.send_json(build_replay_payload(csv_name, bot_name, config))
            except Exception as exc:
                self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self.serve_static(parsed.path)

    def serve_static(self, request_path: str) -> None:
        if not DIST.exists():
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()
            self.wfile.write(b"Build the frontend first: npm run build")
            return

        relative = request_path.lstrip("/") or "index.html"
        path = (DIST / relative).resolve()
        if path.is_dir():
            path = path / "index.html"
        if DIST not in path.parents and path != DIST:
            self.send_response(HTTPStatus.FORBIDDEN)
            self.end_headers()
            return
        if not path.exists():
            path = DIST / "index.html"

        content_type, _ = mimetypes.guess_type(path)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.end_headers()
        self.wfile.write(path.read_bytes())

    def send_json(self, payload: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(clean_json(payload), default=json_default, allow_nan=False).encode(
            "utf-8"
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Trade replayer server running at http://127.0.0.1:8000")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
