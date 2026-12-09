"""Live data with zero third-party dependencies (fast, reliable on Vercel serverless).
Prices: Yahoo Finance chart API. News: Google News RSS (India edition) + Yahoo Finance search."""
import json, re, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from .sources import credibility

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept": "*/*"}

@dataclass
class Document:
    doc_id: str
    ticker: str            # ticker or "ALL" (market-wide)
    kind: str              # price | news | injected
    origin: str            # fetched | injected
    source: str
    url: str
    raw: str
    date: str = ""
    text: str = ""
    credibility: float = 0.35
    tier: str = ""
    status: str = "pending"   # verified | low-weight | rejected
    flags: list = field(default_factory=list)
    passages: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)

    def public(self):
        return {"id": self.doc_id, "ticker": self.ticker, "kind": self.kind, "origin": self.origin,
                "source": self.source, "url": self.url, "date": self.date, "text": self.text[:400],
                "credibility": round(self.credibility, 2), "tier": self.tier, "status": self.status,
                "flags": self.flags}

def _get(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def fetch_chart(symbol, rng="1y"):
    q = urllib.parse.quote(symbol)
    for host in ("query1", "query2"):
        try:
            d = json.loads(_get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{q}?range={rng}&interval=1d"))
            res = d["chart"]["result"][0]
            ts = res.get("timestamp") or []
            closes = res["indicators"]["quote"][0].get("close") or []
            series = [(t, c) for t, c in zip(ts, closes) if c is not None]
            meta = res.get("meta", {})
            if series:
                return {"symbol": symbol, "name": meta.get("longName") or meta.get("shortName") or symbol,
                        "series": series}
        except Exception:
            continue
    return None

def fetch_google_news(query, limit=8):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": f"{query} when:30d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    try:
        root = ET.fromstring(_get(url))
    except Exception:
        return []
    out = []
    for it in root.iter("item"):
        title = it.findtext("title", "") or ""
        src = it.find("source")
        pub = (src.text or "") if src is not None else ""
        purl = src.get("url", "") if src is not None else ""
        if pub and title.endswith(" - " + pub):
            title = title[: -(len(pub) + 3)]
        out.append({"title": title, "url": it.findtext("link", ""), "publisher": pub, "domain": purl,
                    "date": it.findtext("pubDate", "")})
        if len(out) >= limit:
            break
    return out

def fetch_yahoo_news(symbol, limit=5):
    url = "https://query1.finance.yahoo.com/v1/finance/search?" + urllib.parse.urlencode(
        {"q": symbol, "newsCount": limit, "quotesCount": 0})
    try:
        d = json.loads(_get(url))
    except Exception:
        return []
    return [{"title": n.get("title", ""), "url": n.get("link", ""), "publisher": n.get("publisher", ""),
             "domain": "", "date": str(n.get("providerPublishTime", ""))} for n in d.get("news", [])[:limit]]

def news_documents(ticker, company):
    base = ticker.split(".")[0]
    items = fetch_google_news(f'"{company}" share') + fetch_yahoo_news(ticker)
    seen, docs = set(), []
    for it in items:
        key = re.sub(r"\W+", "", it["title"].lower())[:60]
        if not it["title"] or key in seen:
            continue
        seen.add(key)
        cred, tier = credibility(it["publisher"], it["domain"])
        docs.append(Document(f"{base}-N{len(docs)+1}", ticker, "news", "fetched", it["publisher"] or "unknown",
                             it["url"], it["title"], it["date"], credibility=cred, tier=tier))
        if len(docs) >= 8:
            break
    return docs

def injected_documents(items):
    docs = []
    for i, it in enumerate(items or []):
        text = str(it.get("text", ""))[:3000]
        if not text.strip():
            continue
        src, url = str(it.get("source", "unknown"))[:120], str(it.get("url", ""))[:400]
        cred, tier = credibility(src, url)
        scope = str(it.get("ticker", "ALL")).upper() or "ALL"
        docs.append(Document(f"U{i+1}", scope, "injected", "injected", src, url, text,
                             credibility=cred, tier=tier + " (self-reported)"))
    return docs
