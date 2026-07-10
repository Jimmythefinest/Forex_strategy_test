import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API_BASE = import.meta.env.DEV ? "http://127.0.0.1:8000" : "";

function formatPercent(value) {
  return `${(Number(value || 0) * 100).toFixed(3)}%`;
}

function formatMoney(value) {
  return Number(value || 0).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function inferPipSize(fileName) {
  const symbol = (fileName || "").split("_")[0] || "";
  return symbol.endsWith("-JPY") ? "0.01" : "0.0001";
}

function formatPrice(value) {
  return Number(value || 0).toFixed(5);
}

function Summary({ summary }) {
  const stats = [
    ["Ending balance", `$${formatMoney(summary?.ending_balance)}`],
    ["Net P&L", `$${formatMoney(summary?.net_pnl)}`],
    ["Total return", formatPercent(summary?.total_return)],
    ["Trades", Number(summary?.trades || 0).toFixed(0)],
    ["Win rate", formatPercent(summary?.win_rate)],
    ["Avg trade", formatPercent(summary?.average_trade_return)],
    ["Best trade", formatPercent(summary?.best_trade_return)],
    ["Worst trade", formatPercent(summary?.worst_trade_return)],
  ];

  return (
    <section className="summary">
      {stats.map(([label, value]) => (
        <div className="stat" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </section>
  );
}

function TotalStats({ aggregate }) {
  const value = aggregate.loading
    ? "Loading..."
    : aggregate.error
      ? "Unavailable"
      : formatPercent(aggregate.averageWinRate);

  return (
    <section className="total-strip">
      <div>
        <span>Total win rate</span>
        <strong>{value}</strong>
      </div>
      <small>
        {aggregate.completed}/{aggregate.total} CSVs
      </small>
    </section>
  );
}

function CandleChart({ candles, trades }) {
  const width = 1180;
  const height = 520;
  const padding = { top: 18, right: 72, bottom: 44, left: 58 };
  const markerByTime = useMemo(() => {
    const map = new Map();
    for (const trade of trades) {
      if (!["buy", "sell", "exit"].includes(trade.action)) continue;
      const key = new Date(trade.timestamp).getTime();
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(trade);
    }
    return map;
  }, [trades]);

  const model = useMemo(() => {
    if (!candles.length) return null;
    const highs = candles.map((candle) => candle.high);
    const lows = candles.map((candle) => candle.low);
    const min = Math.min(...lows);
    const max = Math.max(...highs);
    const range = max - min || 1;
    const chartWidth = width - padding.left - padding.right;
    const chartHeight = height - padding.top - padding.bottom;
    const candleGap = chartWidth / candles.length;
    const bodyWidth = Math.max(2, Math.min(9, candleGap * 0.62));

    const x = (index) => padding.left + index * candleGap + candleGap / 2;
    const y = (price) => padding.top + ((max - price) / range) * chartHeight;

    const ticks = Array.from({ length: 6 }, (_, index) => {
      const price = min + (range * index) / 5;
      return { price, y: y(price) };
    }).reverse();

    return { x, y, ticks, bodyWidth, chartWidth, chartHeight };
  }, [candles]);

  if (!model) {
    return <div className="chart-empty">No replay data loaded</div>;
  }

  return (
    <div className="chart-shell">
      <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img">
        <rect x="0" y="0" width={width} height={height} className="chart-bg" />
        {model.ticks.map((tick) => (
          <g key={tick.price}>
            <line
              x1={padding.left}
              x2={width - padding.right}
              y1={tick.y}
              y2={tick.y}
              className="grid-line"
            />
            <text x={width - 12} y={tick.y + 4} className="axis-text" textAnchor="end">
              {formatPrice(tick.price)}
            </text>
          </g>
        ))}

        {candles.map((candle, index) => {
          const x = model.x(index);
          const openY = model.y(candle.open);
          const closeY = model.y(candle.close);
          const highY = model.y(candle.high);
          const lowY = model.y(candle.low);
          const rising = candle.close >= candle.open;
          const bodyTop = Math.min(openY, closeY);
          const bodyHeight = Math.max(1, Math.abs(closeY - openY));
          const colorClass = rising ? "candle-up" : "candle-down";
          const markers = markerByTime.get(new Date(candle.time).getTime()) || [];

          return (
            <g key={candle.time}>
              <line x1={x} x2={x} y1={highY} y2={lowY} className={colorClass} />
              <rect
                x={x - model.bodyWidth / 2}
                y={bodyTop}
                width={model.bodyWidth}
                height={bodyHeight}
                rx="1.5"
                className={colorClass}
              />
              {markers.map((trade, markerIndex) => {
                const isEntry = trade.action === "buy" || trade.action === "sell";
                const markerY = isEntry ? lowY + 18 + markerIndex * 15 : highY - 18 - markerIndex * 15;
                const markerClass =
                  trade.action === "buy"
                    ? "marker-buy"
                    : trade.action === "sell"
                      ? "marker-sell"
                      : "marker-exit";
                return (
                  <g key={`${trade.timestamp}-${trade.action}-${markerIndex}`}>
                    <circle cx={x} cy={markerY} r="5.5" className={markerClass} />
                    <text x={x} y={markerY - 9} className="marker-text" textAnchor="middle">
                      {trade.action.toUpperCase()}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}

        <text x={padding.left} y={height - 14} className="axis-text">
          {new Date(candles[0].time).toLocaleTimeString()}
        </text>
        <text x={width - padding.right} y={height - 14} className="axis-text" textAnchor="end">
          {new Date(candles[candles.length - 1].time).toLocaleTimeString()}
        </text>
      </svg>
    </div>
  );
}

function TradeTable({ trades }) {
  const visibleTrades = trades.filter((trade) => ["buy", "sell", "exit"].includes(trade.action));
  return (
    <section className="panel trade-panel">
      <div className="panel-title">
        <h2>Trades</h2>
        <span>{visibleTrades.length} events</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Action</th>
              <th>Close</th>
              <th>Fill</th>
              <th>Position</th>
              <th>Gross</th>
              <th>P&L</th>
              <th>Trade Return</th>
              <th>Equity</th>
            </tr>
          </thead>
          <tbody>
            {visibleTrades.map((trade, index) => (
              <tr key={`${trade.timestamp}-${index}`}>
                <td>{new Date(trade.timestamp).toLocaleTimeString()}</td>
                <td>
                  <span className={`pill ${trade.action}`}>{trade.action}</span>
                </td>
                <td>{formatPrice(trade.close)}</td>
                <td>{trade.fill_price == null ? "" : formatPrice(trade.fill_price)}</td>
                <td>{trade.position}</td>
                <td>
                  {trade.gross_trade_return == null ? "" : formatPercent(trade.gross_trade_return)}
                </td>
                <td>{trade.trade_pnl == null ? "" : `$${formatMoney(trade.trade_pnl)}`}</td>
                <td>{trade.trade_return == null ? "" : formatPercent(trade.trade_return)}</td>
                <td>${formatMoney(trade.equity)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function App() {
  const [files, setFiles] = useState([]);
  const [bots, setBots] = useState([]);
  const [csv, setCsv] = useState("");
  const [bot, setBot] = useState("avg-pips");
  const [costs, setCosts] = useState({
    pipSize: "0.0001",
    spreadPips: "1.0",
    slippagePips: "0.0",
    commissionPercent: "0.0",
    lotSize: "0.1",
    unitsPerLot: "100000",
  });
  const [replay, setReplay] = useState(null);
  const [aggregate, setAggregate] = useState({
    averageWinRate: 0,
    completed: 0,
    total: 0,
    loading: false,
    error: "",
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE}/api/files`).then((response) => response.json()),
      fetch(`${API_BASE}/api/bots`).then((response) => response.json()),
    ])
      .then(([filesPayload, botsPayload]) => {
        const discoveredBots = botsPayload.bots || [];
        setFiles(filesPayload.files || []);
        const defaultCsv = filesPayload.default || filesPayload.files?.[0] || "";
        setCsv(defaultCsv);
        setCosts((current) => ({ ...current, pipSize: inferPipSize(defaultCsv) }));
        setBots(discoveredBots);
        setBot(botsPayload.default || discoveredBots[0]?.name || "avg-pips");
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    fetch(`${API_BASE}/api/bots`)
      .then((response) => response.json())
      .then((payload) => {
        const discoveredBots = payload.bots || [];
        setBots(discoveredBots);
        if (discoveredBots.length && !discoveredBots.some((item) => item.name === bot)) {
          setBot(payload.default || discoveredBots[0].name);
        }
      })
      .catch((err) => setError(err.message));
  }, [bot]);

  useEffect(() => {
    if (!csv) return;
    setLoading(true);
    setError("");
    const params = new URLSearchParams({
      csv,
      bot,
      pipSize: costs.pipSize,
      spreadPips: costs.spreadPips,
      slippagePips: costs.slippagePips,
      commissionPercent: costs.commissionPercent,
      lotSize: costs.lotSize,
      unitsPerLot: costs.unitsPerLot,
    });
    fetch(`${API_BASE}/api/replay?${params.toString()}`)
      .then((response) => response.json())
      .then((payload) => {
        if (payload.error) throw new Error(payload.error);
        setReplay(payload);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [csv, bot, costs]);

  useEffect(() => {
    if (!files.length || !bot) return;

    const controller = new AbortController();
    setAggregate({
      averageWinRate: 0,
      completed: 0,
      total: files.length,
      loading: true,
      error: "",
    });

    Promise.all(
      files.map((file) => {
        const params = new URLSearchParams({
          csv: file,
          bot,
          pipSize: inferPipSize(file),
          spreadPips: costs.spreadPips,
          slippagePips: costs.slippagePips,
          commissionPercent: costs.commissionPercent,
          lotSize: costs.lotSize,
          unitsPerLot: costs.unitsPerLot,
        });
        return fetch(`${API_BASE}/api/replay?${params.toString()}`, {
          signal: controller.signal,
        })
          .then((response) => response.json())
          .then((payload) => {
            if (payload.error) throw new Error(payload.error);
            setAggregate((current) => ({
              ...current,
              completed: Math.min(current.completed + 1, current.total),
            }));
            return Number(payload.summary?.win_rate || 0);
          });
      }),
    )
      .then((winRates) => {
        const averageWinRate =
          winRates.reduce((total, value) => total + value, 0) / winRates.length;
        setAggregate({
          averageWinRate,
          completed: files.length,
          total: files.length,
          loading: false,
          error: "",
        });
      })
      .catch((err) => {
        if (err.name === "AbortError") return;
        setAggregate((current) => ({
          ...current,
          loading: false,
          error: err.message,
        }));
      });

    return () => controller.abort();
  }, [
    files,
    bot,
    costs.spreadPips,
    costs.slippagePips,
    costs.commissionPercent,
    costs.lotSize,
    costs.unitsPerLot,
  ]);

  function updateCost(name, value) {
    setCosts((current) => ({ ...current, [name]: value }));
  }

  function updateCsv(value) {
    setCsv(value);
    setCosts((current) => ({ ...current, pipSize: inferPipSize(value) }));
  }

  return (
    <main>
      <header className="topbar">
        <div>
          <h1>Trade Replayer</h1>
          <p>Minute candles, bot decisions, and replay returns</p>
        </div>
        <div className="controls">
          <label className="select-field">
            <span>CSV</span>
            <select value={csv} onChange={(event) => updateCsv(event.target.value)}>
              {files.map((file) => (
                <option key={file} value={file}>
                  {file}
                </option>
              ))}
            </select>
          </label>
          <label className="select-field bot-select">
            <span>Bot</span>
            <select value={bot} onChange={(event) => setBot(event.target.value)}>
              {bots.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </header>

      <section className="cost-bar">
        <label>
          <span>Lot size</span>
          <input
            type="number"
            step="0.01"
            min="0"
            value={costs.lotSize}
            onChange={(event) => updateCost("lotSize", event.target.value)}
          />
        </label>
        <label>
          <span>Units / lot</span>
          <input
            type="number"
            step="1000"
            min="1"
            value={costs.unitsPerLot}
            onChange={(event) => updateCost("unitsPerLot", event.target.value)}
          />
        </label>
        <label>
          <span>Pip size</span>
          <input
            type="number"
            step="0.00001"
            min="0"
            value={costs.pipSize}
            onChange={(event) => updateCost("pipSize", event.target.value)}
          />
        </label>
        <label>
          <span>Spread pips</span>
          <input
            type="number"
            step="0.1"
            min="0"
            value={costs.spreadPips}
            onChange={(event) => updateCost("spreadPips", event.target.value)}
          />
        </label>
        <label>
          <span>Slippage pips</span>
          <input
            type="number"
            step="0.1"
            min="0"
            value={costs.slippagePips}
            onChange={(event) => updateCost("slippagePips", event.target.value)}
          />
        </label>
        <label>
          <span>Commission %</span>
          <input
            type="number"
            step="0.001"
            min="0"
            value={costs.commissionPercent}
            onChange={(event) => updateCost("commissionPercent", event.target.value)}
          />
        </label>
      </section>

      {error && <div className="error">{error}</div>}
      <TotalStats aggregate={aggregate} />
      {loading && <div className="loading">Loading replay...</div>}

      {replay && !loading && (
        <>
          <Summary summary={replay.summary} />
          <section className="panel">
            <div className="panel-title">
              <h2>Candles</h2>
              <span>{replay.candles.length} bars</span>
            </div>
            <CandleChart candles={replay.candles} trades={replay.trades} />
          </section>
          <TradeTable trades={replay.trades} />
        </>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
