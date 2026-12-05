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
:root{--bg:#eef2f6;--card:#ffffff;--tx:#0f1b2a;--mut:#5b6b7e;--line:#dde4ec;--ok:#0f8a5f;--okbg:#e3f6ee;--bad:#c62f3b;--badbg:#fdeaec;--warn:#9a6a00;--warnbg:#fff4d6;--acc:#0e7c86;--accbg:#dff3f5;--c2:#d99a1e;--c3:#7a5cd1;--sh:0 1px 3px rgba(15,27,42,.08)}
@media (prefers-color-scheme:dark){:root{--bg:#0a1119;--card:#121b26;--tx:#e8eef5;--mut:#8a9bb0;--line:#223142;--ok:#34d399;--okbg:#0e2d25;--bad:#ff7b86;--badbg:#3a1a20;--warn:#fbbf24;--warnbg:#33280c;--acc:#2dd4bf;--accbg:#0f2f33;--c2:#f0b84a;--c3:#a78bfa;--sh:none}}
*{box-sizing:border-box}
body{margin:0 auto;padding:24px 20px 40px;background:var(--bg);color:var(--tx);font:14px/1.5 system-ui,Segoe UI,sans-serif;max-width:1120px}
header{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin-bottom:18px}
h1{font-size:22px;margin:0;letter-spacing:-.01em}h2{font-size:12px;margin:0 0 12px;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);font-weight:600}
.sub{color:var(--mut);font-size:12px}.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:11px;font-weight:600;background:var(--warnbg);color:var(--warn);margin-left:6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px;box-shadow:var(--sh)}
.hero{display:grid;grid-template-columns:1.4fr 1fr 1fr 1fr;gap:14px;margin-bottom:14px}
@media (max-width:820px){.hero{grid-template-columns:1fr 1fr}}
.hero .card{margin:0}.k .l{color:var(--mut);font-size:12px;margin-bottom:2px}.k .v{font-size:24px;font-weight:650;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.k.main .v{font-size:32px}.k .s{color:var(--mut);font-size:12px;margin-top:2px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left;font-size:13px}
th{color:var(--mut);font-weight:500;font-size:11px;text-transform:uppercase;letter-spacing:.04em}tr:last-child td{border-bottom:0}
.n{text-align:right}.pos{color:var(--ok)}.neg{color:var(--bad)}.mut{color:var(--mut)}
.tag{display:inline-block;padding:1px 8px;border-radius:99px;font-size:11px;font-weight:600;background:var(--accbg);color:var(--acc)}
.alert{padding:9px 12px;border-radius:8px;margin:6px 0;border-left:4px solid var(--bad);background:var(--badbg)}
.alert.w{border-color:var(--warn);background:var(--warnbg)}.alert.ok{border-color:var(--ok);background:var(--okbg)}
.alloc{margin-bottom:14px}.alloc .row{display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px}
.bar{height:10px;background:var(--line);border-radius:99px;position:relative;overflow:visible}.bar i{display:block;height:100%;border-radius:99px;background:var(--acc)}
.bar b{position:absolute;top:-4px;width:2px;height:18px;background:var(--tx);border-radius:1px}
.alloc.g i{background:var(--c2)}.alloc.s i{background:var(--c3)}
.legend{display:flex;gap:16px;font-size:12px;color:var(--mut);margin-top:8px}.legend span:before{content:"";display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle;border-radius:2px;background:var(--acc)}.legend .g:before{background:var(--mut)}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.6fr);gap:14px}@media (max-width:820px){.two{grid-template-columns:1fr}}.two .card{margin:0}
.stack{display:flex;height:16px;border-radius:99px;overflow:hidden;background:var(--line);margin:2px 0 10px}.stack i{display:block;height:100%}
.sw{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:12px;color:var(--mut);margin-bottom:16px}.sw span:before{content:"";display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:6px;background:var(--c)}
.dots{display:flex;gap:6px;margin:10px 0 4px}.dots i{flex:1;height:8px;border-radius:99px;background:var(--line)}.dots i.on{background:var(--ok)}.dots i.cur{background:var(--warn)}
.big{font-size:20px;font-weight:650;font-variant-numeric:tabular-nums}.mini{display:inline-block;height:6px;border-radius:99px;background:var(--acc);vertical-align:middle;margin-left:6px;opacity:.7}
.open{background:var(--okbg);color:var(--ok)}.shut{background:var(--line);color:var(--mut)}
.three{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin-bottom:14px}.three .card{margin:0}
.scroll{overflow-x:auto}ul{margin:4px 0 12px;padding-left:18px}li{margin:2px 0}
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


