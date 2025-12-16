from manifoldbot.manifold.writer import ManifoldWriter


def test_dry_run_place_and_balance():
    w = ManifoldWriter(api_key="dummy", dry_run=True, starting_balance=150.0)
    bal = w.get_balance()
    assert bal == 150.0

    resp = w.place_bet(market_id="m1", outcome="YES", amount=10)
    assert resp.get("simulated") is True
    assert w.get_balance() == 140.0
