"""Thin LLM client (Anthropic Claude or Google Gemini) using only the standard library."""
import json, os, threading, urllib.request

_lock = threading.Lock()
STATS = {"calls": 0, "failures": 0}

def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("GEMINI_API_KEY"))

def provider_name():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "Anthropic " + os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5")
    if os.environ.get("GEMINI_API_KEY"):
        return "Google " + os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    return None

def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def complete(prompt, max_tokens=900, timeout=25, json_mode=False):
    if not available():
        return None
    with _lock:
        STATS["calls"] += 1
    try:
        if os.environ.get("ANTHROPIC_API_KEY"):
            d = _post("https://api.anthropic.com/v1/messages",
                      {"model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5"), "max_tokens": max_tokens,
                       "messages": [{"role": "user", "content": prompt}]},
                      {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, timeout)
            return "".join(b.get("text", "") for b in d.get("content", []))
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        body = {"contents": [{"parts": [{"text": prompt}]}]}
        if json_mode:
            body["generationConfig"] = {"responseMimeType": "application/json"}
        d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                  f"?key={os.environ['GEMINI_API_KEY']}", body, {}, timeout)
        return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
    except Exception:
        with _lock:
            STATS["failures"] += 1
        return None
