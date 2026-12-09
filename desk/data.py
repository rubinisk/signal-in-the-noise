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
    group: str = ""        # filing id for passages of one uploaded document
    page: int = 0

    def public(self):
        return {"id": self.doc_id, "ticker": self.ticker, "kind": self.kind, "origin": self.origin,
                "source": self.source, "url": self.url, "date": self.date, "text": self.text[:400],
                "credibility": round(self.credibility, 2), "tier": self.tier, "status": self.status,
                "flags": self.flags, "group": self.group, "page": self.page}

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

def _chunks(text, size=700):
    sents = re.split(r"(?<=[.!?;])\s+", re.sub(r"\s+", " ", text).strip())
    out, cur = [], ""
    for s in sents:
        if len(cur) + len(s) > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += s + " "
    if cur.strip():
        out.append(cur.strip())
    return [c for c in out if len(c) >= 40]

def injected_documents(items):
    """Judge/user feed items. Plain items become U1, U2…; uploaded documents (with `pages`) are split into
    page-tagged passages F1-1, F1-2… so every claim can cite the exact passage and page."""
    docs, u, f = [], 0, 0
    for it in items or []:
        src, url = str(it.get("source", "unknown"))[:120], str(it.get("url", ""))[:400]
        cred, tier = credibility(src, url)
        scope = str(it.get("ticker", "ALL")).upper().strip() or "ALL"
        pages = it.get("pages")
        if isinstance(pages, list) and pages:
            f += 1
            n = 0
            for pno, ptxt in enumerate(pages[:60], 1):
                for chunk in _chunks(str(ptxt)[:20000]):
                    n += 1
                    d = Document(f"F{f}-{n}", scope, "filing", "injected", f"{src} p.{pno}", url, chunk,
                                 credibility=cred, tier=tier + " (uploaded document)")
                    d.group, d.page = f"F{f}", pno
                    docs.append(d)
                    if n >= 200:
                        break
                if n >= 200:
                    break
            continue
        text = str(it.get("text", ""))[:3000]
        if not text.strip():
            continue
        u += 1
        docs.append(Document(f"U{u}", scope, "injected", "injected", src, url, text,
                             credibility=cred, tier=tier + " (self-reported)"))
    return docs
