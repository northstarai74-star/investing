"""Build trading/dashboard_live.html: a self-contained portfolio dashboard (no scripts, no network when viewing).

  python trading/build_dashboard.py                 # uses trading/portfolio.json (else the example file)
  python trading/build_dashboard.py --portfolio path.json --out path.html

Run it on a schedule (Task Scheduler) and keep the page open: it reloads itself every 5 minutes.
It only reads prices and news. It never places orders.
"""
import argparse, csv, datetime, html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import alerts

e = html.escape
CSS = """
:root{--bg:#fff;--card:#f6f6f4;--tx:#1d1d1b;--mut:#6b6b66;--line:#dcdcd6;--ok:#1b7f4b;--bad:#b3261e;--warn:#9a6700;--acc:#185fa5}
@media (prefers-color-scheme:dark){:root{--bg:#171716;--card:#222221;--tx:#ececE8;--mut:#9a9a94;--line:#3a3a37;--ok:#4cc38a;--bad:#f2766d;--warn:#e3b341;--acc:#6aa9e9}}
*{box-sizing:border-box}body{margin:0;padding:20px;background:var(--bg);color:var(--tx);font:14px/1.5 system-ui,Segoe UI,sans-serif;max-width:1100px;margin:auto}
h1{font-size:20px;margin:0}h2{font-size:15px;margin:0 0 10px}.sub{color:var(--mut);margin:2px 0 16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:14px}
.k .l{color:var(--mut);font-size:12px}.k .v{font-size:21px;font-weight:600}
table{width:100%;border-collapse:collapse}th,td{padding:6px;border-bottom:1px solid var(--line);text-align:left;font-size:13px}
th{color:var(--mut);font-weight:500}.n{text-align:right}.pos{color:var(--ok)}.neg{color:var(--bad)}
.alert{padding:6px 10px;border-radius:6px;margin:4px 0;border:1px solid var(--bad)}.alert.w{border-color:var(--warn)}.alert.ok{border-color:var(--ok)}
.bar{height:14px;background:var(--line);border-radius:4px;position:relative;margin:4px 0 10px}.bar i{display:block;height:100%;border-radius:4px;background:var(--acc)}
.bar b{position:absolute;top:-3px;width:2px;height:20px;background:var(--tx)}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:14px}.mut{color:var(--mut)}
"""


def pct(x):
    return f'<span class="{"pos" if x > 0 else "neg" if x < 0 else ""}">{x:+.1f}%</span>'


def inr(x):
    return f"INR {x:,.0f}"


def load_pf(path):
    if path and os.path.exists(path):
        return json.load(open(path, encoding="utf8")), False
    real = os.path.join(HERE, "portfolio.json")
    if os.path.exists(real):
        return json.load(open(real, encoding="utf8")), False
    return json.load(open(os.path.join(HERE, "portfolio.example.json"), encoding="utf8")), True


def snapshot(value):
    os.makedirs(os.path.join(HERE, "state"), exist_ok=True)
    p = os.path.join(HERE, "state", "history.csv")
    rows = {}
    if os.path.exists(p):
        rows = {r[0]: float(r[1]) for r in csv.reader(open(p)) if r}
    rows[datetime.date.today().isoformat()] = value
    with open(p, "w", newline="") as f:
        csv.writer(f).writerows(sorted(rows.items()))
    return sorted(rows.items())


