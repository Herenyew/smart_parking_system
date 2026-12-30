"""Playwright-only Flask process. Never opens the developer/operator database."""

import os
import signal
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def stop(_signum, _frame):
    # Let the context manager remove SQLite, WAL and SHM files on webServer shutdown.
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

with TemporaryDirectory(prefix="parking-e2e-") as directory:
    os.environ.update(
        APP_ENV="development",
        DATABASE_PATH=str(Path(directory) / "parking.db"),
        APP_ORIGIN="http://127.0.0.1:5179",
        COOKIE_SECURE="false",
        SESSION_TTL_SECONDS="3600",
    )
    from server.web import create_app

    create_app().run(
        host="127.0.0.1", port=3001, debug=False, threaded=True, use_reloader=False
    )
