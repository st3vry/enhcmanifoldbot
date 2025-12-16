"""Backtesting utilities for ManifoldBot.

Provides functions to compute realized PnL from a set of decisions and
market resolutions, and basic performance metrics (max drawdown, Sharpe).
"""
from typing import List, Dict, Any, Optional
import math


def _realized_pnl_for_decision(decision: Dict[str, Any]) -> Optional[float]:
    """Compute realized PnL for a single MarketDecision given its market resolution.

    The decision dict is expected to have:
      - market_id
      - current_probability (price at which bet was made)
      - bet_amount
      - decision: 'YES'|'NO'|'SKIP'
      - metadata may contain resolution info or final outcome

    Returns realized PnL (can be negative), or None if resolution unknown.
    """
    bet_amount = decision.get("bet_amount")
    if not bet_amount or bet_amount <= 0:
        return 0.0

    current_prob = float(decision.get("current_probability", 0.0))
    outcome = None

    # Try to get resolution from metadata or decision object
    metadata = decision.get("metadata") or {}
    outcome = metadata.get("resolution") or metadata.get("outcome") or decision.get("outcome")

    # Normalize outcome strings
    if isinstance(outcome, str):
        outcome_u = outcome.strip().upper()
        if outcome_u in ("YES", "TRUE", "1"):
            outcome = "YES"
        elif outcome_u in ("NO", "FALSE", "0"):
            outcome = "NO"
        else:
            outcome = None
    else:
        outcome = None

    if outcome is None:
        return None

    if decision.get("decision") == "YES":
        if outcome == "YES":
            return float(bet_amount) * (1.0 - current_prob)
        else:
            return -float(bet_amount) * current_prob
    elif decision.get("decision") == "NO":
        if outcome == "NO":
            return float(bet_amount) * current_prob
        else:
            return -float(bet_amount) * (1.0 - current_prob)
    else:
        return 0.0


def compute_metrics_from_decisions(decisions: List[Dict[str, Any]], starting_balance: float = 100.0) -> Dict[str, Any]:
    """Compute realized PnL, equity curve, max drawdown, and simple Sharpe ratio.

    Decisions must include realized outcomes (e.g., embedded in `metadata.resolution`).
    """
    balance = float(starting_balance)
    equity_curve = [balance]
    pnl_series = []
    trade_returns = []

    for d in decisions:
        realized = _realized_pnl_for_decision(d)
        if realized is None:
            # Skip unresolved
            continue
        balance += realized
        equity_curve.append(balance)
        pnl_series.append(realized)
        bet_amount = d.get("bet_amount") or 0.0
        if bet_amount and bet_amount > 0:
            trade_returns.append(realized / float(bet_amount))

    # Compute max drawdown
    peak = -math.inf
    max_drawdown = 0.0
    peak = equity_curve[0] if equity_curve else 0.0
    for v in equity_curve:
        if v > peak:
            peak = v
        dd = peak - v
        if dd > max_drawdown:
            max_drawdown = dd

    # Sharpe-like metric (mean/std of trade returns)
    sharpe = None
    if trade_returns:
        mean = sum(trade_returns) / len(trade_returns)
        std = (sum((r - mean) ** 2 for r in trade_returns) / len(trade_returns)) ** 0.5
        if std > 0:
            sharpe = mean / std

    return {
        "starting_balance": starting_balance,
        "final_balance": balance,
        "total_realized_pnl": sum(pnl_series),
        "equity_curve": equity_curve,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "trades_analyzed": len(pnl_series),
    }
