"""Vercel Python serverless function: POST /api/speak {text, language} -> audio/mpeg (ElevenLabs)"""
import json, os, sys
from http.server import BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from desk.voice import tts

class handler(BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json(200, {"elevenlabs_configured": bool(os.environ.get("ELEVENLABS_API_KEY"))})

    def do_POST(self):
        n = int(self.headers.get("content-length", 0) or 0)
        req = json.loads(self.rfile.read(n) or b"{}")
        audio, err = tts(str(req.get("text", "")), str(req.get("language", "en")))
        if not audio:
            return self._json(501 if "not set" in (err or "") else 502, {"error": err})
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)
