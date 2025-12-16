from manifoldbot.sim.simulator import simulate_expected_pnl
from manifoldbot.risk.manager import RiskManager


def test_simulator_expected_pnl():
    decisions = [
        {"market_id": "m1", "current_probability": 0.3, "decision": "YES", "bet_amount": 10, "metadata": {"true_probability": 0.4}},
        {"market_id": "m2", "current_probability": 0.8, "decision": "NO", "bet_amount": 5, "metadata": {"true_probability": 0.6}},
    ]

    summary = simulate_expected_pnl(decisions, starting_balance=100.0)
    # expected pnl for first: 10*(0.4-0.3)=1, second: 5*(0.8-0.6)=1 (NO bet formula yields positive)
    assert abs(summary["total_expected_pnl"] - 2.0) < 1e-6


def test_risk_manager_basic():
    rm = RiskManager(max_total_exposure=20.0, per_market_limit=10.0, daily_loss_limit=5.0)
    assert rm.can_place("m1", 5.0)
    rm.reserve("m1", 5.0)
    assert not rm.can_place("m1", 6.0)  # per-market limit
    rm.release("m1", 5.0)
    assert rm.can_place("m1", 10.0)
    rm.record_result("m1", -3.0)
    assert not rm.can_place("m2", 1.0) is False
