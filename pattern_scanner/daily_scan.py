"""Dagelijkse Swing Pattern Scanner over de S&P 500 (zelfde logica als tradingview/swing_pattern_scanner.txt).

Gebruik:  python3 pattern_scanner/daily_scan.py [--date JJJJ-MM-DD] [--days N] [--no-filter]
Schrijft een rapport naar pattern_scanner/output/scan_<datum>.md en print het.
Data: Yahoo Finance daily (5 jaar), S&P 500-lijst van Wikipedia.
"""
import argparse, datetime, io, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sps  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0"}


def http(url, timeout=30):
    for a in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception:
            if a == 3:
                raise
            time.sleep(2 * (a + 1))


def universe():
    import pandas as pd
    html = http("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies").decode()
    t = [x for x in pd.read_html(io.StringIO(html)) if "Symbol" in x.columns][0]
    return sorted(set(s.replace(".", "-") for s in t["Symbol"]))


def load(sym):
    d = json.loads(http(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5y&interval=1d"))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    rows = [(t, o, h, l, c, v) for t, o, h, l, c, v in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"])
            if None not in (o, h, l, c, v)]
    # Alleen bevestigde daily closes (zoals barstate.isconfirmed in Pine): laat de bar van een
    # handelsdag die nog loopt weg.
    meta = d.get("meta", {})
    per = meta.get("currentTradingPeriod", {}).get("regular", {})
    if rows and per and meta.get("regularMarketTime", 0) < per.get("end", 0) and rows[-1][0] >= per.get("start", 0):
        rows = rows[:-1]
    dates = [datetime.datetime.fromtimestamp(r[0], datetime.UTC).date() for r in rows]
    return dates, [[r[k] for r in rows] for k in range(1, 6)]


def scan(sym, use_filter):
    try:
        dates, (O, H, L, C, V) = load(sym)
    except Exception as e:
        return sym, None, str(e), []
    sps.QF["on"] = use_filter
    ev, *_ = sps.run(dates, O, H, L, C, V)
    out = []
    for p in ev:
        b = p.brkIdx
        hi = max(H[b + 1:]) if b + 1 < len(H) else None
        out.append(dict(sym=sym, date=dates[b], pat=sps.PAT_NAMES[p.pid], entry=p.entry, stop=p.stp, target=p.tgt,
                        rr=p.rr, score=p.score, last=C[-1], lastDate=dates[-1],
                        chg=100 * (C[-1] / p.entry - 1), maxChg=(100 * (hi / p.entry - 1)) if hi else 0.0,
                        status=p.status, retested=p.retested, goal=p.goalRes, goalDays=p.goalBarsTo))
    return sym, out, None, dates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="signaaldatum (standaard: laatste handelsdag in de data)")
    ap.add_argument("--days", type=int, default=20, help="open signalen van de laatste N handelsdagen meenemen")
    ap.add_argument("--no-filter", action="store_true")
    a = ap.parse_args()
    syms = universe()
    use_filter = not a.no_filter
    with ThreadPoolExecutor(6) as ex:
        # QF is a module global; run filter/no-filter in separate passes, sequential per pass
        res = list(ex.map(lambda s: scan(s, use_filter), syms))
    errs = [(s, e) for s, o, e, d in res if e]
    sigs = [x for s, o, e, d in res if o for x in o]
    alld = max((d for s, o, e, d in res), key=len)
    last = alld[-1]
    day = datetime.date.fromisoformat(a.date) if a.date else last
    recent_cut = alld[-a.days] if len(alld) >= a.days else alld[0]
    new = sorted([x for x in sigs if x["date"] == day], key=lambda x: -x["score"])
    openr = sorted([x for x in sigs if recent_cut <= x["date"] < day], key=lambda x: x["date"], reverse=True)

    def goal(x):
        return {1: f"+10% direct ✓ ({x['goalDays']} d)", 2: f"+10% na retest ✓ ({x['goalDays']} d)", 3: "+10% niet gehaald"}.get(
            x["goal"], "loopt · retest gehad" if x["retested"] else "loopt · nog geen retest")

    st = {0: "vorming", 1: "open", 2: "target ✓", 3: "stop ✗", 5: "verlopen"}
    L = [f"# Swing Pattern Scanner – S&P 500 – {day}", "",
         f"Filter: {'backtest-kwaliteitsfilter AAN' if use_filter else 'UIT'} · alleen bullish · breakout op daily close · {len(syms)} aandelen gescand", ""]
    L.append(f"## Nieuwe breakouts op {day}: {len(new)}")
    if new:
        L.append("| Aandeel | Patroon | Breakout-close | Stop | Target | R:R | Score |")
        L.append("|---|---|---|---|---|---|---|")
        for x in new:
            L.append(f"| **{x['sym']}** | {x['pat']} | {x['entry']:.2f} | {x['stop']:.2f} ({100*(x['stop']/x['entry']-1):.1f}%) | "
                     f"{x['target']:.2f} (+{100*(x['target']/x['entry']-1):.1f}%) | {x['rr']:.1f} | {x['score']:.0f} |")
    else:
        L.append("Geen nieuwe signalen vandaag.")
    L += ["", f"## Lopende signalen (sinds {recent_cut})"]
    if openr:
        L.append("| Aandeel | Datum | Patroon | Instap | Nu | Stand | Max. | Status | +10% |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for x in openr:
            L.append(f"| {x['sym']} | {x['date']} | {x['pat']} | {x['entry']:.2f} | {x['last']:.2f} | {x['chg']:+.1f}% | "
                     f"{x['maxChg']:+.1f}% | {st.get(x['status'], '?')} | {goal(x)} |")
    else:
        L.append("Geen.")
    if errs:
        L += ["", f"Niet geladen ({len(errs)}): " + ", ".join(s for s, _ in errs[:30])]
    txt = "\n".join(L)
    os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
    open(os.path.join(HERE, "output", f"scan_{day}.md"), "w").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
