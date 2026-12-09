"""Price features + the citable price document."""
import math
from statistics import mean, pstdev
from .data import Document

def compute_metrics(series, nifty):
    c = [x for _, x in series]
    n = len(c)
    ret = lambda k: (c[-1] / c[-1 - k] - 1) * 100 if n > k else None
    daily = [c[i] / c[i - 1] - 1 for i in range(1, n)]
    m = {"last": c[-1], "r1m": ret(21), "r3m": ret(63),
         "vol": pstdev(daily) * math.sqrt(252) * 100 if len(daily) > 20 else None,
         "sma50": mean(c[-50:]) if n >= 50 else None, "sma200": mean(c[-200:]) if n >= 200 else None}
    m["above200"] = (c[-1] > m["sma200"]) if m["sma200"] else None
    m["rsi"] = None
    if n > 15:
        diffs = [c[i] - c[i - 1] for i in range(n - 14, n)]
        g, l = mean([max(d, 0) for d in diffs]), mean([max(-d, 0) for d in diffs])
        m["rsi"] = 100 - 100 / (1 + g / l) if l > 0 else 100.0
    peak, mdd = c[0], 0.0
    for x in c:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    m["maxdd"] = mdd * 100
    m["nifty3m"], m["rel3m"], m["beta"] = None, None, None
    if nifty:
        nc = [x for _, x in nifty]
        if len(nc) > 63 and m["r3m"] is not None:
            m["nifty3m"] = (nc[-1] / nc[-64] - 1) * 100
            m["rel3m"] = m["r3m"] - m["nifty3m"]
        nd, sd = dict(nifty), dict(series)
        ts = sorted(set(nd) & set(sd))
        pairs = [(sd[b] / sd[a] - 1, nd[b] / nd[a] - 1) for a, b in zip(ts, ts[1:])]
        if len(pairs) > 30:
            xs, ys = [p[1] for p in pairs], [p[0] for p in pairs]
            mx, my = mean(xs), mean(ys)
            var = sum((x - mx) ** 2 for x in xs)
            if var > 0:
                m["beta"] = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in m.items()}

def price_document(ticker, m):
    base = ticker.split(".")[0]
    f = lambda v, s="%": "n/a" if v is None else f"{v:+.1f}{s}"
    passages = {
        "returns": f"{ticker} last closed at ₹{m['last']:,.2f}; 1-month return {f(m['r1m'])}, 3-month return {f(m['r3m'])}.",
        "relative": f"Over 3 months the NIFTY 50 moved {f(m['nifty3m'])}, so the stock's relative performance is {f(m['rel3m'], ' pts')}.",
        "trend": (f"Price vs averages: 50-day {m['sma50'] or 'n/a'}, 200-day {m['sma200'] or 'n/a'}; "
                  f"{'above' if m['above200'] else 'below' if m['above200'] is False else 'n/a vs'} the 200-day average."),
        "momentum": f"RSI(14) is {m.get('rsi') if m.get('rsi') is not None else 'n/a'}.",
        "risk": f"Annualised volatility {m['vol'] or 'n/a'}%; worst peak-to-trough fall in 1 year {m['maxdd']}%; beta vs NIFTY {m['beta'] or 'n/a'}.",
    }
    d = Document(f"{base}-P1", ticker, "price", "fetched", "Yahoo Finance price history (NSE)",
                 f"https://finance.yahoo.com/quote/{ticker}", " ".join(passages.values()),
                 credibility=1.0, tier="market data")
    d.text, d.passages, d.metrics, d.status = d.raw, passages, m, "verified"
    return d
