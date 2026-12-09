"""Multi-agent debate. Five agents with different mandates produce claims; every claim is tied to a
document ID and an exact quoted passage. A Judge weighs them into a calibrated probability."""
import math, re
from .sources import sector_of, RATE_SENSITIVE, CRUDE_SENSITIVE

POS = ["beats estimate", "beat estimate", "record", "surge", "soar", "jump", "rall", "upgrade", "raises target",
       "order win", "bags order", "wins order", "bags contract", "profit rises", "profit up", "profit jumps",
       "revenue growth", "strong", "outperform", "buyback", "dividend", "expansion", "approval", "acquire",
       "partnership", "rate cut", "margin expansion", "all-time high", "52-week high", "gains", "climbs", "upbeat"]
NEG = ["miss", "decline", "falls", "fall ", "slump", "plunge", "tumble", "downgrade", "cuts target", "loss",
       "probe", "penalty", "fine", "rate hike", "weak", "cuts guidance", "concern", "slowdown", "drops", "sell-off",
       "52-week low", "lawsuit", "resign", "fraud", "default", "raid", "ban", "slips", "sinks", "crash", "worries"]

def polarity(text):
    t = text.lower()
    return sum(k in t for k in POS) - sum(k in t for k in NEG)

def claim(agent, stance, weight, text, doc, quote):
    return {"agent": agent, "stance": stance, "weight": round(weight, 2), "text": text,
            "doc_id": doc.doc_id if doc else None, "quote": quote,
            "credibility": round(doc.credibility, 2) if doc else 1.0,
            "source": doc.source if doc else "", "url": doc.url if doc else ""}

def _price(docs):
    return next((d for d in docs if d.kind == "price"), None)

def bull(docs, ticker):
    out, p = [], _price(docs)
    if p:
        m = p.metrics
        if m.get("rel3m") is not None and m["rel3m"] > 2:
            out.append(claim("Bull", +1, min(m["rel3m"] / 8, 1.2),
                             f"Beating the NIFTY 50 by {m['rel3m']:.1f} points over 3 months.", p, p.passages["relative"]))
        if m.get("above200"):
            out.append(claim("Bull", +1, 0.5, "Trading above its 200-day average: long-term uptrend intact.",
                             p, p.passages["trend"]))
    for d in docs:
        if d.kind in ("news", "injected") and polarity(d.text) > 0:
            out.append(claim("Bull", +1, min(0.6 + 0.2 * polarity(d.text), 1.2), f"Positive development: {d.text[:150]}",
                             d, d.text[:220]))
    return out

def bear(docs, ticker):
    out, p = [], _price(docs)
    if p:
        m = p.metrics
        if m.get("rel3m") is not None and m["rel3m"] < -2:
            out.append(claim("Bear", -1, min(abs(m["rel3m"]) / 8, 1.2),
                             f"Lagging the NIFTY 50 by {abs(m['rel3m']):.1f} points over 3 months.", p, p.passages["relative"]))
        if m.get("above200") is False:
            out.append(claim("Bear", -1, 0.5, "Trading below its 200-day average: long-term trend is weak.",
                             p, p.passages["trend"]))
        if m.get("vol") and m["vol"] > 35:
            out.append(claim("Bear", -1, 0.4, f"High volatility ({m['vol']:.0f}% a year) means bigger swings.",
                             p, p.passages["risk"]))
        if m.get("maxdd") is not None and m["maxdd"] < -30:
            out.append(claim("Bear", -1, 0.4, f"Fell {abs(m['maxdd']):.0f}% from its peak in the past year.",
                             p, p.passages["risk"]))
    for d in docs:
        if d.kind in ("news", "injected") and polarity(d.text) < 0 and not _macro_events(d.text):
            out.append(claim("Bear", -1, min(0.6 + 0.2 * abs(polarity(d.text)), 1.2),
                             f"Negative development: {d.text[:150]}", d, d.text[:220]))
    return out

