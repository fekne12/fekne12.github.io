#!/usr/bin/env python3
"""Fetch delayed quotes from Yahoo Finance chart API (no key) -> quotes.json.
Runs in GitHub Actions every 20 min; the app reads the JSON same-origin."""
import http.cookiejar, json, sys, time, urllib.parse, urllib.request

SYMBOLS = ["^GSPC","^NDX","^DJI","^KS11","^VIX","^TNX","KRW=X","JPY=X","EURUSD=X","CNY=X","GBPUSD=X",
 "AAPL","MSFT","NVDA","GOOGL","GOOG","AMZN","META","TSLA","AVGO","AMD","MU","SNDK","INTC","NFLX","CRM","ORCL","PLTR","COIN",
 "VOO","SPY","QQQ","QQQM","SCHD","SPYM","JEPI","JEPQ","O","MAIN","MO","KO","AXP","BAC","CVX","OXY","BRK-B",
 "SGOV","BIL","SHY","TLT","IEF","GLD","IAU","LLY","JNJ","CAT","LMT","RTX","ASTS","IONQ","RGTI","ARKK","SOXX","SMH","MSTR","TQQQ",
 "BABA","JD","BIDU","PDD","ROKU","CRSP","CMG","HLT","QSR","BN","GEV","HOOD","RKLB","TSM","ASML","COST","WMT","JPM","V","MA","UNH","XOM","PG","HD"]

def fetch(symbols, range_="1y", interval="1d"):
    q = urllib.parse.quote(",".join(symbols), safe=",")
    url = f"https://query1.finance.yahoo.com/v7/finance/spark?symbols={q}&range={range_}&interval={interval}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def _raw(x):
    return x.get("raw") if isinstance(x, dict) else x

def fetch_fundamentals():
    """Analyst targets + financials via Yahoo quoteSummary (crumb session).
    Best-effort: on any failure return {} so quotes still publish."""
    out = {}
    try:
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        H = {"User-Agent": "Mozilla/5.0"}
        try:
            op.open(urllib.request.Request("https://fc.yahoo.com", headers=H), timeout=15)
        except Exception:
            pass
        crumb = op.open(urllib.request.Request(
            "https://query2.finance.yahoo.com/v1/test/getcrumb", headers=H),
            timeout=15).read().decode().strip()
        modules = "price,summaryDetail,defaultKeyStatistics,financialData,earningsTrend,recommendationTrend"
        for sym in SYMBOLS:
            if sym.startswith("^") or sym == "KRW=X":
                continue
            url = ("https://query2.finance.yahoo.com/v10/finance/quoteSummary/" +
                   urllib.parse.quote(sym) + "?modules=" + modules +
                   "&crumb=" + urllib.parse.quote(crumb))
            try:
                with op.open(urllib.request.Request(url, headers=H), timeout=20) as r:
                    d = json.load(r)
                res = (d.get("quoteSummary", {}).get("result") or [None])[0]
                if not res:
                    continue
                fd = res.get("financialData", {})
                ks = res.get("defaultKeyStatistics", {})
                sd = res.get("summaryDetail", {})
                trend = {t.get("period"): t for t in
                         res.get("earningsTrend", {}).get("trend", [])}
                def est(period, kind):
                    e = (trend.get(period, {}).get(kind) or {})
                    return {"avg": _raw(e.get("avg")), "low": _raw(e.get("low")),
                            "high": _raw(e.get("high")),
                            "analysts": _raw(e.get("numberOfAnalysts")),
                            "growth": _raw(e.get("growth"))}
                rec = (res.get("recommendationTrend", {}).get("trend") or [{}])[0]
                shares = _raw(ks.get("sharesOutstanding"))
                fcf = _raw(fd.get("freeCashflow"))
                entry = {
                    "price": _raw(fd.get("currentPrice")),
                    "eps": _raw(ks.get("trailingEps")),
                    "forwardEps": _raw(ks.get("forwardEps")),
                    "per": _raw(sd.get("trailingPE")),
                    "forwardPer": _raw(sd.get("forwardPE")),
                    "bvps": _raw(ks.get("bookValue")),
                    "divYield": _raw(sd.get("dividendYield")),
                    "targetLow": _raw(fd.get("targetLowPrice")),
                    "targetMean": _raw(fd.get("targetMeanPrice")),
                    "targetMedian": _raw(fd.get("targetMedianPrice")),
                    "targetHigh": _raw(fd.get("targetHighPrice")),
                    "analysts": _raw(fd.get("numberOfAnalystOpinions")),
                    "recommendation": fd.get("recommendationKey"),
                    "rec": {k: rec.get(k) for k in
                            ("strongBuy", "buy", "hold", "sell", "strongSell")},
                    "revenue": _raw(fd.get("totalRevenue")),
                    "revenueGrowth": _raw(fd.get("revenueGrowth")),
                    "grossMargin": _raw(fd.get("grossMargins")),
                    "operatingMargin": _raw(fd.get("operatingMargins")),
                    "profitMargin": _raw(fd.get("profitMargins")),
                    "roe": _raw(fd.get("returnOnEquity")),
                    "fcf": fcf,
                    "fcfPerShare": round(fcf / shares, 4) if fcf and shares else None,
                    "cash": _raw(fd.get("totalCash")),
                    "debt": _raw(fd.get("totalDebt")),
                    "ebitda": _raw(fd.get("ebitda")),
                    "epsEst0y": est("0y", "earningsEstimate"),
                    "epsEst1y": est("+1y", "earningsEstimate"),
                    "revEst0y": est("0y", "revenueEstimate"),
                    "revEst1y": est("+1y", "revenueEstimate"),
                }
                if entry["eps"] is not None or entry["targetMean"] is not None:
                    out[sym] = entry
            except Exception as e:
                print("fundamentals skip", sym, e, file=sys.stderr)
            time.sleep(0.15)
    except Exception as e:
        print("fundamentals failed", e, file=sys.stderr)
    return out

