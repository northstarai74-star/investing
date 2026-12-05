"""Download daily OHLC for NSE symbols from Yahoo's public chart endpoint into CSVs (data only, nothing executed)."""
import csv, json, sys, urllib.request, datetime
syms = sys.argv[2:] or ["SBIN","RELIANCE","TCS","INFY","HDFCBANK","ICICIBANK","ITC","LT","HINDUNILVR","BHARTIARTL","MARUTI","SUNPHARMA"]
out = sys.argv[1]
for s in syms:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{s}.NS?range=10y&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        j = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
        q = j["indicators"]["quote"][0]; n = 0
        with open(f"{out}/{s}.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["date","open","high","low","close","volume"])
            for t,o,h,l,c,v in zip(j["timestamp"],q["open"],q["high"],q["low"],q["close"],q["volume"]):
                if None in (o,h,l,c): continue
                w.writerow([datetime.datetime.utcfromtimestamp(t+19800).date().isoformat(),f"{o:.2f}",f"{h:.2f}",f"{l:.2f}",f"{c:.2f}",v or 0]); n+=1
        print(s, n, "rows")
    except Exception as e:
        print(s, "FAILED", type(e).__name__, str(e)[:80])
