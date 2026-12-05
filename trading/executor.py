"""Systematic order executor. PAPER by default. You run it; Claude does not.

It executes ONLY orders listed in an approved orders file that points at a council verdict,
and only if every hard risk gate below passes. It makes no decisions of its own.

  python trading/executor.py run --orders trading/orders/2026-12-07.json            # paper
  python trading/executor.py run --orders ... --live --confirm                      # live (gated)
  python trading/executor.py monitor                                                # paper stops/targets
  python trading/executor.py status

Live mode needs: KITE_API_KEY and KITE_ACCESS_TOKEN in trading/.env, the `kiteconnect` package,
today >= live_allowed_from in limits, and you typing EXECUTE. The live broker class is UNTESTED:
written from the broker's public docs. Test with a single share first.
Stop the whole system any time by creating an empty file named trading/KILL.
"""
import argparse, csv, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import alerts  # reuse price history, .env loader and Telegram sender
import decision  # 70% hardened rules + 30% council blend

LIMITS = dict(
    sleeve_cap_inr=235000,       # owner decision 2026-12-06: up to 50% of INR 4.7 lakh in Indian stocks
    max_orders_per_day=3,
    max_limit_deviation_pct=1.0,  # limit price must be within this of the last close
    live_allowed_from="2027-03-05",  # council: 3 months of paper first
    exchange="NSE",
)
TODAY = datetime.date.today().isoformat()


def limits():
    p = os.path.join(HERE, "limits.json")
    out = dict(LIMITS)
    if os.path.exists(p):
        out.update(json.load(open(p, encoding="utf8")))
    return out


class Paper:
    def __init__(self, path):
        self.path = path
        self.s = json.load(open(path)) if os.path.exists(path) else dict(cash=470000.0, positions={}, trades=[], orders_today={})

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        json.dump(self.s, open(self.path, "w"), indent=2)

    def exposure(self):
        return sum(p["qty"] * p["avg"] for p in self.s["positions"].values())

    def held(self, sym):
        return self.s["positions"].get(sym, {}).get("qty", 0)

    def place(self, o, px):
        fill = px
        v = o["qty"] * fill
        if o["side"] == "BUY":
            if v > self.s["cash"]:
                return "rejected: not enough cash"
            self.s["cash"] -= v
            p = self.s["positions"].setdefault(o["sym"], dict(qty=0, avg=0, stop=o["stop"], target=o["target"]))
            p["avg"] = (p["avg"] * p["qty"] + v) / (p["qty"] + o["qty"]); p["qty"] += o["qty"]
            p["stop"], p["target"] = o["stop"], o["target"]
        else:
            self.s["cash"] += v
            p = self.s["positions"][o["sym"]]; p["qty"] -= o["qty"]
            if p["qty"] == 0:
                del self.s["positions"][o["sym"]]
        self.s["trades"].append(dict(date=TODAY, **{k: o[k] for k in ("sym", "side", "qty")}, price=fill, mode="paper"))
        self.s["orders_today"][TODAY] = self.s["orders_today"].get(TODAY, 0) + 1
        return f"paper fill {o['side']} {o['qty']} {o['sym']} @ {fill:,.2f}"


class Kite:
    """Live broker via Zerodha Kite Connect. UNTESTED. Delivery (CNC) limit orders on NSE only."""
    def __init__(self):
        from kiteconnect import KiteConnect
        self.k = KiteConnect(api_key=os.environ["KITE_API_KEY"])
        self.k.set_access_token(os.environ["KITE_ACCESS_TOKEN"])

    def place(self, o, px):
        k = self.k
        oid = k.place_order(variety=k.VARIETY_REGULAR, exchange=k.EXCHANGE_NSE, tradingsymbol=o["sym"],
                            transaction_type=k.TRANSACTION_TYPE_BUY if o["side"] == "BUY" else k.TRANSACTION_TYPE_SELL,
                            quantity=o["qty"], product=k.PRODUCT_CNC, order_type=k.ORDER_TYPE_LIMIT,
                            price=o["limit"], validity=k.VALIDITY_DAY)
        msg = f"live order id {oid}: {o['side']} {o['qty']} {o['sym']} limit {o['limit']}"
        if o["side"] == "BUY":  # protective stop as a GTT; check it exists in your broker app
            gid = k.place_gtt(trigger_type=k.GTT_TYPE_SINGLE, tradingsymbol=o["sym"], exchange="NSE",
                              trigger_values=[o["stop"]], last_price=px,
                              orders=[dict(transaction_type=k.TRANSACTION_TYPE_SELL, quantity=o["qty"],
                                           order_type=k.ORDER_TYPE_LIMIT, product=k.PRODUCT_CNC, price=round(o["stop"] * 0.99, 2))])
            msg += f" | stop GTT {gid} at {o['stop']}"
        return msg


