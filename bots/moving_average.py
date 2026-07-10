from __future__ import annotations


BOT_NAME = "ma"
BOT_LABEL = "Moving average cross"
BOT_CLASS = "MovingAverageBot"


class MovingAverageBot:
    """Trade when fast and slow moving averages cross."""

    def __init__(self, fast_window: int = 5, slow_window: int = 20) -> None:
        self.fast_window = fast_window
        self.slow_window = slow_window

    def decide(self, state) -> str:
        if len(state.history) < self.slow_window:
            return "hold"

        close = state.history["Close"]
        fast = close.tail(self.fast_window).mean()
        slow = close.tail(self.slow_window).mean()

        if state.position is None:
            if fast > slow:
                return "buy"
            if fast < slow:
                return "sell"
            return "hold"

        if state.position.side == "long" and fast < slow:
            return "exit"
        if state.position.side == "short" and fast > slow:
            return "exit"
        return "hold"
