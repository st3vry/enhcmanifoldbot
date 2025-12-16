"""Simple simulator utilities for ManifoldBot.

Provides an expected-PnL simulator (uses expected value rather than realized
resolution) so you can compare decision-makers without needing resolved markets.
"""
from typing import List, Dict, Any, Optional
from dataclasses import asdict


def simulate_expected_pnl(decisions: List[Any], starting_balance: float = 100.0) -> Dict[str, Any]:
    """Simulate expected profit & loss for a list of MarketDecision-like objects.

    Args:
        decisions: Iterable of decision objects with fields:
            - market_id
            - current_probability (0..1)
            - bet_amount (float) or None
            - decision: 'YES'|'NO'|'SKIP'
            - metadata: optional dict that may contain 'true_probability' or 'llm_probability'
        starting_balance: Starting bankroll

    Returns:
        Summary dict with final balance, total_expected_pnl, breakdown per decision
    """
    balance = float(starting_balance)
    breakdown = []
    total_expected = 0.0

    for d in decisions:
        # Accept either dataclass or dict-like
        if hasattr(d, "__dict__"):
            item = d
            current_prob = float(getattr(item, "current_probability", 0.0))
            decision = getattr(item, "decision", "SKIP")
            bet_amount = getattr(item, "bet_amount", None)
            metadata = getattr(item, "metadata", None) or {}
            market_id = getattr(item, "market_id", getattr(item, "id", None))
            question = getattr(item, "question", "")
        else:
            item = d
            current_prob = float(item.get("current_probability", 0.0))
            decision = item.get("decision", "SKIP")
            bet_amount = item.get("bet_amount")
            metadata = item.get("metadata") or {}
            market_id = item.get("market_id", item.get("id"))
            question = item.get("question", "")

        if decision == "SKIP" or not bet_amount or bet_amount <= 0:
            breakdown.append({"market_id": market_id, "expected_pnl": 0.0, "balance": balance})
            continue

        # Determine the decision's "true" probability estimate
        true_prob = None
        if metadata:
            true_prob = metadata.get("true_probability") or metadata.get("llm_probability")
        if true_prob is None:
            # fallback: assume decision implies direction with a moderate edge
            if decision == "YES":
                true_prob = min(0.6, current_prob + 0.05)
            elif decision == "NO":
                true_prob = max(0.4, current_prob - 0.05)
            else:
                true_prob = current_prob

        # For a YES bet bought at price=current_prob and size=bet_amount (M$),
        # expected profit = bet_amount * (true_prob - current_prob)
        # For NO bets, treat similarly with sign inverted
        if decision == "YES":
            expected_profit = float(bet_amount) * (float(true_prob) - float(current_prob))
        else:
            # For NO: expected profit is bet_amount * ((1-true_prob) - (1-current_prob)) == bet_amount * (current_prob - true_prob)
            expected_profit = float(bet_amount) * (float(current_prob) - float(true_prob))

        balance += expected_profit
        total_expected += expected_profit

        breakdown.append({
            "market_id": market_id,
            "question": question,
            "decision": decision,
            "bet_amount": bet_amount,
            "current_prob": current_prob,
            "true_prob": true_prob,
            "expected_pnl": expected_profit,
            "balance": balance,
        })

    return {
        "starting_balance": starting_balance,
        "final_balance": balance,
        "total_expected_pnl": total_expected,
        "decisions": breakdown,
    }
