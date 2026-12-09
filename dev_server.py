"""Local dev: python dev_server.py  ->  http://localhost:8000"""
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from api.analyze import handler as Analyze
from api.speak import handler as Speak

ROUTES = {"/api/analyze": Analyze, "/api/speak": Speak}

class Dev(BaseHTTPRequestHandler):
    def _route(self, method):
        h = ROUTES.get(self.path.split("?")[0])
        if h:
            self.__class__ = h          # borrow the Vercel handler's methods
            return getattr(h, method)(self)
        if method == "do_GET":
            with open(os.path.join(os.path.dirname(__file__), "index.html"), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)
    def do_GET(self): self._route("do_GET")
    def do_POST(self): self._route("do_POST")

if __name__ == "__main__":
    print("Open http://localhost:8000")
    HTTPServer(("", 8000), Dev).serve_forever()
