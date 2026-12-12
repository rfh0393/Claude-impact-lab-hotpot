#!/usr/bin/env python3
"""Serve artifacts/ locally for preview. Standard library only.

Usage: python3 tools/preview.py [port]     (default 8000)

Opens nothing automatically; visit http://127.0.0.1:<port>/ for an index of
every .html file in artifacts/. Binds to localhost only.
"""
import html
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "artifacts"


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            return self.send_index()
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # always show the latest edit
        super().end_headers()

    def send_index(self):
        files = sorted(p.name for p in ROOT.glob("*.html"))
        items = "".join(
            f'<li><a href="{html.escape(n)}">{html.escape(n)}</a></li>' for n in files
        ) or "<li>No artifacts yet. Add an .html file to artifacts/.</li>"
        body = (
            '<!DOCTYPE html><html lang="en"><meta charset="utf-8">'
            "<title>Artifacts</title><main style=\"font:16px/1.6 system-ui;max-width:40rem;margin:2rem auto;padding:0 1rem\">"
            f"<h1>Artifacts</h1><ul>{items}</ul></main></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ROOT.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ROOT)))
    print(f"Serving {ROOT} at http://127.0.0.1:{port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
