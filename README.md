# Smart Parking System

![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)
![Render](https://img.shields.io/badge/Render-Blueprint-46E3B7?logo=render&logoColor=black)

A full-stack, production-hardened **Smart Parking Reservation & Live Navigation** web application built with **React + TypeScript + Tailwind CSS** on the frontend and a modular **Python + Flask + SQLite (WAL)** API on the backend.

---

## Key Features

- **Live GPS Tracking & Google Maps Integration:** Opt-in browser GPS (`watchPosition`) calculates real-time distance and driving/walking ETAs to every parking lot, auto-sorts by nearest lot, renders live route directions on full-color Google Maps, and launches turn-by-turn navigation.
- **Real-Time Spot Availability & Interval Booking:** Half-open interval overlap checks prevent double-booking atomically inside SQLite transactions.
- **Idempotent Reservation Lifecycle:** Create, cancel, end early, and extend parking sessions with `Idempotency-Key` replay protection so retried/lost requests never duplicate bookings.
- **Hardened Authentication & Session Security:** Salted `scrypt` password hashing, SHA-256 hashed session tokens in `HttpOnly; SameSite=Lax; Secure` cookies, proxy-aware IP rate limiting, and strict `Host`/`Origin` enforcement.
- **Operator Provisioning & Recovery CLI:** `python -m server.ops` supports production schema init, validated inventory import, account approval/revocation, password reset, and WAL-safe online backups/restores.
- **Modular Layered Architecture:** Clean separation of concerns across both frontend (`pages → components → hooks → api → services → models`) and backend (`routes → service → repository`). See [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Architecture Overview

```text
├── src/app/                  # React + TypeScript + Tailwind SPA
│   ├── api/                  # Origin-locked HTTP client & typed domain APIs
│   ├── components/           # Common guards, layout chrome & parking map widgets
│   ├── config/               # Routes, navigation & runtime feature config
│   ├── constants/            # Shared constants, storage keys & notices
│   ├── hooks/                # useAuth, useGeolocation, useMobile
│   ├── models/               # Domain TypeScript interfaces
│   ├── pages/                # Auth/, Parking/, Account/, Notifications/
│   ├── services/             # Privacy-safe storage & idempotency intent lifecycle
│   └── utils/                # Geospatial distance/ETA/Maps URLs & class helpers
├── server/                   # Python + Flask + SQLite WAL Backend
│   ├── config/               # Validated settings & trusted proxy CIDRs
│   ├── common/               # Constants, errors, routing, validation, security, idempotency, DB
│   ├── modules/              # health, auth, lots, reservations, profile, notifications
│   ├── tests/                # 95 unit & integration tests (WSGI, CLI, proxy, concurrency)
│   ├── web.py                # Production Flask/Gunicorn WSGI factory
│   └── ops.py                # Operator CLI for provisioning & WAL recovery
├── tests/                    # 24 Playwright Chromium E2E & API contract tests
├── deploy/                   # Caddy reverse proxy, Render guide & smoke tests
├── Dockerfile.render         # Multi-stage single-service container for Render
└── render.yaml               # One-click Render Blueprint
```

---

## Quick Start (Local Development)

**Prerequisites:** Node.js 22+ and Python 3.12+

```bash
# 1. Install frontend & backend dependencies
npm ci
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt

# 2. Start the backend API (Terminal 1)
APP_ENV=development HOST=127.0.0.1 PORT=3001 npm run server

# 3. Start the Vite dev server (Terminal 2)
npm run dev -- --port 5173
```

Open **http://127.0.0.1:5173** — Vite proxies `/api/*` to the backend on port `3001`.

---

## Deploy on Render (One-Click Blueprint)

1. Go to [dashboard.render.com](https://dashboard.render.com) → **New +** → **Blueprint**.
2. Select this repository — Render detects [render.yaml](render.yaml) and builds [Dockerfile.render](Dockerfile.render).
3. See [deploy/RENDER.md](deploy/RENDER.md) for upgrading to persistent SQLite storage and strict operator production mode.

For self-hosted Docker Compose + Caddy HTTPS deployment, see [deploy/README.md](deploy/README.md), [server/OPERATIONS.md](server/OPERATIONS.md), and [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md).

---

## Testing & Verification

```bash
npm run typecheck   # TypeScript strict type check
npm run build       # Vite production bundle
npm run test:api    # 95 Python backend unit & integration tests
npm run test:e2e    # 24 Playwright Chromium E2E & API contract tests
```
