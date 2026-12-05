# 06 – Council: Roast Room (installed)

Location: `../council/roast-room/` (cloned from github.com/nateherkai/roast-room, MIT, reviewed: no hooks, no install scripts, API calls only in optional API mode).

## How to run
1. Terminal 1: `cd council/roast-room` then `npm start`, open http://localhost:4730 (optional live view).
2. Terminal 2: in `council/roast-room`, run `claude`, then:
   `/roast-room <decision> --seats buffett,graham,naval`
   Use `--quick` (4 seats, 2 rounds) to save plan usage. Full 7 seats is about 21 sub-agent runs.
3. Verdicts land in `council/roast-room/sessions/<date>-<decision>/verdict.md`. Copy the verdict and any dissent into the dashboard's trade journal.

## Seat fit for this project
- Good fit: Buffett (quality, patience, concentration risk), Graham (valuation, margin of safety), Naval (leverage, long-term thinking).
- Use selectively: Sanchez, Wickman (process and discipline).
- Poor fit for stock decisions: Hormozi, Gary V, Musk, Martell, Blakely (business-building voices).

## Limits
- Advisors are simulations built from public material; not the real people, not licensed advice.
- Quote-checking verifies quotes only, not market data. Prices, tax rates and company facts must be checked by a human.
- Brief the council with real numbers from the dashboard (weights, cost basis, cash, tripwires) and 01-compliance.md constraints.

## Brief for session 1 (paste after `/roast-room`)
Decision: how should a family with about ₹5.5 lakh, of which about ₹5 lakh is 420 SBI shares, diversify over the next 6–12 months? Constraints: owners place every order themselves, free help only, no leverage/F&O/intraday, medium-term holds (weeks to months), max 20% per position, min 10% cash, review at -10%, tax-aware (STCG 20%, LTCG 12.5% above ₹1.25L). Options to score: (A) hold SBI, add little; (B) glide SBI down over ~12 months into index core plus a small tactical sleeve; (C) sell most SBI now into index core; (D) other. Also challenge: is a tactical sleeve worth the costs, and what should make us stop the experiment?
