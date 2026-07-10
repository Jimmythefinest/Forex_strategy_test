from __future__ import annotations


BOT_NAME = "adaptive-ensemble"
BOT_LABEL = "Adaptive fair-value reversion"
BOT_CLASS = "AdaptiveEnsembleBot"


class AdaptiveEnsembleBot:
    """Volatility-gated fair-value reversion with a fixed profit target."""

    def __init__(
        self,
        average_window: int = 40,
        volatility_threshold_pips: float = 1.0,
        profit_target_pips: float = 10.0,
    ) -> None:
        self.average_window = average_window
        self.volatility_threshold_pips = volatility_threshold_pips
        self.profit_target_pips = profit_target_pips

    def decide(self, state) -> str:
        if len(state.history) < self.average_window:
            return "hold"

        close = state.exit_price if state.position else state.bid

        if state.position is not None:
            profit_pips = self._open_profit_pips(state, close)
            if profit_pips >= self.profit_target_pips:
                return "exit"
            return "hold"

        recent = state.history.tail(self.average_window)
        average_range_pips = state.price_to_pips(float((recent["High"] - recent["Low"]).mean()))
        if average_range_pips < self.volatility_threshold_pips:
            return "hold"

        fair_value = float(recent["Close"].mean())

        if close < fair_value:
            return "buy"
        if close > fair_value:
            return "sell"
        return "hold"

    def _open_profit_pips(self, state, exit_price: float) -> float:
        if state.position.side == "long":
            return state.price_to_pips(exit_price - state.position.entry_price)
        return state.price_to_pips(state.position.entry_price - exit_price)
