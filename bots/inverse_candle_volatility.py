from __future__ import annotations


BOT_NAME = "inverse-candle-volatility"
BOT_LABEL = "Inverse candle volatility"
BOT_CLASS = "InverseCandleVolatilityBot"


class InverseCandleVolatilityBot:
    """Fade unusually large candles instead of following them."""

    def __init__(
        self,
        window: int = 20,
        entry_range_multiple: float = 1.8,
        exit_range_multiple: float = 0.9,
        max_hold_bars: int = 12,
    ) -> None:
        self.window = window
        self.entry_range_multiple = entry_range_multiple
        self.exit_range_multiple = exit_range_multiple
        self.max_hold_bars = max_hold_bars

    def decide(self, state) -> str:
        if len(state.history) < self.window:
            return "hold"

        recent = state.history.tail(self.window)
        ranges = recent["High"] - recent["Low"]
        average_range = float(ranges.iloc[:-1].mean())
        current_range = float(ranges.iloc[-1])
        if average_range <= 0:
            return "hold"

        candle = state.row
        candle_direction = "up" if float(candle["Close"]) >= float(candle["Open"]) else "down"
        range_multiple = current_range / average_range

        if state.position is None:
            if range_multiple < self.entry_range_multiple:
                return "hold"
            if candle_direction == "up":
                return "sell"
            return "buy"

        held_bars = len(state.history[state.history.index > state.position.entry_time])
        if held_bars >= self.max_hold_bars:
            return "exit"
        if range_multiple <= self.exit_range_multiple:
            return "exit"
        if state.position.side == "long" and candle_direction == "up":
            return "exit"
        if state.position.side == "short" and candle_direction == "down":
            return "exit"
        return "hold"
