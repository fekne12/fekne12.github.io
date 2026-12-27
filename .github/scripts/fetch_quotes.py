#!/usr/bin/env python3
"""Fetch delayed quotes from Yahoo Finance chart API (no key) -> quotes.json.
Runs in GitHub Actions every 20 min; the app reads the JSON same-origin."""
import json, sys, time, urllib.parse, urllib.request

SYMBOLS = ["^GSPC","^NDX","^DJI","^VIX","^TNX","KRW=X",
 "AAPL","MSFT","NVDA","GOOGL","GOOG","AMZN","META","TSLA","AVGO","AMD","MU","SNDK","INTC","NFLX","CRM","ORCL","PLTR","COIN",
 "VOO","SPY","QQQ","QQQM","SCHD","SPYM","JEPI","JEPQ","O","MAIN","MO","KO","AXP","BAC","CVX","OXY","BRK-B",
 "SGOV","BIL","SHY","TLT","IEF","GLD","IAU","LLY","JNJ","CAT","LMT","RTX","ASTS","IONQ","RGTI","ARKK","SOXX","SMH","MSTR","TQQQ",
 "BABA","JD","BIDU","PDD","ROKU","CRSP","CMG","HLT","QSR","BN","GEV","HOOD","RKLB","TSM","ASML","COST","WMT","JPM","V","MA","UNH","XOM","PG","HD"]

def fetch(symbols):
    q = urllib.parse.quote(",".join(symbols), safe=",")
    url = f"https://query1.finance.yahoo.com/v7/finance/spark?symbols={q}&range=1y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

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
            quotes[item["symbol"]] = {
                "price": price,
                "prevClose": prev,
                "changePct": round((price - prev) / prev * 100, 2) if price and prev else None,
                "time": meta.get("regularMarketTime"),
                "open": meta.get("regularMarketOpen"),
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
    payload = {"generated_at": int(time.time()), "source": "Yahoo Finance (delayed)", "quotes": quotes}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: {len(quotes)} symbols")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "quotes.json"))