def check(o, lim, last, held, exposure, orders_today):
    """Return a list of reasons to reject. Empty list = pass."""
    bad = []
    if o["side"] not in ("BUY", "SELL"): bad.append("side must be BUY or SELL")
    if not isinstance(o.get("qty"), int) or o["qty"] <= 0: bad.append("qty must be a positive integer")
    if bad: return bad
    dev = abs(o["limit"] / last - 1) * 100
    if dev > lim["max_limit_deviation_pct"]: bad.append(f"limit {o['limit']} is {dev:.1f}% from last close {last:.2f}")
    if o["side"] == "BUY":
        if not (o.get("stop") and o.get("target")): bad.append("every BUY needs a stop and a target")
        elif not (o["stop"] < o["limit"] < o["target"]): bad.append("need stop < limit < target")
        if exposure + o["qty"] * o["limit"] > lim["sleeve_cap_inr"]: bad.append(f"exceeds sleeve cap INR {lim['sleeve_cap_inr']:,}")
    elif o["qty"] > held: bad.append(f"cannot sell {o['qty']}, hold {held} (no shorting)")
    if orders_today >= lim["max_orders_per_day"]: bad.append("daily order limit reached")
    return bad


def log(row):
    p = os.path.join(HERE, "journal.csv")
    new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        if new: w.writerow(["time", "sym", "side", "qty", "limit", "result", "thesis"])
        w.writerow(row)


def run(a):
    alerts.env()
    lim = limits()
    if os.path.exists(os.path.join(HERE, "KILL")):
        raise SystemExit("KILL file present: all trading stopped.")
    f = json.load(open(a.orders, encoding="utf8"))
    if f.get("date") != TODAY: raise SystemExit(f"Orders file is for {f.get('date')}, today is {TODAY}. Refusing stale orders.")
    verdict = f.get("council_verdict", "")
    if not verdict or not os.path.exists(verdict if os.path.isabs(verdict) else os.path.join(HERE, "..", verdict)):
        raise SystemExit("Orders file must point to an existing council verdict file (council_verdict).")
    if f.get("status") != "council_approved": raise SystemExit('Orders file status must be "council_approved".')
    broker = Paper(os.path.join(HERE, "state", "paper.json"))
    if a.live:
        if TODAY < lim["live_allowed_from"]: raise SystemExit(f"Live trading not allowed before {lim['live_allowed_from']} (paper period).")
        if not a.confirm or input("Type EXECUTE to place LIVE orders: ").strip() != "EXECUTE": raise SystemExit("Not confirmed.")
        live = Kite()
    out = []
    for o in f["orders"]:
        last = alerts.history(o["sym"] + ".NS", "5d")[-1][1]
        blend = ""
        if o.get("side") == "BUY" and not o.get("qty") is None:
            cs = o.get("council_score")
            if not isinstance(cs, (int, float)) or not 0 <= cs <= 10:
                res = "REJECTED: every BUY needs council_score between 0 and 10 from the market-council verdict"
                log([datetime.datetime.now().isoformat(timespec="seconds"), o.get("sym"), o.get("side"), o.get("qty"), o.get("limit"), res, o.get("thesis", "")])
                out.append(f"{o.get('sym')}: {res}"); continue
            d = decision.decide(o["sym"], cs, (o["limit"] - o.get("stop", 0)) / o["limit"] * 100)
            blend = f" [rules {d['rules']} x70% + council {cs} x30% = {d['final']}; {d['verdict']}]"
            o = dict(o, qty=int(o["qty"] * d["size"]))
            if o["qty"] <= 0:
                res = "REJECTED:" + blend
                log([datetime.datetime.now().isoformat(timespec="seconds"), o.get("sym"), o.get("side"), 0, o.get("limit"), res, o.get("thesis", "")])
                out.append(f"{o.get('sym')}: {res}"); continue
        bad = check(o, lim, last, broker.held(o["sym"]), broker.exposure(), broker.s["orders_today"].get(TODAY, 0))
        if bad:
            res = "REJECTED: " + "; ".join(bad)
        else:
            res = (live if a.live else broker).place(o, last)
            if a.live:
                broker.s["orders_today"][TODAY] = broker.s["orders_today"].get(TODAY, 0) + 1
        log([datetime.datetime.now().isoformat(timespec="seconds"), o.get("sym"), o.get("side"), o.get("qty"), o.get("limit"), res, o.get("thesis", "")])
        out.append(f"{o.get('sym')}: {res}{blend}")
    broker.save()
    msg = "Executor run (" + ("LIVE" if a.live else "paper") + ")\n" + "\n".join(out)
    print(msg)
    if a.notify: alerts.send(msg)


def monitor(a):
    alerts.env()
    sp = os.path.join(HERE, "state", "paper.json")
    if not os.path.exists(sp):
        print("No paper account yet (no orders have been run). Nothing to monitor.")
        return
    b = Paper(sp)
    out = []
    for sym, p in list(b.s["positions"].items()):
        px = alerts.history(sym + ".NS", "5d")[-1][1]
        if px <= p["stop"] or px >= p["target"]:
            why = "STOP" if px <= p["stop"] else "TARGET"
            out.append(f"{why} {sym}: {b.place(dict(sym=sym, side='SELL', qty=p['qty']), px)}")
    b.save()
    print("\n".join(out) or "No paper exits today.")
    if out and a.notify: alerts.send("Paper exits\n" + "\n".join(out))


def status(a):
    b = Paper(os.path.join(HERE, "state", "paper.json"))
    print(f"Paper cash {b.s['cash']:,.0f} | exposure {b.exposure():,.0f} | positions {json.dumps(b.s['positions'])} | trades {len(b.s['trades'])}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "monitor", "status"])
    ap.add_argument("--orders"); ap.add_argument("--live", action="store_true")
    ap.add_argument("--confirm", action="store_true"); ap.add_argument("--notify", action="store_true")
    a = ap.parse_args()
    {"run": run, "monitor": monitor, "status": status}[a.cmd](a)
