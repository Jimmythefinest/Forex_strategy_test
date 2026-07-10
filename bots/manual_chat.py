from __future__ import annotations


BOT_NAME = "manual"
BOT_LABEL = "Manual chat"
BOT_CLASS = "ManualChatBot"

VALID_ACTIONS = {"buy", "sell", "exit", "hold"}


class ManualChatBot:
    """Ask the user for a decision on every candle."""

    def decide(self, state) -> str:
        position = "flat"
        if state.position:
            position = (
                f"{state.position.side} from {state.position.entry_price:.5f} "
                f"at {state.position.entry_time}"
            )

        print()
        print(f"Timestamp: {state.timestamp}")
        print(
            "OHLCV: "
            f"O={state.row['Open']:.5f} "
            f"H={state.row['High']:.5f} "
            f"L={state.row['Low']:.5f} "
            f"C={state.row['Close']:.5f} "
            f"V={state.row['Volume']}"
        )
        print(f"Position: {position}")
        print(f"Realized return so far: {state.realized_return:.4%}")

        while True:
            action = input("Bot action [buy/sell/exit/hold]: ").strip().lower()
            if action in VALID_ACTIONS:
                return action
            print("Please enter: buy, sell, exit, or hold.")
