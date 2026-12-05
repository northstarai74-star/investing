# Rule-based trading engine (backtest + paper tickets)

`engine.py` tests a simple trend-breakout rule set and prints order tickets. **It has no broker connection and never places orders.**

## Rules (edit in `config.json`, defaults in `engine.py`)
- Buy: close breaks above the 20-day high, 20-day average above 50-day average, RSI between 50 and 72. Filled at next day's open.
- Size: risk 1% of equity to the stop, max 20% in one stock, keep 10% cash, max 8 positions.
- Exits: stop loss 8% below entry; profit ceiling 15% above entry; trailing stop 6% below the peak once up 8%; trend exit if close falls under the 50-day average.
- Circuit breaker: no new buys while equity is 15% below its peak.
- Costs: 0.15% per side assumed. Tax is not deducted.

## Run
    python trading/engine.py demo
    python trading/engine.py backtest --data trading/data/synthetic
    python trading/engine.py signals  --data trading/data/synthetic

Use your own history: one CSV per stock (`date,open,high,low,close,volume`) in a folder, then pass `--data <folder>`. Download NSE data yourself from a source you trust.

## Read this before trusting any result
- The demo data is random. Results on it mean nothing.
- Backtests flatter strategies (overfitting, survivorship bias, perfect fills). Run on 5+ years of real data, then paper-trade for months before any real money.
- A profit ceiling cuts your winners. On the demo data, buy-and-hold beat the rules. Test with and without it.
- No system "makes the most of the market" reliably. Nothing here guarantees returns.

## Why there is no auto-execution
- The council verdict (knowledge-base/07) says relatives place their own orders and you never place orders for them. An automated system on their accounts is option A, which the council closed.
- SEBI requires broker approval and registration of algorithms for retail API trading, and managing others' money needs registration.
- If you later automate your own money, use your broker's approved API, start with tiny size, and keep a manual kill switch.
