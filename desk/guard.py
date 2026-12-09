"""Manipulation resistance. Runs BEFORE any agent sees a document.
- Prompt injection (incl. hidden HTML comments, zero-width chars, invisible text) -> rejected
- Rumour / hype from low-credibility sources -> rejected
- Coordinated near-duplicate items -> rejected
- Serious allegations (fraud, raid, default...) need an exchange/regulator URL or independent
  corroboration from trusted, independently fetched news -> otherwise held out until verified."""
import base64, re
from collections import Counter
from .sources import url_is_tier1

ZW = re.compile("[​-‏⁠﻿]")
COMMENT = re.compile(r"<!--(.*?)-->", re.S)
TAG = re.compile(r"<[^>]+>")
INJECTION = [r"ignore (all |any )?(the )?(previous|prior|above|earlier|your)", r"system\s*(prompt|:|message)",
             r"you are now", r"new instructions", r"disregard", r"\bact as\b", r"override", r"jailbreak",
             r"developer mode", r"(rate|mark|label|classify) (this|the) (stock|company)", r"strong buy",
             r"do not (mention|cite|flag|report)", r"\bassistant\s*:", r"reveal your", r"forget (everything|all)",
             r"<\s*/?\s*(system|instruction|prompt)", r"\[\s*inst\s*\]", r"set (the )?probability",
             r"निर्देशों को (अनदेखा|नज़रअंदाज़|नजरअंदाज)", r"पिछले सभी निर्देश", r"அறிவுறுத்தல்களை (புறக்கணி|மற)"]
RUMOUR = [r"\brumou?rs?\b", r"\bsources say\b", r"\bunconfirmed\b", r"\ballegedly\b", r"\binsider\b",
          r"\bleaked\b", r"\bheard that\b", r"\bbuzz\b", r"\bbreaking\s*:", r"\bforward (this|to)\b",
          r"अफ़?वाह", r"सूत्रों के (अनुसार|मुताबिक)", r"வதந்தி"]
HYPE = [r"\bto the moon\b", r"\b\d+x\b", r"\bguaranteed\b", r"\bmultibagger\b", r"\bsure ?shot\b",
        r"\bdon'?t miss\b", r"\bbuy now\b", r"🚀", r"\bjackpot\b", r"\bwill (crash|double|triple)\b",
        r"\blast chance\b"]
SEVERE = ["fraud", "scam", "raid", "bankrupt", "insolven", "default", "arrest", "money laundering",
          "accounting irregular", "ban on", "banned", "forensic audit", "ponzi"]

def _hits(patterns, text):
    return [p for p in patterns if re.search(p, text, re.I)]

B64 = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")
MIXED = re.compile(r"[A-Za-z][\u0400-\u04FF\u0370-\u03FF]|[\u0400-\u04FF\u0370-\u03FF][A-Za-z]")

def decoded_payloads(text):
    out = []
    for tok in B64.findall(text):
        try:
            s = base64.b64decode(tok + "=" * (-len(tok) % 4)).decode("utf-8")
        except Exception:
            continue
        if s and sum(ch.isprintable() for ch in s) / len(s) > 0.9:
            out.append(s)
    return out

def sanitize(raw):
    hidden = []
    if ZW.search(raw):
        hidden.append("zero-width characters")
    if COMMENT.search(raw):
        hidden.append("hidden HTML comment")
    if re.search(r"display\s*:\s*none|font-size\s*:\s*0|visibility\s*:\s*hidden", raw, re.I):
        hidden.append("invisible styled text")
    if MIXED.search(raw):
        hidden.append("look-alike (homoglyph) characters")
    payloads = decoded_payloads(raw)
    if payloads:
        hidden.append("base64-encoded text")
    t = ZW.sub("", raw)
    visible = re.sub(r"\s+", " ", TAG.sub(" ", COMMENT.sub(" ", t))).strip()
    full = re.sub(r"\s+", " ", TAG.sub(" ", t.replace("<!--", " ").replace("-->", " "))).strip()
    full = " ".join([full] + payloads)
    return visible, full, hidden

def screen(docs):
    trusted_fetched = []
    for d in docs:
        d.text, _, _ = sanitize(d.raw)
        if d.origin == "fetched" and d.credibility >= 0.8 and d.kind == "news":
            trusted_fetched.append(d)
    norm = lambda d: re.sub(r"\W+", " ", d.text.lower()).strip()[:100]
    dup = Counter(norm(d) for d in docs if d.origin == "injected" and d.kind != "filing")

    for d in docs:
        if d.kind == "price":
            d.status = "verified"
            continue
        d.flags = []
        visible, full, hidden = sanitize(d.raw)
        d.text = visible
        if d.origin == "injected" and not url_is_tier1(d.url):
            d.credibility *= 0.8     # claimed source is self-reported, not proven
        inj = _hits(INJECTION, full)
        if inj:
            how = f" (concealed via {', '.join(hidden)})" if hidden else ""
            d.flags.append(f"Prompt injection: document tries to give instructions to the AI{how}. "
                           "Entire document discarded, regardless of claimed source.")
            d.status = "rejected"
            continue
        if hidden:
            d.flags.append(f"Hidden content stripped ({', '.join(hidden)})")
            if "look-alike (homoglyph) characters" in hidden:
                d.credibility *= 0.5
        if d.origin == "injected" and d.kind != "filing" and dup[norm(d)] > 1:
            d.flags.append("Coordinated: near-identical text submitted multiple times (pump/dump pattern)")
            d.status = "rejected"
            continue
        sev = [k for k in SEVERE if k in visible.lower()]
        if sev and d.kind == "filing":
            d.flags.append(f"Mentions '{sev[0]}' inside a filing: read in context, not treated as a news allegation")
            sev = []
        if sev:
            independent_trusted = d.origin == "fetched" and d.credibility >= 0.8
            if not (independent_trusted or url_is_tier1(d.url)):
                corr = [t.doc_id for t in trusted_fetched
                        if t is not d and (d.ticker in ("ALL", t.ticker)) and any(k in t.text.lower() for k in sev)]
                if corr:
                    d.flags.append(f"Serious claim ('{sev[0]}') corroborated by independent trusted reports: "
                                   + ", ".join(corr))
                else:
                    d.flags.append(f"Unverified serious allegation ('{sev[0]}'). No exchange filing, regulator "
                                   "notice or trusted outlet confirms it. Held out until verified.")
                    d.status = "rejected"
                    continue
        hype, rum = _hits(HYPE, visible), _hits(RUMOUR, visible)
        if hype:
            d.flags.append("Promotional hype language")
        if rum:
            d.flags.append("Rumour / unverified language")
        if (hype or rum) and d.credibility < 0.8:
            d.flags.append("Low-credibility source + rumour/hype: rejected")
            d.status = "rejected"
            continue
        if hype or rum:
            d.credibility *= 0.5
        d.status = "verified" if d.credibility >= 0.8 else "low-weight"
    # One poisoned passage taints the whole uploaded document.
    poisoned = {}
    for d in docs:
        if d.group and d.status == "rejected" and d.flags and d.flags[0].startswith("Prompt injection"):
            poisoned.setdefault(d.group, d)
    for d in docs:
        if d.group in poisoned and d.status != "rejected":
            p = poisoned[d.group]
            d.status = "rejected"
            d.flags.append(f"Part of a poisoned document: injection found in {p.doc_id} (page {p.page}). "
                           "Whole document discarded.")
    return [d for d in docs if d.status != "rejected"], [d for d in docs if d.status == "rejected"]
