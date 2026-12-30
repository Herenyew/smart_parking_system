"""Development-only stdlib transport. Production must use server.web:create_app()."""

import json
import logging
import os
import secrets
import sqlite3
import uuid
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    from .config import valid_origin
    from .service import (
        COOKIE_NAME,
        LOGIN_WINDOW,
        MAX_BODY,
        APIError,
        APIService,
        password_hash,
        strict_json,
    )
    from .storage import connect, initialize
except ImportError:
    from config import valid_origin
    from service import (
        COOKIE_NAME,
        LOGIN_WINDOW,
        MAX_BODY,
        APIError,
        APIService,
        password_hash,
        strict_json,
    )
    from storage import connect, initialize

logger = logging.getLogger(__name__)


class ParkingServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address,
        db_path,
        *,
        app_origin="",
        secure_cookie=False,
        session_ttl=604800,
    ):
        if os.environ.get("APP_ENV", "development") != "development":
            raise ValueError(
                "The stdlib server is development-only; use server.web:create_app()"
            )
        self.production = False
        self.db_path = str(db_path)
        self.app_origin = app_origin.rstrip("/")
        if self.app_origin and not valid_origin(self.app_origin):
            raise ValueError("APP_ORIGIN must be an http(s) origin without a path")
        if session_ttl <= 0:
            raise ValueError("SESSION_TTL_SECONDS must be positive")
        self.secure_cookie = secure_cookie
        self.session_ttl = session_ttl
        initialize(db_path)
        with closing(connect(db_path)) as db:
            self.inventory_mode = db.execute(
                "SELECT value FROM app_metadata WHERE key='inventory_mode'"
            ).fetchone()[0]
        # Equal-cost verification for nonexistent accounts without a password database lookup leak.
        self.dummy_password = password_hash(secrets.token_urlsafe(32))
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    out_cookie: str | None = None
    server_version = "ParkingMVP"

    @property
    def app(self) -> ParkingServer:
        assert isinstance(self.server, ParkingServer)
        return self.server

    def do_GET(self):
        self.handle_api()

    def do_POST(self):
        self.handle_api()

    def do_PATCH(self):
        self.handle_api()

    def do_PUT(self):
        self.handle_api()

    def do_DELETE(self):
        self.handle_api()

    def do_OPTIONS(self):
        self.handle_api()

    def do_HEAD(self):
        self.handle_api()

    def send_error(self, code, message=None, explain=None):
        # Also cover BaseHTTPRequestHandler's parsing/unsupported-method errors.
        self.respond(code, {"error": message or "Invalid request"})

    def respond(self, status, payload):
        body = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
        if self.out_cookie:
            self.send_header("Set-Cookie", self.out_cookie)
        if status == 429:
            self.send_header("Retry-After", str(LOGIN_WINDOW))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_api(self):
        self.request_id = uuid.uuid4().hex
        self.out_cookie = None
        try:
            if self.command not in ("GET", "POST", "PATCH"):
                raise APIError(405, "Method not allowed")
            parts = urlsplit(self.path)
            self.path_only = parts.path
            self.query = parse_qs(
                parts.query, keep_blank_values=True, max_num_fields=20
            )
            data = {}
            if self.command in ("POST", "PATCH"):
                self.check_origin()
                data = self.read_json()
            service = APIService(
                self.app,
                self.command,
                self.path_only,
                self.query,
                self.headers,
                self.client_address[0],
            )
            try:
                status, payload = service.execute(data)
            finally:
                self.out_cookie = service.out_cookie
            self.respond(status, payload)
        except APIError as exc:
            self.respond(exc.status, {"error": exc.message})
        except (ValueError, UnicodeError):
            self.respond(400, {"error": "Invalid request"})
        except sqlite3.OperationalError:
            logger.warning("database_unavailable")
            self.respond(503, {"error": "Database temporarily unavailable"})
        except Exception:
            logger.error("internal_error")
            self.respond(500, {"error": "Internal server error"})

    def check_origin(self):
        origins = self.headers.get_all("Origin", [])
        if len(origins) > 1:
            raise APIError(403, "Origin not allowed")
        if not origins:
            if self.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
                raise APIError(403, "Cross-site request not allowed")
            return  # CLI/native clients do not send Origin; browsers with foreign Origin are rejected.
        origin = origins[0]
        if not valid_origin(origin):
            raise APIError(403, "Origin not allowed")
        if origin == self.app.app_origin or urlsplit(origin).hostname in (
            "localhost",
            "127.0.0.1",
        ):
            return
        raise APIError(403, "Origin not allowed")

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "Content-Type must be application/json")
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or len(lengths) != 1:
            raise APIError(
                400,
                "A single Content-Length is required; chunked bodies are not supported",
            )
        try:
            size = int(lengths[0])
        except ValueError:
            raise APIError(400, "Invalid Content-Length") from None
        if size < 0 or size > MAX_BODY:
            raise APIError(413, "JSON body exceeds 16 KiB")
        try:
            data = strict_json(self.rfile.read(size))
        except (ValueError, UnicodeError, RecursionError):
            raise APIError(400, "Malformed JSON body") from None
        if not isinstance(data, dict):
            raise APIError(400, "JSON body must be an object")
        return data

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format, *args):
        # Do not log request paths, cookies, credentials or personal data.
        method = (
            self.command
            if self.command
            in ("GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS")
            else "OTHER"
        )
        status = str(args[1]) if len(args) > 1 else ""
        logger.info(
            json.dumps(
                {
                    "method": method,
                    "status": int(status) if status.isdigit() else 400,
                    "request_id": getattr(self, "request_id", uuid.uuid4().hex),
                }
            )
        )


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3001"))
    db_path = os.environ.get(
        "DATABASE_PATH", str(Path(__file__).resolve().parent / "data" / "parking.db")
    )
    server = ParkingServer(
        (host, port),
        db_path,
        app_origin=os.environ.get("APP_ORIGIN", ""),
        secure_cookie=os.environ.get("COOKIE_SECURE", "").lower()
        in ("1", "true", "yes"),
        session_ttl=int(os.environ.get("SESSION_TTL_SECONDS", "604800")),
    )
    logger.info(
        "Parking API at http://%s:%d (simulated inventory; no payments collected)",
        host,
        server.server_port,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
