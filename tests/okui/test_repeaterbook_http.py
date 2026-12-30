# KREEKET – RepeaterBook: token nesmí odejít jinam a 429 se hlásí srozumitelně
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from chirp.okui import repeaters


@pytest.fixture
def server(monkeypatch):
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("X-RB-App-Token")))
            code = int(self.path.split("/")[1].split("?")[0])
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "/200")
            if code == 429:
                self.send_header("Retry-After", "30")
            self.end_headers()
            if code == 200:
                self.wfile.write(json.dumps({"results": [
                    {"Frequency": "145.6", "Input Freq": "145.0",
                     "Callsign": "OK1SIM"}]}).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def use(code):
        monkeypatch.setattr(repeaters, "RB_ROW_URL",
                            f"http://127.0.0.1:{srv.server_port}/{code}")
        return repeaters.fetch_repeaterbook("test-token")
    yield use, seen
    srv.shutdown()
    srv.server_close()


def test_ok(server):
    use, seen = server
    res = use(200)
    assert res.ok and res.channels[0].freq == 145_600_000
    assert res.channels[0].offset == 600_000 and seen[0][1] == "test-token"


def test_redirect_is_not_followed(server):
    use, seen = server
    res = use(302)
    assert not res.ok and "302" in res.error and len(seen) == 1


def test_rate_limit(server):
    use, _seen = server
    assert "30 s" in use(429).error
