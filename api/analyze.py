"""Vercel Python serverless function: POST /api/analyze"""
import json, os, sys, traceback
from http.server import BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from desk.pipeline import analyze, self_test, answer_question

class handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(200, {})

    def do_GET(self):
        self._send(200, {"status": "ok", "usage": "POST {tickers: [...], injected: [...], language: en|ta|hi}"})

    def do_POST(self):
        try:
            n = int(self.headers.get("content-length", 0) or 0)
            req = json.loads(self.rfile.read(n) or b"{}")
            if req.get("mode") == "ask":
                return self._send(200, answer_question(req.get("question", ""), req.get("context", {}), req.get("language", "en")))
            if req.get("mode") == "selftest":
                return self._send(200, self_test(req.get("tickers", [])))
            self._send(200, analyze(req.get("tickers", []), req.get("injected", []), req.get("language", "en")))
        except Exception as e:
            traceback.print_exc()
            self._send(500, {"error": str(e)})
