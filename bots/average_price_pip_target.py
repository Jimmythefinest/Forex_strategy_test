from __future__ import annotations


BOT_NAME = "avg-pips"
BOT_LABEL = "Average price + 10 pips"
BOT_CLASS = "AveragePricePipTargetBot"


class AveragePricePipTargetBot:
    """Buy below the running average, sell above it, exit at a pip target."""

    def __init__(self, profit_pips: float = 10.0) -> None:
        self.profit_pips = profit_pips

    def decide(self, state) -> str:
        close = state.exit_price if state.position else state.bid

        if state.position is not None:
            if state.position.side == "long":
                profit_pips = state.price_to_pips(close - state.position.entry_price)
            else:
                profit_pips = state.price_to_pips(state.position.entry_price - close)

            if profit_pips >= self.profit_pips:
                return "exit"
            return "hold"

        average_close = float(state.history["Close"].mean())
        if close < average_close:
            return "buy"
        if close > average_close:
            return "sell"
        return "hold"