def quant(docs, ticker):
    out, p = [], _price(docs)
    if not p:
        return out
    m = p.metrics
    rsi = m.get("rsi")
    if rsi is not None:
        if rsi > 70:
            out.append(claim("Quant", -1, 0.5, f"Overbought (RSI {rsi:.0f}): short-term pullback risk.", p, p.passages["momentum"]))
        elif rsi < 30:
            out.append(claim("Quant", +1, 0.5, f"Oversold (RSI {rsi:.0f}): rebound potential.", p, p.passages["momentum"]))
    r1, r3 = m.get("r1m"), m.get("r3m")
    if r1 is not None and r3 is not None:
        if r1 > 0 and r3 > 0:
            out.append(claim("Quant", +1, 0.5, "Momentum is positive on both 1-month and 3-month windows.", p, p.passages["returns"]))
        elif r1 < 0 and r3 < 0:
            out.append(claim("Quant", -1, 0.5, "Momentum is negative on both 1-month and 3-month windows.", p, p.passages["returns"]))
        else:
            out.append(claim("Quant", 0, 0.0, "Mixed momentum: short and medium-term trends disagree.", p, p.passages["returns"]))
    if m.get("sma50") and m.get("sma200"):
        up = m["sma50"] > m["sma200"]
        out.append(claim("Quant", +1 if up else -1, 0.3,
                         "50-day average above 200-day (bullish structure)." if up else
                         "50-day average below 200-day (bearish structure).", p, p.passages["trend"]))
    return out

def _macro_events(text):
    t = text.lower()
    ev = []
    if re.search(r"(repo|policy|interest|benchmark) rate.{0,60}(hike|raise|increase|up by)|rate hike|hikes? (the )?(repo|rates?)|raised? (the )?(repo|rates?)", t):
        ev.append("rate_hike")
    if re.search(r"(repo|policy|interest|benchmark) rate.{0,60}(cut|reduc|lower)|rate cut|cuts? (the )?(repo|rates?)", t):
        ev.append("rate_cut")
    if re.search(r"crude.{0,40}(surge|spike|jump|soar|rise)", t):
        ev.append("crude_up")
    if re.search(r"(sensex|nifty|market).{0,30}(crash|plunge|tank)", t):
        ev.append("market_crash")
    return ev

def macro(docs, ticker):
    out, sector = [], sector_of(ticker)
    for d in docs:
        if d.kind == "price":
            continue
        for e in _macro_events(d.text):
            q = d.text[:220]
            if e == "rate_hike":
                if sector in RATE_SENSITIVE:
                    out.append(claim("Macro", -1, 1.2, f"Rate hike hurts {sector}: higher borrowing costs reduce demand and margins.", d, q))
                elif sector == "Banks":
                    out.append(claim("Macro", -1, 0.3, "Rate hike: loan margins may improve, but credit growth and market sentiment weaken.", d, q))
                else:
                    out.append(claim("Macro", -1, 0.4, "Rate hike is a market-wide headwind: equities typically re-rate lower.", d, q))
            elif e == "rate_cut":
                out.append(claim("Macro", +1, 1.0 if sector in RATE_SENSITIVE else 0.4,
                                 f"Rate cut supports {'rate-sensitive ' if sector in RATE_SENSITIVE else ''}equities.", d, q))
            elif e == "crude_up" and sector in CRUDE_SENSITIVE:
                out.append(claim("Macro", -1, 0.8, f"Rising crude raises input costs for {sector}.", d, q))
            elif e == "market_crash":
                out.append(claim("Macro", -1, 0.6, "Broad market sell-off drags most stocks.", d, q))
    return out

FIN = re.compile(r"revenue|turnover|income from operations|profit|\bpat\b|ebitda|margin|guidance|order book|order inflow|"
                 r"debt|borrowing|dividend|cash flow|\beps\b|capex|impairment|pledge|contingent liabilit|going concern|"
                 r"qualified opinion|auditor|write-?off|\bnpa\b|gross npa|attrition|market share", re.I)
UP = ["increase", "grew", "growth", "rose", "higher", "improv", "record", "expan", "strong", "reduced debt", "debt-free",
      "declared dividend", "recommended dividend", "robust"]
DOWN = ["decline", "decrease", "fell", "lower", "impairment", "write-off", "write off", "pledge", "contingent liabilit",
        "going concern", "qualified opinion", "resign", "net loss", "loss of", "stress", "default", "delay", "weak"]

def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]

def filing(docs, ticker):
    """Filing analyst: reads uploaded reports/filings passage by passage and extracts the financial
    disclosures that matter, quoting the exact sentence and page."""
    out, per_group = [], {}
    for d in docs:
        if d.kind != "filing":
            continue
        for s in _sentences(d.text):
            if not (30 <= len(s) <= 400) or not FIN.search(s) or not re.search(r"\d", s):
                continue
            t = s.lower()
            pol = sum(k in t for k in UP) - sum(k in t for k in DOWN)
            g = d.group or d.doc_id
            if pol == 0 or per_group.get(g, 0) >= 6:
                continue
            per_group[g] = per_group.get(g, 0) + 1
            out.append(claim("Filing", 1 if pol > 0 else -1, 0.8,
                             f"{'Positive' if pol > 0 else 'Negative'} disclosure (page {d.page}): {s[:170]}", d, s))
    return out

