# Daily workflow: research, council, executor

The code has no opinions. Decisions come from research plus a council discussion. The executor only carries out what was approved, inside hard limits.

1. Research (Claude, each morning). Ask Claude for a brief on your holdings and watchlist: prices, results dates, regulatory news, valuation notes. Headlines are unverified; read the sources.
2. Proposal. Claude drafts `trading/orders/YYYY-MM-DD.json` with `"status": "proposed"` and, for each order, a thesis, a limit price, a stop and a target.
3. Council. Run `/roast-room --quick` on the proposal (seats: Buffett, Bezos, Naval, Musk). Save the verdict. The council can veto or resize any order.
4. Approval. Only orders the council passed go in the final file, with `"status": "council_approved"` and `"council_verdict"` pointing at the verdict file. You set the status yourself after reading the verdict. That is your human gate.
5. Execute (you). `python trading/executor.py run --orders trading/orders/YYYY-MM-DD.json` (paper by default).
6. Monitor. `python trading/executor.py monitor --notify` each trading day closes paper positions at stop or target and messages Telegram. Live stops are placed with the broker as GTT orders.
7. Report. `python trading/alerts.py --send` for the daily portfolio report.

## Orders file
```json
{
  "date": "2026-12-07",
  "status": "council_approved",
  "council_verdict": "knowledge-base/08-council-verdict-allocation.md",
  "orders": [
    {"sym": "EXAMPLE", "side": "BUY", "qty": 10, "limit": 100.0, "stop": 92.0, "target": 115.0, "council_score": 7.5, "thesis": "one line"}
  ]
}
```

## How the decision is blended (decision.py)
Each BUY carries a `council_score` (0 to 10) from the market-council verdict. The executor computes a rules score (0 to 100) from price data: trend, breakout, momentum, relative strength versus the Nifty and stop sanity. Final = 70% rules + 30% council (council score x10). Final 70 or more: full size. 55 to 69: half size. Under 55: skip. A rules score under 50 is skipped whatever the council says. The council can only nudge: it cannot override any hard gate below.

## Hard gates enforced in code (executor.py)
- Orders file must be dated today, council-approved, and point at an existing verdict file.
- Every BUY needs a stop below the limit and a target above it.
- Total live stock exposure cannot exceed the stock budget cap (INR 2,35,000 = 50% of capital, owner decision 2026-12-06; the council had advised INR 23,500).
- Limit price within 1% of the last close; max 3 orders a day; no shorting; delivery only.
- Live trading is refused before 2027-03-05 (three months of paper first) and needs you to type EXECUTE.
- Creating an empty file `trading/KILL` stops everything.

## Before any live trading
- The live broker class is untested. Test with one share and check the stop GTT in your broker app.
- Check your broker's API terms and SEBI's rules for retail algorithmic trading (broker approval, order-rate and IP rules).
- Keep API keys only in `trading/.env`. Never paste them into chat or commit them.
- Evidence so far: the trading rules did not beat holding. Treat this as a discipline tool, not a profit engine, until a 12-month paper record says otherwise.

## Live dashboard
`python trading/build_dashboard.py` writes `trading/dashboard_live.html` (gitignored: it shows your holdings). Open it in a browser and leave it open; it reloads every 5 minutes. Schedule the script with Task Scheduler (for example every 30 minutes on market days) so it stays current. It shows value, return versus the Nifty, allocation against the 85/10/5 targets, alerts, holdings, the paper sleeve and headlines. Give each holding a `"bucket"` of `core`, `gold` or `sleeve` in `portfolio.json`; stock rules (concentration, trailing stop) apply only to sleeve holdings.
