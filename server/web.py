"""WSGI factory with explicit immediate-proxy client-IP trust; no ProxyFix."""

import json
import logging
import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from flask import Flask, Response, g, request, send_from_directory
from werkzeug.exceptions import HTTPException

from server.common.db import check_ready, connect, initialize
from server.common.errors import APIError
from server.common.security import COOKIE_NAME, LOGIN_WINDOW, MAX_BODY, password_hash
from server.common.validation import strict_json
from server.config.settings import Settings, valid_origin
from server.service import APIService

logger = logging.getLogger("server.http")


def create_app(test_config=None):
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    settings = Settings.load(test_config)
    initialize(settings.db_path, seed_demo=not settings.production)
    with closing(connect(settings.db_path)) as db:
        check_ready(db, production=settings.production)
        inventory_mode = db.execute(
            "SELECT value FROM app_metadata WHERE key='inventory_mode'"
        ).fetchone()[0]
    app = Flask(__name__, static_folder=None)
    app.config.update(
        MAX_CONTENT_LENGTH=MAX_BODY,
        TRUSTED_HOSTS=list(settings.trusted_hosts),
        PROPAGATE_EXCEPTIONS=False,
    )
    # Only explicitly supported settings can alter runtime behavior; test settings
    # cannot disable the production security guards.
    runtime = SimpleNamespace(
        **{
            name: getattr(settings, name)
            for name in (
                "db_path",
                "app_origin",
                "secure_cookie",
                "session_ttl",
                "production",
                "trusted_proxy_cidrs",
            )
        },
        dummy_password=password_hash(uuid.uuid4().hex),
        inventory_mode=inventory_mode,
    )
    app.extensions["parking"] = runtime
    static_dir_env = (test_config or {}).get("STATIC_DIST_DIR") or os.environ.get(
        "STATIC_DIST_DIR", ""
    )
    static_dir = Path(static_dir_env).resolve() if static_dir_env else None
    if static_dir is not None and not (static_dir / "index.html").is_file():
        static_dir = None

    def response(status, payload):
        return Response(
            json.dumps(payload, ensure_ascii=True, allow_nan=False),
            status=status,
            content_type="application/json; charset=utf-8",
        )

    @app.before_request
    def prepare():
        # Never echo a caller-controlled request ID or log untrusted URL/headers.
        g.request_id = uuid.uuid4().hex
        if request.method not in ("GET", "POST", "PATCH"):
            raise APIError(405, "Method not allowed")
        if request.method in ("POST", "PATCH"):
            origin = request.headers.get("Origin")
            if origin is not None:
                if not valid_origin(origin):
                    raise APIError(403, "Origin not allowed")
                allowed = origin == settings.app_origin
                if not settings.production:
                    allowed = allowed or urlsplit(origin).hostname in (
                        "localhost",
                        "127.0.0.1",
                        "::1",
                    )
                if not allowed:
                    raise APIError(403, "Origin not allowed")
            elif request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site" or (
                settings.production and COOKIE_NAME in request.headers.get("Cookie", "")
            ):
                # CLI requests without ambient credentials are supported. Cookie
                # mutations always require exact Origin, even with same-origin hints.
                raise APIError(
                    403, "Origin required for cookie-authenticated mutations"
                )

    @app.after_request
    def finish(result):
        request_id = getattr(g, "request_id", None) or uuid.uuid4().hex
        if "Cache-Control" not in result.headers:
            result.headers["Cache-Control"] = "no-store"
        result.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "X-Request-ID": request_id,
            }
        )
        if result.status_code == 429:
            result.headers["Retry-After"] = str(LOGIN_WINDOW)
        method = (
            request.method
            if request.method
            in ("GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS")
            else "OTHER"
        )
        logger.info(
            json.dumps(
                {
                    "method": method,
                    "status": result.status_code,
                    "request_id": request_id,
                },
                separators=(",", ":"),
            )
        )
        return result

    @app.errorhandler(APIError)
    def api_error(exc):
        return response(exc.status, {"error": exc.message})

    @app.errorhandler(HTTPException)
    def http_error(exc):
        messages = {
            400: "Invalid request",
            404: "Route not found",
            405: "Method not allowed",
            413: "JSON body exceeds 16 KiB",
        }
        return response(
            exc.code or 500, {"error": messages.get(exc.code, "Invalid request")}
        )

    @app.errorhandler(Exception)
    def unexpected_error(exc):
        # No exception text/traceback: database errors and paths may contain PII.
        if isinstance(exc, sqlite3.DatabaseError):
            return response(503, {"error": "Database temporarily unavailable"})
        if isinstance(exc, (ValueError, UnicodeError)):
            return response(400, {"error": "Invalid request"})
        return response(500, {"error": "Internal server error"})

    @app.route(
        "/",
        defaults={"path": ""},
        methods=["GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"],
        provide_automatic_options=False,
    )
    @app.route(
        "/<path:path>",
        methods=["GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"],
        provide_automatic_options=False,
    )
    def dispatch(path):
        if (
            static_dir is not None
            and request.method == "GET"
            and request.path != "/health"
            and request.path != "/api"
            and not request.path.startswith("/api/")
        ):
            rel = path.lstrip("/")
            if rel.startswith("assets/"):
                asset = send_from_directory(static_dir, rel)
                asset.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return asset
            if rel and (static_dir / rel).is_file():
                resolved = (static_dir / rel).resolve()
                if resolved.is_relative_to(static_dir):
                    static_resp = send_from_directory(static_dir, rel)
                    static_resp.headers["Cache-Control"] = "no-cache"
                    return static_resp
            index_resp = send_from_directory(static_dir, "index.html")
            index_resp.headers["Cache-Control"] = "no-cache"
            return index_resp
        query = parse_qs(
            request.query_string.decode("utf-8"),
            keep_blank_values=True,
            max_num_fields=20,
        )
        service = APIService(
            runtime,
            request.method,
            request.path,
            query,
            request.headers,
            request.remote_addr,
        )
        data = {}
        if request.method in ("POST", "PATCH"):
            if request.mimetype != "application/json":
                raise APIError(415, "Content-Type must be application/json")
            # Gunicorn handles HTTP framing. Read at most MAX_BODY+1 even when a
            # valid WSGI server supplies a terminated stream without Content-Length.
            raw = request.stream.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise APIError(413, "JSON body exceeds 16 KiB")
            data = strict_json(raw)
        try:
            status, payload = service.execute(data)
            result = response(status, payload)
        except APIError as exc:
            result = response(exc.status, {"error": exc.message})
        if service.out_cookie:
            result.headers["Set-Cookie"] = service.out_cookie
        return result

    return app
