"""Walk-forward back-test of the price-signal agents (Bull/Bear/Quant + Judge) over the past ~year.
Every 5 trading days it makes a forecast using ONLY data available at that time, then checks whether the
stock actually beat the NIFTY 50 over the next 20 trading days. Reports the Brier score (lower is better;
always saying 50% scores 0.250) and the directional hit rate. This makes the probabilities testable."""
from .features import compute_metrics, price_document
from .agents import bull, bear, quant, judge

def backtest(ticker, series, nifty, horizon=20, step=5, window=252):
    if not series or not nifty or len(series) < 230:
        return None
    nd = dict(nifty)
    preds = []
    for i in range(210, len(series) - horizon, step):
        t_now, c_now = series[i]
        t_fut, c_fut = series[i + horizon]
        if t_now not in nd or t_fut not in nd:
            continue
        hist = series[max(0, i - window): i + 1]
        nh = [(t, c) for t, c in nifty if t <= t_now][-window:]
        doc = price_document(ticker, compute_metrics(hist, nh))
        claims = bull([doc], ticker) + bear([doc], ticker) + quant([doc], ticker)
        p = judge(ticker, claims, 1.0)["p_outperform"]
        outcome = 1 if (c_fut / c_now - 1) > (nd[t_fut] / nd[t_now] - 1) else 0
        preds.append((p, outcome))
    if len(preds) < 10:
        return None
    brier = sum((p - o) ** 2 for p, o in preds) / len(preds)
    calls = [(p, o) for p, o in preds if abs(p - 0.5) > 0.01]
    hit = sum((p > 0.5) == bool(o) for p, o in calls) / len(calls) if calls else None
    edges = [(0.0, 0.4), (0.4, 0.47), (0.47, 0.53), (0.53, 0.6), (0.6, 1.01)]
    buckets = [{"lo": lo, "hi": hi, "n": len(g), "sum_p": sum(p for p, _ in g), "sum_o": sum(o for _, o in g)}
               for lo, hi in edges for g in [[(p, o) for p, o in preds if lo <= p < hi]]]
    return {"n": len(preds), "brier": round(brier, 3), "baseline_brier": 0.25, "buckets": buckets,
            "skill_pct": round((1 - brier / 0.25) * 100, 1),
            "hit_rate_pct": round(hit * 100) if hit is not None else None,
            "horizon_days": horizon, "method": "walk-forward, no look-ahead, price signals only"}
