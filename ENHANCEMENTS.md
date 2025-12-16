# ManifoldBot Enhancements Summary

This document summarizes the focused enhancements made to the repository to improve design cleverness, profit-and-loss experimentation, and code cleanliness.

## High-level summary

-   Added a safe **dry-run** mode that simulates bets and a simulated balance so the bot can be tested without placing real bets.
-   Hardened the LLM integration: robust parsing of model outputs, retry/backoff, and better logging.
-   Added a simple expected-PnL **simulator** to evaluate decision-makers quickly using expected value.
-   Made small API ergonomics improvements so callers can enable dry-run from `ManifoldBot` constructor or examples.

## Files changed / added

-   `manifoldbot/manifold/writer.py`

    -   Added `dry_run` and `starting_balance` parameters to `ManifoldWriter.__init__`.
    -   When `dry_run=True` the writer simulates bets (no auth header), decrements a simulated balance, and returns a simulated response from `place_bet`.
    -   `get_me()` and `get_balance()` return simulated values in dry-run mode. `is_authenticated()` returns `True` when dry-run is on.
    -   Purpose: allow safe experimentation without network side-effects or risking real funds.

-   `manifoldbot/manifold/bot.py`

    -   `ManifoldBot.__init__` now accepts `writer_kwargs: Optional[dict]` and forwards these to `ManifoldWriter`.
    -   Purpose: make it easy to enable `dry_run` or supply other writer options at construction time.

-   `manifoldbot/ai/openai_client.py`

    -   Rewrote `analyze_market_with_gpt` to be more robust:
        -   Flexible, tolerant percentage parsing (handles `50%`, `0.5`, `50`, etc.).
        -   Scans the model output for `PROBABILITY`, `CONFIDENCE`, and `REASONING` labels even if styling varies.
        -   Simple retry/backoff loop for transient errors.
        -   Better logging and clearer fallbacks returning `success: False` and an `error` field.
    -   Purpose: reduce brittle behavior from format changes, provide resilience to intermittent API failures.

-   `manifoldbot/examples/bot/llm_trading_bot.py`

    -   Example now honors `MANIFOLD_DRY_RUN` environment variable (values: `1`, `true`, `yes`) and passes `{"dry_run": True}` to `ManifoldBot`.
    -   Purpose: make the safe path discoverable and easy to run.

-   `manifoldbot/sim/simulator.py` _(new)_
    -   Provides `simulate_expected_pnl(decisions, starting_balance=100.0)` which computes expected profit & loss for a list of decision objects using expected-value math.
    -   Uses `true_probability` or `llm_probability` from decision `metadata` if available, otherwise applies a small default edge.
    -   Purpose: evaluate and compare decision-makers quickly without waiting for market resolution.

## Why these changes help

-   Cleverness in design

    -   `writer_kwargs` and `dry_run` make the system modular and safe: experiments do not require code changes to avoid placing real bets.
    -   LLM parsing is defensive and tolerant, making the system more robust to prompt/model changes.

-   Profit & loss performance

    -   The expected-PnL simulator lets you iterate on strategies (bet sizing, decision thresholds, confidence cutoffs) quickly and cheaply by computing expected returns.
    -   Dry-run mode enables more thorough A/B testing against historical or live market snapshots without risking capital.

-   Code cleanliness
    -   Centralized parsing utility and structured fallbacks reduce duplicated fragile parsing code.
    -   Added clear logging where failures or fallbacks occur.
    -   Improved API ergonomics (constructor `writer_kwargs`) reduces boilerplate in examples and caller code.

## How to use the new features

-   Run the example in dry-run mode (zsh / macOS):

```bash
export MANIFOLD_API_KEY="dummy"                # example still expects a key for the interface
export OPENAI_API_KEY="your_openai_key"
export MANIFOLD_DRY_RUN=1
python -m manifoldbot.examples.bot.llm_trading_bot --all
```

-   Programmatic dry-run usage:

```python
from manifoldbot import ManifoldBot, LLMDecisionMaker

decision_maker = LLMDecisionMaker(openai_api_key="...", min_confidence=0.6)
bot = ManifoldBot(manifold_api_key="dummy", decision_maker=decision_maker, writer_kwargs={"dry_run": True, "starting_balance": 150.0})
session = bot.run_on_recent_markets(limit=10, bet_amount=5)
```

-   Evaluate expected PnL from decisions returned by a session:

```python
from manifoldbot.sim.simulator import simulate_expected_pnl
summary = simulate_expected_pnl(session.decisions, starting_balance=session.initial_balance)
print(summary['total_expected_pnl'], summary['final_balance'])
```

## Completed Improvements

The following items from the earlier recommendations have now been implemented in this change set:

1. Structured JSON output from the LLM: `manifoldbot/ai/openai_client.py` now instructs the model to return a JSON object and validates the schema. If the model cannot produce valid JSON, the client falls back to robust free-text parsing. This reduces brittleness from format changes.

2. Basic backtester: `manifoldbot/backtest/backtester.py` contains utilities to compute realized PnL from decisions (when outcomes are known), an equity curve, maximum drawdown, and a Sharpe-like metric across trades.

3. Risk controls: `manifoldbot/risk/manager.py` provides a simple `RiskManager` supporting `max_total_exposure`, `per_market_limit`, and `daily_loss_limit`. `ManifoldBot` accepts `risk_kwargs` and will consult the `RiskManager` before placing bets; it also reserves exposure on successful placements.

4. Unit tests and CI: Added unit tests for LLM parsing, dry-run writer, simulator, and risk manager in `tests/` and a GitHub Actions workflow in `.github/workflows/ci.yml` which runs `pytest`.

5. Rate-limit handling and centralized retry middleware: `manifoldbot/manifold/reader.py` now respects `Retry-After` headers, uses jittered exponential backoff for retryable status codes (including 429), and retains existing retry-on configuration. `ManifoldWriter` inherits these improved behaviors via `ManifoldReader`.

---