def alerts_limit():
    import executor
    return executor.limits()["live_allowed_from"]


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
    dot = "".join(f'<circle cx="{X(d):.1f}" cy="{Y(v):.1f}" r="5" fill="var(--acc)" stroke="var(--card)" stroke-width="2"/>' for d, v in pts_pf[-1:])
    area = ('<polygon fill="var(--acc)" opacity=".10" points="%s %.1f,%.1f %.1f,%.1f"/>' % (" ".join(f"{X(d):.1f},{Y(v):.1f}" for d, v in pts_pf), X(pts_pf[-1][0]), H - B, X(pts_pf[0][0]), H - B)) if len(pts_pf) > 1 else ""
    ends = [(pts_pf[-1], "var(--acc)")] if pts_pf else []
    lab = "".join(f'<text x="{min(X(d), W-L-4):.1f}" y="{Y(v)-9:.1f}" font-size="11" font-weight="600" fill="{c}" text-anchor="end">{v:,.0f}</text>' for (d, v), c in ends)
    grid = "".join(f'<line x1="{L}" x2="{W-L}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/><text x="{W-L}" y="{Y(v)-3:.1f}" font-size="10" fill="var(--mut)" text-anchor="end">{v/1000:,.0f}k</text>' for v in (lo + (hi - lo) * i / 3 for i in (1, 2)))
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img"><title>Portfolio versus Nifty</title>{grid}'
            f'<line x1="{L}" x2="{W-L}" y1="{Y(start_cap):.1f}" y2="{Y(start_cap):.1f}" stroke="var(--line)" stroke-dasharray="4 4"/>'
            f'{area}{line(pts_b, "var(--mut)", 1.5)}{line(pts_pf, "var(--acc)", 2.5)}{dot}{lab}'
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
    cls = {"core": "", "gold": " g", "sleeve": " s"}
    alloc = "".join(f'<div class="alloc{cls[k]}"><div class="row"><span>{k.title()}</span><span class="mut">{buckets[k]/value*100:.1f}% of {targets.get(k, 0)}% target</span></div>'
                    f'<div class="bar"><i style="width:{min(100, buckets[k]/value*100):.1f}%"></i><b style="left:{min(100, targets.get(k, 0))}%"></b></div></div>'
                    for k in ("core", "gold", "sleeve")) + f'<div class="alloc"><div class="row"><span>Cash</span><span class="mut">{cash_pct:.1f}% (undeployed money counts as cash)</span></div></div>'
    if buckets["other"]: alloc += f'<div class="mut">Unassigned bucket: {buckets["other"]/value*100:.1f}% (add "bucket": "core" | "gold" | "sleeve" to holdings)</div>'
    hold = "".join(
        f'<tr><td><b>{e(r["h"]["sym"])}</b></td><td><span class="tag">{e(str(r["h"].get("bucket", "-")))}</span></td><td class="n">{r["h"]["qty"]}</td><td class="n">{r["h"]["avg"]:,.2f}</td>'
        f'<td class="n">{r["px"]:,.2f}</td><td class="n">{r["v"]:,.0f}</td><td class="n">{pct((r["px"]/r["h"]["avg"]-1)*100)}<div class="mut" style="font-size:11px">{(r["px"]-r["h"]["avg"])*r["h"]["qty"]:+,.0f}</div></td><td class="n">{r["w"]:.1f}%<span class="mini" style="width:{min(r["w"],100)*0.5:.0f}px"></span></td>'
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
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
    is_open = now.weekday() < 5 and datetime.time(9, 15) <= now.time() <= datetime.time(15, 30)
    mkt = f'<span class="pill {"open" if is_open else "shut"}">NSE {"open" if is_open else "closed"} · {now:%H:%M} IST</span>'
    budget = pf.get("rules", {}).get("stock_budget_inr", round(pf["start_capital"] * targets.get("sleeve", 0) / 100))
    used = sum(r["v"] for r in rows if r["h"].get("bucket", "sleeve") not in ("core", "gold"))
    npos = sum(1 for r in rows if r["h"].get("bucket", "sleeve") not in ("core", "gold"))
    maxpos = pf.get("rules", {}).get("max_positions", 4)
    live_from = datetime.date.fromisoformat(alerts_limit())
    days_live = (live_from - datetime.date.today()).days
    live_txt = f"Live orders unlock in {days_live} days ({live_from})" if days_live > 0 else "Paper period over: live allowed if you choose"
    plan_card = (f'<div class="card"><h2>Stock budget</h2><div class="big">{inr(used)} of {inr(budget)}</div>'
                 f'<div class="bar" style="margin:10px 0"><i style="width:{min(100, used / budget * 100) if budget else 0:.1f}%"></i></div>'
                 f'<div class="mut">{npos} of {maxpos} positions · every buy needs a stop and a target</div></div>')
    safe_card = (f'<div class="card"><h2>Safety</h2><div class="big">Paper first</div><div class="mut" style="margin-top:6px">{live_txt}.<br>Stock budget cap INR 2,35,000 · max 3 orders a day · KILL file '
                 f'{"<b class=neg>PRESENT, trading stopped</b>" if os.path.exists(os.path.join(HERE, "KILL")) else "absent"}</div></div>')
    colors = [("core", "var(--acc)"), ("gold", "var(--c2)"), ("sleeve", "var(--c3)")]
    stack = "".join(f'<i style="width:{buckets[k]/value*100:.2f}%;background:{c}"></i>' for k, c in colors) + f'<i style="width:{cash_pct:.2f}%;background:var(--line)"></i>'
    sw = "".join(f'<span style="--c:{c}">{k.title()} {buckets[k]/value*100:.1f}%</span>' for k, c in colors) + f'<span style="--c:var(--mut)">Cash {cash_pct:.1f}%</span>'
    gap = f'{ret - bret:+.1f} pts you vs Nifty' if bret is not None else "benchmark unavailable"
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="300"><title>Portfolio dashboard</title><style>{CSS}</style></head><body>
<header><div><h1>Portfolio dashboard</h1><div class="sub">Updated {datetime.datetime.now():%Y-%m-%d %H:%M} · prices from public data, may be delayed · info only, you place all orders</div></div>{'<span class="pill">SAMPLE DATA: copy portfolio.example.json to portfolio.json</span>' if sample else mkt}</header>
<div class="hero">
<div class="card k main"><div class="l">Total value</div><div class="v">{inr(value)}</div><div class="s">Started with {inr(pf['start_capital'])}</div></div>
<div class="card k"><div class="l">Your return</div><div class="v">{pct(ret)}</div><div class="s">since {e(pf['start_date'])}</div></div>
<div class="card k"><div class="l">Nifty, same period</div><div class="v">{pct(bret) if bret is not None else "n/a"}</div><div class="s">{gap}</div></div>
<div class="card k"><div class="l">Cash</div><div class="v">{inr(pf['cash'])}</div><div class="s">{cash_pct:.0f}% of portfolio</div></div></div>
<div class="card"><h2>Alerts</h2>{"".join(f'<div class="alert {c}">{e(t)}</div>' for c, t in al) or '<div class="alert ok">No alerts. All guardrails OK.</div>'}</div>
<div class="card"><h2>Portfolio versus Nifty</h2>{chart(pts_pf, pts_b, pf['start_capital'])}<div class="legend"><span>You (one point per dashboard run)</span><span class="g">Nifty, rebased to {inr(pf['start_capital'])}</span></div></div>
<div class="three">{plan_card}{safe_card}<div class="card"><h2>Mix</h2><div class="stack">{stack}</div><div class="sw" style="margin:0">{sw}</div></div></div>
<div class="two"><div class="card"><h2>Allocation against targets</h2>{alloc}</div>
<div class="card"><h2>Holdings</h2><div class="scroll"><table><tr><th>Symbol</th><th>Bucket</th><th class="n">Qty</th><th class="n">Avg</th><th class="n">Price</th><th class="n">Value</th><th class="n">P&amp;L</th><th class="n">Weight</th><th class="n">Stop</th><th class="n">Target</th></tr>{hold}</table></div></div></div>
<div style="height:14px"></div>
{paper}
<div class="card"><h2>Headlines (unverified, read the source before acting)</h2>{news or '<span class="mut">None.</span>'}</div>
</body></html>"""
    open(a.out, "w", encoding="utf8").write(page)
    print("Wrote", a.out)


if __name__ == "__main__":
    main()
