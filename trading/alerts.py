"""Portfolio watcher: prices, stop/target alerts, news headlines, benchmark comparison, Telegram message.

It never places orders. You place every order in your own demat account.

  python trading/alerts.py                      # dry run: prints the message
  python trading/alerts.py --send               # also sends it to Telegram
  python trading/alerts.py --portfolio path.json

Telegram setup: create a bot with @BotFather, then put these two lines in trading/.env (never paste the token in chat):
  TELEGRAM_BOT_TOKEN=...
  TELEGRAM_CHAT_ID=...
"""
import argparse, datetime, json, os, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))


def env():
    p = os.path.join(HERE, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)


def http(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read()


def history(ticker, rng="1y"):
    j = json.loads(http(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?range={rng}&interval=1d"))
    r = j["chart"]["result"][0]
    out = []
    for t, c, h in zip(r["timestamp"], r["indicators"]["quote"][0]["close"], r["indicators"]["quote"][0]["high"]):
        if c is not None:
            out.append((datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date().isoformat(), c, h))
    return out


def headlines(sym, n=3):
    try:
        q = urllib.parse.quote(f"{sym} share NSE")
        root = ET.fromstring(http(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"))
        return [i.findtext("title") for i in root.iter("item")][:n]
    except Exception:
        return []


def build(pf):
    rules = pf.get("rules", {})
    max_pos, min_cash = rules.get("max_pos_pct", 20), rules.get("min_cash_pct", 10)
    trail_act, trail = rules.get("trail_activate_pct", 8), rules.get("trail_pct", 12)
    lines, alerts, value = [], [], pf["cash"]
    rows = []
    for h in pf["holdings"]:
        hist = history(h["sym"] + ".NS")
        px = hist[-1][1]
        since = [x for x in hist if x[0] >= h["bought"]] if h.get("bought") else hist
        peak = max([x[2] for x in since] + [h["avg"]])
        v = px * h["qty"]; value += v
        rows.append((h, px, v, peak))
    for h, px, v, peak in rows:
        pnl = (px / h["avg"] - 1) * 100
        w = v / value * 100
        lines.append(f"{h['sym']}: {h['qty']} x {px:,.2f} = {v:,.0f} | P&L {pnl:+.1f}% | weight {w:.0f}%")
        if h.get("stop") and px <= h["stop"]:
            alerts.append(f"STOP HIT {h['sym']}: {px:,.2f} <= stop {h['stop']:,.2f}. Review and decide. You place any order.")
        if h.get("target") and px >= h["target"]:
            alerts.append(f"TARGET REACHED {h['sym']}: {px:,.2f} >= {h['target']:,.2f}. Consider booking part or all.")
        single = h.get("bucket") not in ("core", "gold")  # index and gold funds are exempt from stock rules
        if single and peak >= h["avg"] * (1 + trail_act / 100):
            ts = peak * (1 - trail / 100)
            if ts > (h.get("stop") or 0):
                alerts.append(f"RAISE STOP {h['sym']}: peak {peak:,.2f}, trailing level {ts:,.2f} (now {h.get('stop') or 'none'}).")
        if single and w > max_pos:
            alerts.append(f"CONCENTRATION {h['sym']} is {w:.0f}% of portfolio (cap {max_pos}%).")
    cash_pct = pf["cash"] / value * 100
    if cash_pct < min_cash:
        alerts.append(f"CASH {cash_pct:.0f}% is below the {min_cash}% floor.")
    ret = (value / pf["start_capital"] - 1) * 100
    bench = ""
    try:
        b = history(pf.get("benchmark", "^NSEI"), "5y")
        first = next(x for x in b if x[0] >= pf["start_date"])
        bret = (b[-1][1] / first[1] - 1) * 100
        bench = f"Since {pf['start_date']}: you {ret:+.1f}% vs {pf.get('benchmark', '^NSEI')} {bret:+.1f}% ({'ahead' if ret > bret else 'behind'} by {abs(ret-bret):.1f} pts)"
    except Exception as e:
        bench = f"Benchmark unavailable ({type(e).__name__})"
    msg = [f"Portfolio report {datetime.date.today()}",
           f"Value INR {value:,.0f} | cash {pf['cash']:,.0f} ({cash_pct:.0f}%) | total {ret:+.1f}% on INR {pf['start_capital']:,.0f}",
           bench, ""] + (lines or ["No holdings yet (all cash)."]) + [""]
    msg += (["ALERTS"] + alerts) if alerts else ["No alerts."]
    news = [(h["sym"], headlines(h["sym"])) for h, *_ in rows]
    if any(n for _, n in news):
        msg += ["", "HEADLINES (unverified, read the source before acting)"]
        for s, n in news:
            msg += [f"{s}: {t}" for t in n]
    msg += ["", "Info only, not advice. You place all orders."]
    return "\n".join(msg)


def send(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in trading/.env")
    body = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
    http(f"https://api.telegram.org/bot{tok}/sendMessage", body)
    print("Sent to Telegram.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--portfolio", default=os.path.join(HERE, "portfolio.json"))
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    env()
    sample = not os.path.exists(a.portfolio)
    if sample:
        a.portfolio = os.path.join(HERE, "portfolio.example.json")
    msg = build(json.load(open(a.portfolio, encoding="utf8")))
    if sample:
        msg = "SAMPLE DATA: create trading/portfolio.json for your real holdings.\n\n" + msg
    print(msg)
    if a.send:
        send(msg)
