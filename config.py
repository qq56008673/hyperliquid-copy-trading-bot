from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    paper: bool = True
    starting_balance: float = 1000.0
    risk_per_trade: float = 0.01
    max_leverage: float = 3.0
    stop_pct: float = 0.02
    daily_loss_limit: float = 0.03
    max_positions: int = 3
    allowed_symbols: tuple[str, ...] = ('BTC', 'ETH', 'SOL')
    taker_fee: float = 0.0005  # illustrative, configurable; not live exchange fee
    slippage: float = 0.0005   # illustrative each side
    max_signal_age_seconds: int = 15
    db_path: str = 'paper.db'

SETTINGS = Settings()
