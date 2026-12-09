"""Risk-managed PAPER portfolio: position/sector caps, volatility-scaled sizing, cash floor, stress tests."""
from .sources import sector_of, RATE_SENSITIVE

MAX_POSITION, MAX_SECTOR, MAX_DRAWDOWN, CASH_FLOOR = 0.20, 0.35, 0.15, 0.10
CAPITAL = 1_000_000

def build(results):
    cands = [r for r in results if r.get("verdict") and r["verdict"]["p_outperform"] > 0.52]
    raw = {r["ticker"]: (r["verdict"]["p_outperform"] - 0.5) / max(r.get("metrics", {}).get("vol") or 25, 10)
           for r in cands}
    total = sum(raw.values())
    weights, notes = {}, []
    for t, w in raw.items():
        r = next(x for x in cands if x["ticker"] == t)
        cap = MAX_POSITION
        dd = r.get("metrics", {}).get("maxdd")
        if dd is not None and dd < -40:
            cap = 0.10
            notes.append(f"{t}: position capped at 10% (fell {abs(dd):.0f}% from its peak in the past year).")
        tw = w / total * (1 - CASH_FLOOR)
        if tw > cap:
            notes.append(f"{t}: trimmed from {tw*100:.0f}% to {cap*100:.0f}% (position limit).")
        weights[t] = min(tw, cap)
    sector_w = {}
    for t in sorted(weights, key=lambda x: -weights[x]):
        s = sector_of(t)
        allowed = max(0.0, MAX_SECTOR - sector_w.get(s, 0))
        if weights[t] > allowed:
            notes.append(f"{t}: trimmed to {allowed*100:.0f}% ({s} sector limit {MAX_SECTOR*100:.0f}%).")
            weights[t] = allowed
        sector_w[s] = sector_w.get(s, 0) + weights[t]
    holdings = [{"ticker": t, "sector": sector_of(t), "weight_pct": round(w * 100, 1),
                 "paper_value_inr": round(w * CAPITAL)} for t, w in weights.items() if w > 0.001]
    holdings.sort(key=lambda h: -h["weight_pct"])
    cash = round(100 - sum(h["weight_pct"] for h in holdings), 1)
    if not holdings:
        notes.append("No stock cleared the bar (probability > 52%): portfolio stays in cash.")
    return {"capital_inr": CAPITAL, "holdings": holdings, "cash_pct": cash, "notes": notes,
            "limits": {"max_position_pct": MAX_POSITION * 100, "max_sector_pct": MAX_SECTOR * 100,
                       "max_drawdown_pct": MAX_DRAWDOWN * 100, "cash_floor_pct": CASH_FLOOR * 100}}

def stress(portfolio, results):
    beta = {r["ticker"]: (r.get("metrics", {}).get("beta") or 1.0) for r in results}
    H = [(h["ticker"], h["weight_pct"] / 100, h["sector"]) for h in portfolio["holdings"]]
    scen = [
        ("Market falls 10%", sum(w * beta[t] * 0.10 for t, w, _ in H)),
        ("Market crash: falls 20%", sum(w * beta[t] * 0.20 for t, w, _ in H)),
        ("RBI hikes rates 50 bps", sum(w * (beta[t] * 0.04 + (0.08 if s in RATE_SENSITIVE else 0)) for t, w, s in H)),
        ("Largest holding falls 30%", max((w for _, w, _ in H), default=0) * 0.30),
    ]
    out = [{"scenario": n, "loss_pct": round(l * 100, 1), "within_limit": l <= MAX_DRAWDOWN} for n, l in scen]
    series = {r["ticker"]: dict(r["_series"]) for r in results if r.get("_series")}
    held = [(t, w) for t, w, _ in H if t in series]
    if held:
        common = sorted(set.intersection(*[set(series[t]) for t, _ in held]))
        if len(common) > 30:
            val, peak, mdd = 1.0, 1.0, 0.0
            for a, b in zip(common, common[1:]):
                ret = sum(w * (series[t][b] / series[t][a] - 1) for t, w in held)
                val *= 1 + ret
                peak = max(peak, val)
                mdd = min(mdd, val / peak - 1)
            out.append({"scenario": "Historical: worst drop over the past year (backtest)",
                        "loss_pct": round(abs(mdd) * 100, 1), "within_limit": abs(mdd) <= MAX_DRAWDOWN})
    return out