def chart(pts_pf, pts_b, start_cap):
    W, H, L, B = 640, 190, 10, 20
    allv = [v for _, v in pts_pf + pts_b] or [start_cap]
    lo, hi = min(allv + [start_cap]) * 0.98, max(allv + [start_cap]) * 1.02
    ds = sorted({d for d, _ in pts_pf + pts_b}) or [datetime.date.today().isoformat()]
    d0 = datetime.date.fromisoformat(ds[0]).toordinal(); d1 = max(datetime.date.fromisoformat(ds[-1]).toordinal(), d0 + 1)
    X = lambda d: L + (datetime.date.fromisoformat(d).toordinal() - d0) / (d1 - d0) * (W - 2 * L)
    Y = lambda v: H - B - (v - lo) / max(hi - lo, 1) * (H - B - 10)
    line = lambda pts, c, w: ('<polyline fill="none" stroke="%s" stroke-width="%s" points="%s"/>' % (c, w, " ".join(f"{X(d):.1f},{Y(v):.1f}" for d, v in pts))) if len(pts) > 1 else ""
    dot = "".join(f'<circle cx="{X(d):.1f}" cy="{Y(v):.1f}" r="4" fill="var(--acc)"/>' for d, v in pts_pf[-1:])
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img"><title>Portfolio versus Nifty</title>'
            f'<line x1="{L}" x2="{W-L}" y1="{Y(start_cap):.1f}" y2="{Y(start_cap):.1f}" stroke="var(--line)" stroke-dasharray="4 4"/>'
            f'{line(pts_b, "var(--mut)", 1.5)}{line(pts_pf, "var(--acc)", 2.5)}{dot}'
            f'<text x="{L}" y="{H-4}" font-size="11" fill="var(--mut)">{ds[0]}</text><text x="{W-L}" y="{H-4}" font-size="11" fill="var(--mut)" text-anchor="end">{ds[-1]}</text></svg>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portfolio"); ap.add_argument("--out", default=os.path.join(HERE, "dashboard_live.html"))
    a = ap.parse_args()
    pf, sample = load_pf(a.portfolio)
    rules = pf.get("rules", {})
    targets = pf.get("targets", {"core": 85, "gold": 10, "sleeve": 5})
    max_pos, min_cash = rules.get("max_pos_pct", 20), rules.get("min_cash_pct", 10)
    ta, tr = rules.get("trail_activate_pct", 8), rules.get("trail_pct", 12)
    rows, value = [], pf["cash"]
    for h in pf["holdings"]:
        hist = alerts.history(h["sym"] + ".NS")
        px = hist[-1][1]; since = [x for x in hist if x[0] >= h["bought"]] if h.get("bought") else hist
        rows.append(dict(h=h, px=px, v=px * h["qty"], peak=max([x[2] for x in since] + [h["avg"]])))
        value += px * h["qty"]
    al = []
    for r in rows:
        h, px = r["h"], r["px"]; r["w"] = r["v"] / value * 100
        if h.get("stop") and px <= h["stop"]: al.append(("", f"STOP HIT {h['sym']}: {px:,.2f} at or below stop {h['stop']:,.2f}. Review; you place any order."))
        if h.get("target") and px >= h["target"]: al.append(("w", f"TARGET REACHED {h['sym']}: {px:,.2f} at or above {h['target']:,.2f}."))
        single = h.get("bucket") not in ("core", "gold")  # index and gold funds are exempt from stock rules
        if single and r["peak"] >= h["avg"] * (1 + ta / 100) and r["peak"] * (1 - tr / 100) > (h.get("stop") or 0):
            al.append(("w", f"RAISE STOP {h['sym']} to about {r['peak']*(1-tr/100):,.2f} (peak {r['peak']:,.2f})."))
        if single and r["w"] > max_pos: al.append(("w", f"CONCENTRATION {h['sym']} is {r['w']:.0f}% (cap {max_pos}%)."))
    cash_pct = pf["cash"] / value * 100
    if cash_pct < min_cash and pf["holdings"]: al.append(("w", f"Cash {cash_pct:.0f}% is below the {min_cash}% floor."))
    ret = (value / pf["start_capital"] - 1) * 100
    snaps = snapshot(value)
    pts_pf = [(pf["start_date"], pf["start_capital"])] + [s for s in snaps if s[0] > pf["start_date"]]
    bench_name, bret, pts_b = pf.get("benchmark", "^NSEI"), None, []
    try:
        b = [x for x in alerts.history(bench_name, "5y") if x[0] >= pf["start_date"]]
        if b:
            pts_b = [(d, pf["start_capital"] * c / b[0][1]) for d, c, _ in b]; bret = (b[-1][1] / b[0][1] - 1) * 100
    except Exception:
        pass
    # allocation by bucket
    buckets = {"core": 0.0, "gold": 0.0, "sleeve": 0.0, "other": 0.0}
    for r in rows: buckets[r["h"].get("bucket", "other") if r["h"].get("bucket") in buckets else "other"] += r["v"]
    alloc = "".join(f'<div>{k.title()} <span class="mut">{buckets[k]/value*100:.1f}% now, target {targets.get(k, 0)}%</span>'
                    f'<div class="bar"><i style="width:{min(100, buckets[k]/value*100):.1f}%"></i><b style="left:{min(100, targets.get(k, 0))}%"></b></div></div>'
                    for k in ("core", "gold", "sleeve")) + f'<div>Cash <span class="mut">{cash_pct:.1f}% (undeployed money counts as cash)</span></div>'
    if buckets["other"]: alloc += f'<div class="mut">Unassigned bucket: {buckets["other"]/value*100:.1f}% (add "bucket": "core" | "gold" | "sleeve" to holdings)</div>'
    hold = "".join(
        f'<tr><td>{e(r["h"]["sym"])}</td><td>{e(str(r["h"].get("bucket", "-")))}</td><td class="n">{r["h"]["qty"]}</td><td class="n">{r["h"]["avg"]:,.2f}</td>'
        f'<td class="n">{r["px"]:,.2f}</td><td class="n">{r["v"]:,.0f}</td><td class="n">{pct((r["px"]/r["h"]["avg"]-1)*100)}</td><td class="n">{r["w"]:.1f}%</td>'
        f'<td class="n">{r["h"].get("stop") or "-"}</td><td class="n">{r["h"].get("target") or "-"}</td></tr>' for r in rows) or '<tr><td colspan="10" class="mut">No holdings yet. All money is cash.</td></tr>'
    ps = os.path.join(HERE, "state", "paper.json")
    paper = ""
    if os.path.exists(ps):
        s = json.load(open(ps))
        pr = "".join(f'<tr><td>{e(k)}</td><td class="n">{p["qty"]}</td><td class="n">{p["avg"]:,.2f}</td><td class="n">{p["stop"]}</td><td class="n">{p["target"]}</td></tr>' for k, p in s["positions"].items()) or '<tr><td colspan="5" class="mut">No paper positions</td></tr>'
        tr_ = "".join(f'<tr><td>{t["date"]}</td><td>{e(t["sym"])}</td><td>{t["side"]}</td><td class="n">{t["qty"]}</td><td class="n">{t["price"]:,.2f}</td></tr>' for t in s["trades"][-8:][::-1])
        paper = (f'<div class="card"><h2>Paper sleeve (executor)</h2><div class="mut">Cash {inr(s["cash"])}</div><table><tr><th>Symbol</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Stop</th><th class="n">Target</th></tr>{pr}</table>'
                 f'<h2 style="margin-top:12px">Recent paper trades</h2><table><tr><th>Date</th><th>Symbol</th><th>Side</th><th class="n">Qty</th><th class="n">Price</th></tr>{tr_}</table></div>')
    news = ""
    for r in rows:
        hl = alerts.headlines(r["h"]["sym"])
        if hl: news += f'<div><b>{e(r["h"]["sym"])}</b><ul>' + "".join(f"<li>{e(t)}</li>" for t in hl) + "</ul></div>"
    gap = f'{ret - bret:+.1f} pts vs {e(bench_name)}' if bret is not None else "benchmark unavailable"
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="300"><title>Portfolio dashboard</title><style>{CSS}</style></head><body>
<h1>Portfolio dashboard</h1><div class="sub">Updated {datetime.datetime.now():%Y-%m-%d %H:%M} · prices from public data, may be delayed · info only, you place all orders{" · SAMPLE DATA (copy portfolio.example.json to portfolio.json)" if sample else ""}</div>
<div class="kpis">
<div class="card k"><div class="l">Total value</div><div class="v">{inr(value)}</div></div>
<div class="card k"><div class="l">Return since {e(pf['start_date'])}</div><div class="v">{pct(ret)}</div></div>
<div class="card k"><div class="l">Nifty over same period</div><div class="v">{pct(bret) if bret is not None else "n/a"}</div></div>
<div class="card k"><div class="l">You versus Nifty</div><div class="v">{gap}</div></div>
<div class="card k"><div class="l">Cash</div><div class="v">{inr(pf['cash'])}</div></div></div>
<div class="card"><h2>Alerts</h2>{"".join(f'<div class="alert {c}">{e(t)}</div>' for c, t in al) or '<div class="alert ok">No alerts. All guardrails OK.</div>'}</div>
<div class="card"><h2>Portfolio versus Nifty (both start at {inr(pf['start_capital'])})</h2>{chart(pts_pf, pts_b, pf['start_capital'])}<div class="mut">Blue: you (builds one point per dashboard run). Grey: Nifty, rebased.</div></div>
<div class="two"><div class="card"><h2>Allocation against targets</h2>{alloc}</div>
<div class="card"><h2>Holdings</h2><table><tr><th>Symbol</th><th>Bucket</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Price</th><th class="n">Value</th><th class="n">P&amp;L</th><th class="n">Weight</th><th class="n">Stop</th><th class="n">Target</th></tr>{hold}</table></div></div>
{paper}
<div class="card"><h2>Headlines (unverified, read the source before acting)</h2>{news or '<span class="mut">None.</span>'}</div>
</body></html>"""
    open(a.out, "w", encoding="utf8").write(page)
    print("Wrote", a.out)


if __name__ == "__main__":
    main()
