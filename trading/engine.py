"""Rule-based equity trading engine: backtester + paper-trading order tickets.

NO broker connection. It never places orders. It tests rules on price data and
prints tickets that the account owner can place by hand.

Usage:
  python trading/engine.py demo                 # make synthetic data in trading/data/synthetic
  python trading/engine.py backtest --data trading/data/synthetic
  python trading/engine.py signals  --data trading/data/synthetic
CSV format per symbol (file name = symbol): date,open,high,low,close,volume
"""
import argparse, csv, glob, json, math, os, random
from datetime import date, timedelta

DEFAULT = dict(
    capital=550000,        # starting capital, INR
    max_pos_pct=20,        # max % of equity in one stock
    min_cash_pct=10,       # cash floor, % of equity
    risk_per_trade_pct=1.0,  # % of equity risked between entry and stop
    stop_pct=8,            # initial stop loss, % below entry
    target_pct=15,         # profit ceiling, % above entry
    trail_activate_pct=8,  # trailing stop switches on after this gain
    trail_pct=6,           # trailing stop distance below the peak
    max_positions=8,
    cost_pct=0.15,         # per side: brokerage, STT, charges, slippage (assumed)
    sma_fast=20, sma_slow=50, breakout=20,
    rsi_period=14, rsi_min=50, rsi_max=72,
    drawdown_halt_pct=15,  # no new buys while equity is this far below its peak
)


def cfg_load(path):
    c = dict(DEFAULT)
    if path and os.path.exists(path):
        c.update(json.load(open(path)))
    return c


def load_data(folder):
    data = {}
    for f in sorted(glob.glob(os.path.join(folder, "*.csv"))):
        sym = os.path.splitext(os.path.basename(f))[0]
        rows = {}
        for r in csv.DictReader(open(f)):
            rows[r["date"]] = tuple(float(r[k]) for k in ("open", "high", "low", "close"))
        data[sym] = rows
    if not data:
        raise SystemExit(f"No CSV files in {folder}")
    return data


def indicators(rows, c):
    dates = sorted(rows)
    cl = [rows[d][3] for d in dates]
    out = {}
    gains = losses = 0.0
    for i, d in enumerate(dates):
        if i >= 1:
            ch = cl[i] - cl[i - 1]
            g, l = max(ch, 0), max(-ch, 0)
            n = c["rsi_period"]
            if i <= n:
                gains += g / n; losses += l / n
            else:
                gains = (gains * (n - 1) + g) / n; losses = (losses * (n - 1) + l) / n
        if i >= c["sma_slow"]:
            rsi = 100 if losses == 0 else 100 - 100 / (1 + gains / losses)
            out[d] = dict(
                fast=sum(cl[i - c["sma_fast"] + 1:i + 1]) / c["sma_fast"],
                slow=sum(cl[i - c["sma_slow"] + 1:i + 1]) / c["sma_slow"],
                hh=max(cl[i - c["breakout"]:i]),  # highest close of previous N days
                rsi=rsi, close=cl[i])
    return out


def entry_signal(ind, c):
    return (ind["close"] > ind["hh"] and ind["fast"] > ind["slow"] and ind["close"] > ind["slow"]
            and c["rsi_min"] <= ind["rsi"] <= c["rsi_max"])


def size(equity, cash, price, c):
    stop_dist = price * c["stop_pct"] / 100
    by_risk = equity * c["risk_per_trade_pct"] / 100 / stop_dist
    by_cap = equity * c["max_pos_pct"] / 100 / price
    by_cash = max(0, cash - equity * c["min_cash_pct"] / 100) / (price * (1 + c["cost_pct"] / 100))
    return int(max(0, min(by_risk, by_cap, by_cash)))


def backtest(data, c):
    ind = {s: indicators(r, c) for s, r in data.items()}
    dates = sorted({d for r in data.values() for d in r})
    dates = [d for d in dates if c.get("start", "") <= d <= c.get("end", "9999")]
    cash, pos, pending, trades, curve = float(c["capital"]), {}, [], [], []
    cost = c["cost_pct"] / 100
    peak_eq = equity = cash
    last_close = {}
    for d in dates:
        # 1. exits (stop checked before target: conservative when both hit in one bar)
        for s, p in list(pos.items()):
            if d not in data[s]:
                continue
            o, h, l, cl = data[s][d]
            stop = p["stop"]
            if p["peak"] >= p["entry"] * (1 + c["trail_activate_pct"] / 100):
                stop = max(stop, p["peak"] * (1 - c["trail_pct"] / 100))
            px = why = None
            if o <= stop: px, why = o, "stop"
            elif l <= stop: px, why = stop, "stop"
            elif o >= p["target"]: px, why = o, "target"
            elif h >= p["target"]: px, why = p["target"], "target"
            elif d in ind[s] and cl < ind[s][d]["slow"]: px, why = cl, "trend"
            p["peak"] = max(p["peak"], h)
            if px is not None:
                cash += p["qty"] * px * (1 - cost)
                pnl = p["qty"] * (px * (1 - cost) - p["entry"] * (1 + cost))
                trades.append(dict(sym=s, in_=p["date"], out=d, qty=p["qty"], entry=p["entry"], exit=px, pnl=pnl, why=why))
                del pos[s]
        # 2. entries at today's open from yesterday's signals
        halted = equity < peak_eq * (1 - c["drawdown_halt_pct"] / 100)
        for s in pending:
            if halted or s in pos or len(pos) >= c["max_positions"] or d not in data[s]:
                continue
            o = data[s][d][0]
            q = size(equity, cash, o, c)
            if q <= 0:
                continue
            cash -= q * o * (1 + cost)
            pos[s] = dict(qty=q, entry=o, stop=o * (1 - c["stop_pct"] / 100),
                          target=o * (1 + c["target_pct"] / 100), peak=o, date=d)
        # 3. mark to market, then scan for tomorrow
        for s in data:
            if d in data[s]:
                last_close[s] = data[s][d][3]
        equity = cash + sum(p["qty"] * last_close[s] for s, p in pos.items())
        peak_eq = max(peak_eq, equity)
        curve.append((d, equity))
        cands = [(ind[s][d]["close"] / ind[s][d]["slow"], s) for s in data
                 if d in ind[s] and s not in pos and entry_signal(ind[s][d], c)]
        pending = [s for _, s in sorted(cands, reverse=True)]
    for s, p in pos.items():  # mark open positions as unrealized, not trades
        pass
    return curve, trades, pos, last_close