def skeptic(docs, claims, track=None):
    """Audits evidence quality and the model's own track record; returns a shrink factor plus notes."""
    news = [d for d in docs if d.kind != "price"]
    trusted = [d for d in news if d.credibility >= 0.8]
    bulls = sum(1 for c in claims if c["stance"] > 0)
    bears = sum(1 for c in claims if c["stance"] < 0)
    notes, factor = [], 1.0
    if len(trusted) < 2:
        factor *= 0.7
        notes.append(f"Only {len(trusted)} trusted news source(s): confidence reduced.")
    if bulls and bears and min(bulls, bears) / max(bulls, bears) > 0.6:
        factor *= 0.85
        notes.append("Bull and bear evidence are closely balanced: forecast kept near 50%.")
    if not _price(docs):
        factor *= 0.6
        notes.append("No price history available: forecast relies on news only.")
    if track and track.get("n", 0) >= 20:
        if track["brier"] > 0.25:
            factor *= 0.8
            notes.append(f"Back-test: price signals had no edge on this stock (Brier {track['brier']:.3f} vs 0.250 "
                         f"for a coin flip over {track['n']} past forecasts): confidence reduced.")
        else:
            notes.append(f"Back-test: price signals beat a coin flip on this stock (Brier {track['brier']:.3f} vs 0.250, "
                         f"hit rate {track['hit_rate_pct']}% over {track['n']} past forecasts).")
    if not notes:
        notes.append(f"Evidence base: {len(trusted)} trusted sources plus price data. No major gaps found.")
    return factor, [claim("Skeptic", 0, 0.0, n, None, "") for n in notes]

def judge(ticker, claims, factor):
    directional = [c for c in claims if c["stance"]]
    score = sum(c["stance"] * c["weight"] * c["credibility"] for c in directional)
    evidence = sum(c["weight"] * c["credibility"] for c in directional)
    p = 1 / (1 + math.exp(-0.45 * score))
    conf = min(evidence / 3.0, 1.0) * factor
    p = 0.5 + (p - 0.5) * conf
    p = max(0.25, min(0.75, p))
    direction = "outperform" if p >= 0.5 else "underperform"
    prob = p if p >= 0.5 else 1 - p
    label = "high" if conf > 0.75 else "medium" if conf > 0.45 else "low"
    if factor < 0.85 and label == "high":
        label = "medium"   # Skeptic found gaps or a weak track record: never claim high confidence
    ranked = sorted(directional, key=lambda c: -c["weight"] * c["credibility"])
    drivers = [c for c in ranked if (c["stance"] > 0) == (p >= 0.5)][:3]
    against = [c for c in ranked if (c["stance"] > 0) != (p >= 0.5)][:1]
    change = (f"Strongest counter-argument: {against[0]['text']} [{against[0]['doc_id']}]" if against else
              "A confirmed negative exchange filing or a sharp market-wide sell-off.")
    return {"ticker": ticker, "p_outperform": round(p, 3), "direction": direction, "probability": round(prob, 3),
            "confidence": label, "horizon": "4 weeks", "benchmark": "NIFTY 50",
            "thesis": f"{prob*100:.0f}% probability that {ticker} will {direction} the NIFTY 50 over the next 4 weeks "
                      f"({label} confidence).",
            "key_drivers": [f"{c['text']} [{c['doc_id']}]" for c in drivers], "what_would_change_my_mind": change}

def verify_citations(claims, docs):
    by_id = {d.doc_id: d for d in docs}
    checked = [c for c in claims if c["doc_id"]]
    ok = [c for c in checked if c["doc_id"] in by_id and c["quote"] and c["quote"] in by_id[c["doc_id"]].text]
    return {"claims_checked": len(checked), "passed": len(ok), "all_passed": len(ok) == len(checked)}

def debate(ticker, docs, extra=None, track=None):
    claims = (bull(docs, ticker) + bear(docs, ticker) + quant(docs, ticker) + macro(docs, ticker)
              + filing(docs, ticker) + (extra or []))
    factor, notes = skeptic(docs, claims, track)
    verdict = judge(ticker, claims, factor)
    verdict["citation_check"] = verify_citations(claims, docs)
    return claims + notes, verdict
