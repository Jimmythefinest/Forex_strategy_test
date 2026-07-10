from __future__ import annotations


BOT_NAME = "relationship-average"
BOT_LABEL = "Relationship-gated average"
BOT_CLASS = "RelationshipAverageBot"


class RelationshipAverageBot:
    """Average-price strategy that only trades when correlation context is strong."""

    def __init__(
        self,
        profit_pips: float = 10.0,
        min_average_abs_relationship: float = 0.25,
    ) -> None:
        self.profit_pips = profit_pips
        self.min_average_abs_relationship = min_average_abs_relationship

    def decide(self, state) -> str:
        close = state.exit_price if state.position else state.bid

        if state.position is not None:
            if state.position.side == "long":
                profit_pips = state.price_to_pips(close - state.position.entry_price)
            else:
                profit_pips = state.price_to_pips(state.position.entry_price - close)
            return "exit" if profit_pips >= self.profit_pips else "hold"

        if not state.relationships:
            return "hold"

        average_abs_relationship = sum(
            abs(value) for value in state.relationships.values()
        ) / len(state.relationships)
        if average_abs_relationship < self.min_average_abs_relationship:
            return "hold"

        average_close = float(state.history["Close"].mean())
        if close < average_close:
            return "buy"
        if close > average_close:
            return "sell"
        return "hold"