def report(curve, trades, pos, data, c):
    start, end = curve[0][1], curve[-1][1]
    peak, mdd = start, 0.0
    for _, e in curve:
        peak = max(peak, e); mdd = min(mdd, (e - peak) / peak)
    yrs = max(len(curve) / 252, 1e-9)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    loss = [-t["pnl"] for t in trades if t["pnl"] <= 0]
    # equal-weight buy-and-hold benchmark
    d0, d1 = curve[0][0], curve[-1][0]
    bh = sum(data[s][max(x for x in data[s] if x <= d1)][3] / data[s][min(x for x in data[s] if x >= d0)][0] for s in data) / len(data)
    print(f"Period: {curve[0][0]} to {curve[-1][0]}  ({len(curve)} trading days)")
    print(f"Start INR {start:,.0f}  End INR {end:,.0f}  Return {100*(end/start-1):.1f}%  CAGR {100*((end/start)**(1/yrs)-1):.1f}%")
    print(f"Max drawdown {100*mdd:.1f}%   Equal-weight buy&hold of same stocks: {100*(bh-1):.1f}%")
    print(f"Closed trades {len(trades)}  Win rate {100*len(wins)/max(1,len(trades)):.0f}%  "
          f"Avg win {sum(wins)/max(1,len(wins)):,.0f}  Avg loss {sum(loss)/max(1,len(loss)):,.0f}  "
          f"Profit factor {sum(wins)/max(1,sum(loss)):.2f}")
    why = {}
    for t in trades: why[t["why"]] = why.get(t["why"], 0) + 1
    print("Exits by reason:", why, "  Open positions:", list(pos))
    print("Costs assumed %.2f%% per side. Tax (STCG 20%%) not deducted. Past results do not predict future returns." % c["cost_pct"])


def signals(data, c):
    print(f"Order tickets for the account owner to place by hand (capital INR {c['capital']:,}):")
    n = 0
    for s in sorted(data):
        ind = indicators(data[s], c)
        if not ind:
            continue
        d = max(ind)
        if entry_signal(ind[d], c):
            px = ind[d]["close"]
            q = size(c["capital"], c["capital"], px, c)
            if q:
                n += 1
                print(f"  BUY {s} qty {q} near {px:.2f} | stop {px*(1-c['stop_pct']/100):.2f} | target {px*(1+c['target_pct']/100):.2f} | data as of {d}")
    if not n:
        print("  No entry signals on the latest bar.")
    print("Place the stop and target yourself; review the trade in the dashboard journal first.")


def demo(folder, seed):
    random.seed(seed)
    os.makedirs(folder, exist_ok=True)
    days, d0 = 900, date(2022, 1, 3)
    dts = []
    d = d0
    while len(dts) < days:
        if d.weekday() < 5:
            dts.append(d)
        d += timedelta(days=1)
    for k in range(8):
        px, drift, vol = random.uniform(100, 2000), random.uniform(-0.0001, 0.0008), random.uniform(0.012, 0.022)
        with open(os.path.join(folder, f"SYN{k+1}.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["date", "open", "high", "low", "close", "volume"])
            for i, dt in enumerate(dts):
                if i % 150 == 0:
                    drift = random.uniform(-0.0006, 0.0014)   # regime change
                o = px * (1 + random.gauss(0, vol / 3))
                c_ = o * (1 + drift + random.gauss(0, vol))
                h, l = max(o, c_) * (1 + abs(random.gauss(0, vol / 2))), min(o, c_) * (1 - abs(random.gauss(0, vol / 2)))
                w.writerow([dt.isoformat(), f"{o:.2f}", f"{h:.2f}", f"{l:.2f}", f"{c_:.2f}", 100000])
                px = c_
    print(f"Wrote 8 SYNTHETIC series to {folder}. They are random: results on them mean nothing.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["demo", "backtest", "signals"])
    ap.add_argument("--data", default="trading/data/synthetic")
    ap.add_argument("--config", default="trading/config.json")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    c = cfg_load(a.config)
    if a.mode == "demo":
        demo(a.data, a.seed)
    else:
        data = load_data(a.data)
        if a.mode == "signals":
            signals(data, c)
        else:
            curve, trades, pos, _ = backtest(data, c)
            report(curve, trades, pos, data, c)
