"""Risk management utilities for ManifoldBot.

Provides a simple RiskManager to enforce max exposure, per-market limits,
and daily loss limits. This is intentionally conservative and simple to
integrate into the placement flow.
"""
from typing import Dict, Optional
import time


class RiskManager:
    def __init__(self, max_total_exposure: float = 100.0, per_market_limit: float = 50.0, daily_loss_limit: float = 50.0):
        """Create a RiskManager.

        Args:
            max_total_exposure: Maximum total reserved exposure (M$)
            per_market_limit: Max reserved per market (M$)
            daily_loss_limit: Maximum cumulative loss allowed per day (M$)
        """
        self.max_total_exposure = float(max_total_exposure)
        self.per_market_limit = float(per_market_limit)
        self.daily_loss_limit = float(daily_loss_limit)

        # Track reserved exposure currently open
        self.total_reserved = 0.0
        self.per_market_reserved: Dict[str, float] = {}

        # Track realized PnL by day (simple UTC day bucket)
        self.realized_losses_by_day: Dict[int, float] = {}

    def _today_key(self) -> int:
        # UTC day key
        return int(time.time() // 86400)

    def can_place(self, market_id: str, amount: float) -> bool:
        """Return True if placing `amount` on `market_id` is allowed."""
        if amount <= 0:
            return False

        # Check total exposure
        if (self.total_reserved + amount) > self.max_total_exposure:
            return False

        # Check per-market
        cur = self.per_market_reserved.get(market_id, 0.0)
        if (cur + amount) > self.per_market_limit:
            return False

        # Check daily loss constraint (conservative: if we've already lost beyond limit, block)
        today = self._today_key()
        realized_loss = self.realized_losses_by_day.get(today, 0.0)
        if realized_loss >= self.daily_loss_limit:
            return False

        return True

    def reserve(self, market_id: str, amount: float) -> None:
        """Reserve exposure when a trade is placed."""
        if amount <= 0:
            return
        self.total_reserved += float(amount)
        self.per_market_reserved[market_id] = self.per_market_reserved.get(market_id, 0.0) + float(amount)

    def release(self, market_id: str, amount: float) -> None:
        """Release reserved exposure (e.g., after a trade is closed or canceled)."""
        if amount <= 0:
            return
        self.total_reserved = max(0.0, self.total_reserved - float(amount))
        self.per_market_reserved[market_id] = max(0.0, self.per_market_reserved.get(market_id, 0.0) - float(amount))

    def record_result(self, market_id: str, realized_pnl: float) -> None:
        """Record a realised PnL for a closed position.

        Positive `realized_pnl` increases available headroom; negative decreases it.
        """
        today = self._today_key()
        # We only track losses for daily limit
        if realized_pnl < 0:
            self.realized_losses_by_day[today] = self.realized_losses_by_day.get(today, 0.0) + abs(realized_pnl)

        # Release any reserved exposure associated with this market conservatively
        # (we don't know exact amount reserved here, so no-op by default)
        # Users of RiskManager should call .release explicitly if they track reserved amounts.