def main(out):
    quotes = {}
    for i in range(0, len(SYMBOLS), 20):
        chunk = SYMBOLS[i:i+20]
        for attempt in range(3):
            try:
                data = fetch(chunk)
                break
            except Exception as e:
                print("retry", chunk[0], e, file=sys.stderr)
                time.sleep(5 * (attempt + 1))
        else:
            continue
        for item in data.get("spark", {}).get("result", []):
            resp = (item.get("response") or [None])[0]
            if not resp:
                continue
            meta = resp.get("meta", {})
            closes, times = [], []
            ind = (resp.get("indicators", {}).get("quote") or [{}])[0]
            stamps = resp.get("timestamp") or []
            for i, c in enumerate(ind.get("close", [])):
                if c is not None:
                    closes.append(round(c, 2))
                    times.append(stamps[i] if i < len(stamps) else None)
            price = meta.get("regularMarketPrice")
            prev = meta.get("chartPreviousClose")
            # previous close = second-to-last daily close when available
            if len(closes) >= 2:
                prev = closes[-2]
            def last_of(key):
                vals = [v for v in ind.get(key, []) if v is not None]
                return round(vals[-1], 2) if vals else None
            quotes[item["symbol"]] = {
                "price": price,
                "prevClose": prev,
                "changePct": round((price - prev) / prev * 100, 2) if price and prev else None,
                "time": meta.get("regularMarketTime"),
                # meta.regularMarketOpen is usually absent; take last daily bar
                "open": last_of("open") if last_of("open") is not None else meta.get("regularMarketOpen"),
                "dayHigh": meta.get("regularMarketDayHigh") if meta.get("regularMarketDayHigh") is not None else last_of("high"),
                "dayLow": meta.get("regularMarketDayLow") if meta.get("regularMarketDayLow") is not None else last_of("low"),
                "volume": meta.get("regularMarketVolume"),
                "high52": meta.get("fiftyTwoWeekHigh"),
                "low52": meta.get("fiftyTwoWeekLow"),
                "name": meta.get("longName") or meta.get("shortName"),
                "series": closes[-252:],
                "times": times[-252:],
            }
    if not quotes:
        print("no quotes fetched", file=sys.stderr)
        return 1
    # intraday (5m, last session) for day-movement sparklines; best-effort
    for i in range(0, len(SYMBOLS), 20):
        chunk = SYMBOLS[i:i+20]
        try:
            data = fetch(chunk, "1d", "5m")
        except Exception as e:
            print("intraday skip", chunk[0], e, file=sys.stderr)
            continue
        for item in data.get("spark", {}).get("result", []):
            resp = (item.get("response") or [None])[0]
            q = quotes.get(item["symbol"])
            if not resp or not q:
                continue
            ind = (resp.get("indicators", {}).get("quote") or [{}])[0]
            stamps = resp.get("timestamp") or []
            pts, ts = [], []
            for j, c in enumerate(ind.get("close", [])):
                if c is not None:
                    pts.append(round(c, 2))
                    ts.append(stamps[j] if j < len(stamps) else None)
            if len(pts) >= 2:
                q["intraday"] = pts
                q["intradayTimes"] = ts
                opens = [v for v in ind.get("open", []) if v is not None]
                highs = [v for v in ind.get("high", []) if v is not None]
                lows = [v for v in ind.get("low", []) if v is not None]
                if opens:
                    q["open"] = round(opens[0], 2)
                if highs:
                    q["dayHigh"] = round(max(highs), 2)
                if lows:
                    q["dayLow"] = round(min(lows), 2)
    # open/day high/low: spark has close only, chart endpoint has OHLC (last bar)
    for sym in SYMBOLS:
        q = quotes.get(sym)
        if not q:
            continue
        try:
            url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
                   + urllib.parse.quote(sym, safe="") + "?range=5d&interval=1d")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                res = (json.load(r).get("chart", {}).get("result") or [None])[0]
            ind = ((res or {}).get("indicators", {}).get("quote") or [{}])[0]
            for key, field in (("open", "open"), ("high", "dayHigh"), ("low", "dayLow")):
                vals = [v for v in ind.get(key, []) if v is not None]
                if vals:
                    q[field] = round(vals[-1], 2)
        except Exception as e:
            print("ohlc skip", sym, e, file=sys.stderr)
        time.sleep(0.1)
    fundamentals = fetch_fundamentals()
    payload = {"generated_at": int(time.time()), "source": "Yahoo Finance (delayed)",
               "quotes": quotes, "fundamentals": fundamentals}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: {len(quotes)} symbols, {len(fundamentals)} fundamentals")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "quotes.json"))
