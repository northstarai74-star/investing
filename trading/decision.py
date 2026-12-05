"""Blend a hardened rules score (70%) with the council score (30%). Code only; no opinions.

  python trading/decision.py RELIANCE 7.5      # symbol, council score 0-10

The rules score (0-100) comes from price data only. The council score (0-10) comes from a
market-council verdict and is read from the orders file. Final = 0.7 * rules + 0.3 * council.
Hard risk gates in executor.py are NOT part of the blend: the council can never override them.
"""
import statistics, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alerts

W_RULES, W_COUNCIL = 0.70, 0.30
RULES_FLOOR = 50      # rules score below this = skip, whatever the council says
FULL_AT, HALF_AT = 70, 55   # final score for full size / half size; below HALF_AT = skip


def sma(x, n): return sum(x[-n:]) / n


def rsi(c, n=14):
    d = [b - a for a, b in zip(c[-n - 1:-1], c[-n:])]
    g, l = sum(x for x in d if x > 0) / n, -sum(x for x in d if x < 0) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def rules_score(sym, stop_pct=8.0):
    """Return (score 0-100, list of (rule, points, max))."""
    h = alerts.history(sym + ".NS", "1y")
    c, hi = [x[1] for x in h], [x[2] for x in h]
    n = alerts.history("^NSEI", "1y")
    nc = [x[1] for x in n]
    parts = []
    p = c[-1]
    parts.append(("trend: price above 50-day average", 20 if p > sma(c, 50) else 0, 20))
    parts.append(("trend: 20-day above 50-day average", 15 if sma(c, 20) > sma(c, 50) else 0, 15))
    parts.append(("breakout: within 3% of 20-day high", 15 if p >= max(hi[-20:]) * 0.97 else 0, 15))
    r = rsi(c)
    parts.append(("momentum: RSI between 50 and 72", 15 if 50 <= r <= 72 else 7 if 45 <= r < 50 else 0, 15))
    rs = (p / c[-63] - 1) - (nc[-1] / nc[-63] - 1) if len(c) > 63 and len(nc) > 63 else 0
    parts.append(("relative strength vs Nifty over 3 months", 20 if rs > 0.03 else 10 if rs > 0 else 0, 20))
    vol = statistics.pstdev([b / a - 1 for a, b in zip(c[-21:-1], c[-20:])]) * 100
    parts.append((f"stop sanity: {stop_pct:.0f}% stop is at least 2.5x daily volatility ({vol:.1f}%)", 15 if stop_pct >= 2.5 * vol else 0, 15))
    return sum(x[1] for x in parts), parts


def decide(sym, council_score, stop_pct=8.0):
    """council_score 0-10. Returns dict with the blend and a size multiplier (0, 0.5, 1)."""
    r, parts = rules_score(sym, stop_pct)
    final = W_RULES * r + W_COUNCIL * council_score * 10
    if r < RULES_FLOOR: size, why = 0.0, f"skip: rules score {r:.0f} is under the floor of {RULES_FLOOR}"
    elif final >= FULL_AT: size, why = 1.0, "take: full size"
    elif final >= HALF_AT: size, why = 0.5, "take: half size"
    else: size, why = 0.0, "skip: blended score too low"
    return dict(sym=sym, rules=round(r, 1), council=council_score, final=round(final, 1), size=size, verdict=why, parts=parts)


if __name__ == "__main__":
    d = decide(sys.argv[1].upper(), float(sys.argv[2]))
    for name, pts, mx in d["parts"]: print(f"  {pts:>2}/{mx:<2} {name}")
    print(f"rules {d['rules']}/100 (70%) + council {d['council']}/10 (30%) = {d['final']}/100 -> {d['verdict']}")
