"""ElevenLabs text-to-speech for the plain-language explanation (English, Tamil, Hindi).
The API key stays server-side (ELEVENLABS_API_KEY env var); the browser never sees it."""
import json, os, re, urllib.request, urllib.error

def tts(text: str, language: str = "en"):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return None, "ELEVENLABS_API_KEY not set"
    voice = os.environ.get("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
    model = os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")   # supports English, Hindi, Tamil
    clean = re.sub(r"\[[^\]]+\]", "", text)            # drop citation IDs before speaking
    clean = re.sub(r"\s+", " ", clean).strip()[:1500]   # cap length to control cost
    body = {"text": clean, "model_id": model,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
        data=json.dumps(body).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read(), None
    except urllib.error.HTTPError as e:
        return None, f"ElevenLabs error {e.code}: {e.read()[:200].decode(errors='ignore')}"
    except Exception as e:
        return None, f"ElevenLabs request failed: {e}"
