from __future__ import annotations


BOT_NAME = "mean-reversion"
BOT_LABEL = "Mean reversion"
BOT_CLASS = "MeanReversionBot"


class MeanReversionBot:
    """Trade stretched prices back toward a rolling mean."""

    def __init__(
        self,
        window: int = 30,
        entry_zscore: float = 1.5,
        exit_zscore: float = 0.25,
        stop_zscore: float = 3.0,
    ) -> None:
        self.window = window
        self.entry_zscore = entry_zscore
        self.exit_zscore = exit_zscore
        self.stop_zscore = stop_zscore

    def decide(self, state) -> str:
        if len(state.history) < self.window:
            return "hold"

        closes = state.history["Close"].tail(self.window)
        mean = float(closes.mean())
        std = float(closes.std())
        if std == 0:
            return "hold"

        close = float(state.row["Close"])
        zscore = (close - mean) / std

        if state.position is None:
            if zscore <= -self.entry_zscore:
                return "buy"
            if zscore >= self.entry_zscore:
                return "sell"
            return "hold"

        if abs(zscore) <= self.exit_zscore:
            return "exit"
        if state.position.side == "long" and zscore <= -self.stop_zscore:
            return "exit"
        if state.position.side == "short" and zscore >= self.stop_zscore:
            return "exit"
        return "hold"
