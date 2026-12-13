"""Lamp QA web application: API, static files and branded report downloads."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .analysis import analyze_bytes

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
WEB_ROOT = Path(__file__).parent / "web"
ASSET_ROOT = Path(__file__).parent / "assets"
WEB_FILES = {"index.html", "app.js", "charts.js", "styles.css"}
ASSET_FILES = {p.name for p in ASSET_ROOT.glob("*") if p.suffix.lower() in {".png", ".jpg", ".svg"}}
REPORT_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "html": "text/html; charset=utf-8",
}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; "
                               "form-action 'self'; frame-ancestors 'none'",
}


def _report_filename(analysis: dict[str, object], extension: str) -> str:
    source = analysis.get("source") if isinstance(analysis.get("source"), dict) else {}
    stem = Path(str(source.get("filename") or "lamp")).stem  # type: ignore[union-attr]
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "lamp"
    return f"lamp-qa-report-{stem[:60]}.{extension}"


class LampQAHandler(BaseHTTPRequestHandler):
    server_version = "LampQA/0.1"

    def log_message(self, fmt: str, *args: object) -> None:
        # Keep routine usage quiet; HTTP errors are still returned explicitly.
        return

    def _send(self, status: int, content: bytes, content_type: str, filename: str | None = None,
              cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", cache)
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def _json(self, status: int, payload: dict[str, object]) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self._json(200, {"status": "ok", "service": "lamp-qa"})
            return
        if path == "/favicon.ico":
            path = "/assets/favicon.png"
        if path.startswith("/assets/"):
            name = path[len("/assets/"):]
            if name not in ASSET_FILES:
                self._json(404, {"error": "Not found."})
                return
            file_path, cache = ASSET_ROOT / name, "public, max-age=86400"
        else:
            name = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
            if name not in WEB_FILES:
                self._json(404, {"error": "Not found."})
                return
            file_path, cache = WEB_ROOT / name, "no-cache"
        try:
            content = file_path.read_bytes()
        except OSError as exc:
            self._json(500, {"error": f"Web application asset unavailable: {exc}"})
            return
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript"}:
            content_type += "; charset=utf-8"
        self._send(200, content, content_type, cache=cache)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        content_length = self.headers.get("Content-Length")
        try:
            length = int(content_length or "0")
        except ValueError:
            self._json(400, {"error": "Invalid Content-Length."})
            return
        if length <= 0 or length > MAX_UPLOAD_BYTES * 2:
            self._json(413 if length > MAX_UPLOAD_BYTES * 2 else 400, {"error": "Request is empty or exceeds the 50 MB request limit."})
            return
        try:
            request = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self._json(400, {"error": f"Invalid JSON request: {exc}"})
            return
        if not isinstance(request, dict):
            self._json(400, {"error": "Request body must be a JSON object."})
            return

        if path == "/api/analyze":
            try:
                filename = str(request.get("filename", "upload.csv"))
                encoded = request.get("content_base64")
                if not isinstance(encoded, str):
                    raise ValueError("File content is required.")
                content = base64.b64decode(encoded, validate=True)
                if len(content) > MAX_UPLOAD_BYTES:
                    self._json(413, {"error": "Each upload must be 25 MB or smaller."})
                    return
                result = analyze_bytes(
                    filename,
                    content,
                    metadata=request.get("metadata") if isinstance(request.get("metadata"), dict) else {},
                    settings=request.get("settings") if isinstance(request.get("settings"), dict) else None,
                )
                self._json(200, {"analysis": result})
            except (ValueError, binascii.Error) as exc:
                self._json(400, {"error": str(exc)})
            except Exception as exc:
                self._json(500, {"error": f"Analysis failed: {exc}"})
            return

        if path == "/api/report":
            analysis = request.get("analysis")
            format_name = request.get("format")
            if not isinstance(analysis, dict) or format_name not in REPORT_TYPES:
                self._json(400, {"error": "Provide an analysis result and format 'docx', 'pdf' or 'html'."})
                return
            try:
                from . import reports

                renderer = {"docx": reports.report_docx, "pdf": reports.report_pdf, "html": reports.report_html}[format_name]
                content = renderer(analysis)
            except ImportError as exc:
                self._json(500, {"error": f"Report libraries are not installed: {exc}"})
                return
            except (ValueError, KeyError, TypeError) as exc:
                self._json(400, {"error": f"Could not generate report: {exc}"})
                return
            except Exception as exc:  # noqa: BLE001 - surface unexpected renderer failures as JSON, not a dropped socket
                print(f"Report generation failed: {exc!r}", file=sys.stderr)
                self._json(500, {"error": f"Report generation failed: {exc}"})
                return
            self._send(200, content, REPORT_TYPES[format_name], _report_filename(analysis, format_name))
            return

        self._json(404, {"error": "Not found."})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MP UV lamp QA web application.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: loopback only; use 0.0.0.0 in a container)")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), LampQAHandler)
    server.daemon_threads = True
    print(f"Lamp QA available at http://{args.host}:{args.port}/ (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
