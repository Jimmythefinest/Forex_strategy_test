# Tradebot Replay Framework

A lightweight Python trading replay engine with frontend visualization support.
The project replays candle market data, runs configurable trading bots, and exposes results through a React-based UI or CLI reports.

## Key features

- Replay OHLCV CSV market data with trading bots
- Generate trade-by-trade reports and summary statistics
- REST API server for a frontend replay viewer
- Built-in support for multiple bot implementations
- Relationship matrix integration for symbol correlation data

## Repository structure

- `server.py` - HTTP server serving the React frontend and replay API
- `trade_replayer.py` - CLI replay engine for CSV files and bot strategies
- `bots/` - Trading bot implementations and factory loader
- `data/charts/` - Market data CSV files used for replay
- `data/relationships/` - Correlation/relationship matrix JSON
- `frontend/` - React/Vite frontend application
- `requirements.txt` - Python dependencies

## Python dependencies

Create and activate a virtual environment, then install the Python dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Required packages:

- `pandas`
- `numpy`

## Running the backend server

Build the frontend first, then start the Python server.

```bash
cd /home/jimmy/Documents/python/tradebot
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cd /home/jimmy/Documents/python/tradebot/frontend
npm install
npm run build
cd /home/jimmy/Documents/python/tradebot
python server.py
```

Then open:

```text
http://127.0.0.1:8000
```

## Using the replay CLI

Run a replay directly from the command line:

```bash
python trade_replayer.py data/charts/EUR-USD_1Minute_BID_2026-05-22_23_59-23_59_Etc_UTC.csv --bot ma
```

Common options:

- `--bot` — bot name (e.g. `ma`, `avg-pips`, `mean-reversion`, `manual`)
- `--starting-balance` — starting account balance
- `--spread-pips` — bid/ask spread in pips
- `--slippage-pips` — slippage per fill in pips
- `--commission-percent` — commission charged per trade
- `--lot-size` — size in standard lots
- `--units-per-lot` — units per standard lot
- `--relationships` — optional relationship matrix JSON path

Output defaults to `data/replays/<input>_<bot>_replay.csv`.

## API endpoints

When `server.py` is running, the following REST endpoints are available:

- `GET /api/files` — available market CSV files
- `GET /api/bots` — available bot names
- `GET /api/relationships` — relationship matrix JSON
- `GET /api/replay` — replay payload for a selected file and bot

Example replay request:

```text
http://127.0.0.1:8000/api/replay?csv=EUR-USD_1Minute_BID_2026-05-22_23_59-23_59_Etc_UTC.csv&bot=ma
```

## Frontend

The frontend is a Vite React app in `frontend/`.

Commands:

```bash
cd frontend
npm install
npm run dev
npm run build
```

## Bot implementations

Available bot modules include:

- `adaptive_ensemble`
- `average_price_pip_target`
- `candle_volatility`
- `inverse_candle_volatility`
- `manual_chat`
- `mean_reversion`
- `moving_average`
- `relationship_average`

## Notes

- The server expects frontend build output in `frontend/dist`
- CSV files should contain OHLCV data with a timestamp column
- Pip size is inferred from the symbol quote currency (JPY uses `0.01`, others use `0.0001`)

## License

This repository does not include an explicit license file.
