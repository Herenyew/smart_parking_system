# Smart Parking App — System Architecture & Engineering Blueprint

> **Status:** Active Blueprint (Backend `server/` & Frontend `src/app/` refactored and verified)  
> **Architectural Reference:** Adapted from the ADIU Enterprise LMS modular frontend (`src/app/*`) and domain-module backend (`src/modules/*`, `src/common/*`) blueprint for this project's stack (**React 18 + Vite + TypeScript + Tailwind CSS v4** frontend, **Python 3 + Flask/WSGI + SQLite WAL** backend).  
> **Contract:** This document is the single source of truth for directory structure, module boundaries, shared registries, and feature workflows. Update it in the same commit whenever a new shared component, hook, service, or domain module is introduced.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    Browser["Smart Parking SPA\nReact + Vite + Tailwind (:8443)"] -->|"Same-origin /api/*\nCookie Session + Idempotency-Key"| Proxy["Reverse Proxy / Vite Dev Proxy\nCaddy (prod) / Vite (dev)"]
    Proxy --> WSGI["Backend API\nFlask + Gunicorn (prod)\nStdlib HTTP (dev only)"]
    WSGI --> Modules["Domain Modules\nauth | lots | reservations | profile | notifications | health"]
    Modules --> Common["Common Infrastructure\nerrors | validation | security | idempotency"]
    Modules --> DB[("SQLite (WAL Mode)\nusers | sessions | lots | spots | reservations | idempotency_keys")]
    Ops["Operator CLI\npython -m server.ops"] --> DB
```

---

## 2. Target Project Directory Structure

Every folder and key file has a single, explicit responsibility. Files must never be placed outside their designated directory.

```text
smart_parking_project/
├── ARCHITECTURE.md                     # Single source of truth for architecture, boundaries & shared registries
├── AGENTS.md                           # Workspace & Figma Make runtime instructions
├── PRODUCTION_CHECKLIST.md             # Pre-deployment security & operational checklist
├── index.html                          # SPA HTML entry shell
├── package.json                        # Frontend dependencies & npm scripts
├── tsconfig.json                       # TypeScript compiler config (`@/*` -> `./src/app/*`)
├── vite.config.ts                      # Standard Vite build & dev proxy configuration
├── vite.figma.config.ts                # Figma Make wrapper configuration
├── playwright.config.ts                # Playwright E2E & API test runner configuration
├── compose.yaml                        # Container orchestration (frontend + backend + Caddy)
├── Dockerfile                          # Backend production container image
├── Dockerfile.frontend                 # Frontend production container image
├── guidelines/
│   └── Guidelines.md                   # UI/UX & design system guidelines
├── public/
│   └── _redirects                      # Static hosting SPA fallback redirects
├── deploy/
│   ├── Caddyfile                       # Production reverse proxy & security headers
│   ├── .env.example                    # Environment variable template
│   ├── browser-smoke.mjs               # Post-deploy browser smoke test
│   ├── smoke_podman.py                 # Containerized stack smoke test
│   └── README.md                       # Deployment runbook
├── tests/                              # End-to-end & API contract tests (Playwright)
│   ├── parking.spec.ts                 # Full user journey E2E specs
│   ├── api.spec.ts                     # HTTP API contract & security specs
│   └── start-api.py                    # Ephemeral test backend launcher
│
├── src/                                # Frontend source root (React + TypeScript + Tailwind)
│   ├── main.tsx                        # React bootstrap, StrictMode & top-level ErrorBoundary
│   ├── vite-env.d.ts                   # Vite client type declarations
│   ├── assets/                         # Static images, logos & illustrations
│   ├── styles/                         # Global Tailwind & design-token stylesheets
│   │   ├── index.css                   # Master CSS entry point
│   │   ├── globals.css                 # Base element & utility styles
│   │   └── default_theme.css           # Brand color & theme CSS variables
│   └── app/                            # Core Smart Parking application (alias: `@/*`)
│       ├── App.tsx                     # Root router, session/config boot & shell composition
│       ├── api/                        # Typed REST API layer (HTTP transport + domain clients)
│       │   ├── client.ts               # Base `api<T>()` fetch wrapper, timeout, `ApiError`, 401 event
│       │   ├── auth.api.ts             # `/auth/login`, `/auth/register`, `/auth/logout`, `/auth/me`
│       │   ├── config.api.ts           # `/config` runtime feature-flag & inventory-mode loader
│       │   ├── lots.api.ts             # `/lots` and `/lots/:id/spots` availability queries
│       │   ├── reservations.api.ts     # `/reservations` CRUD & `cancel`/`end`/`extend` mutations
│       │   ├── profile.api.ts          # `/profile` GET/PATCH account profile updates
│       │   └── notifications.api.ts    # `/notifications` reservation activity feed
│       ├── config/                     # App-level configuration & context providers
│       │   ├── routes.ts               # Centralized route path constants (zero hardcoded route strings)
│       │   ├── navigation.ts           # Bottom navigation items & tab metadata
│       │   └── runtimeConfig.tsx       # `RuntimeConfigContext`, provider & `useRuntimeConfig()`
│       ├── constants/                  # Shared constants, limits, storage keys & static copy
│       │   ├── storageKeys.ts          # `localStorage`/`sessionStorage` key names
│       │   ├── parking.constants.ts    # Duration options, vehicle types, status labels, notices
│       │   └── api.constants.ts        # Timeouts, public endpoints, auth-expired event name
│       ├── models/                     # Domain TypeScript interfaces & DTO types (zero runtime code)
│       │   ├── user.model.ts           # `User`, `ProfileUpdatePayload`, auth payloads
│       │   ├── parking.model.ts        # `ParkingLot`, `ParkingSpot`, zone/category unions
│       │   ├── reservation.model.ts    # `Reservation`, booking/extend payloads, status unions
│       │   ├── notification.model.ts   # `NotificationItem`
│       │   └── config.model.ts         # `RuntimeConfig`
│       ├── services/                   # Framework-agnostic client business services
│       │   ├── storage.service.ts      # Privacy-safe storage wrapper with in-memory fallback
│       │   └── idempotency.service.ts  # Account-scoped booking/extend idempotency UUID lifecycle
│       ├── hooks/                      # Reusable stateful React hooks
│       │   ├── useAuth.ts              # Session boot, login/logout, 401 expiry listener
│       │   ├── useParkingLots.ts       # Fetch & filter parking lots / spot availability
│       │   ├── useReservations.ts      # Fetch reservations & idempotent booking/extend/cancel actions
│       │   └── useMobile.ts            # Responsive viewport breakpoint hook
│       ├── utils/                      # Pure, side-effect-free helper functions
│       │   ├── cn.ts                   # Tailwind class merge helper (`clsx` + `tailwind-merge`)
│       │   ├── date.utils.ts           # Consistent date/time formatting (e.g., "Jun 10" per Guidelines)
│       │   └── format.utils.ts         # Currency, duration & status badge formatting
│       ├── components/                 # Reusable UI building blocks (NO route-level data fetching)
│       │   ├── common/                 # Cross-cutting UI states & guards
│       │   │   ├── ErrorBoundary.tsx   # Top-level React error boundary fallback
│       │   │   ├── ProtectedRoute.tsx  # Auth guard redirecting unauthenticated users to `/login`
│       │   │   ├── LoadingScreen.tsx   # Full-screen boot/loading state
│       │   │   └── ErrorState.tsx      # Inline & full-page retryable error banner
│       │   ├── layout/                 # Application shell & navigation chrome
│       │   │   ├── BottomNavigation.tsx # Persistent bottom tab bar (max 4 items per Guidelines)
│       │   │   └── PageHeader.tsx      # Consistent mobile/desktop page header with back action
│       │   ├── parking/                # Domain-specific reusable parking UI widgets
│       │   │   ├── LotCard.tsx         # Parking lot summary card with availability & rate
│       │   │   ├── SpotGrid.tsx        # Interactive spot selector grid
│       │   │   └── SessionCard.tsx     # Active/past reservation card with action buttons
│       │   ├── figma/                  # Design-system asset wrappers
│       │   │   └── ImageWithFallback.tsx # Resilient image component with fallback state
│       │   └── ui/                     # Base Radix UI + Tailwind primitives (button, card, dialog, etc.)
│       └── pages/                      # Route-level views grouped by feature domain
│           ├── Auth/                   # Onboarding & authentication flows
│           │   ├── WelcomePage.tsx     # First-run onboarding screen
│           │   ├── LoginPage.tsx       # User sign-in & session-expired notice
│           │   └── RegisterPage.tsx    # Account registration (gated by `registrationEnabled`)
│           ├── Parking/                # Core parking discovery, booking & permit flows
│           │   ├── ParkingMapPage.tsx  # Lot discovery map/list & filtering
│           │   ├── ReserveParkingPage.tsx # Spot, start-time & duration booking flow
│           │   ├── ReservationConfirmationPage.tsx # Post-booking confirmation & permit link
│           │   ├── ParkingSessionsPage.tsx # Active & historical sessions (cancel/end/extend)
│           │   └── AccessPermitPage.tsx # Digital parking permit / QR pass view
│           ├── Account/                # User profile, settings & payment info
│           │   ├── ProfilePage.tsx     # Profile view/edit & logout
│           │   ├── SettingsPage.tsx    # App preferences & runtime info
│           │   └── PaymentMethodsPage.tsx # Payment status/methods view (gated by `paymentsEnabled`)
│           └── Notifications/          # Activity & reservation alerts
│               └── NotificationsPage.tsx # Chronological reservation status feed
│
└── server/                             # Backend API root (Python 3 + Flask + SQLite WAL)
    ├── __init__.py                     # Package marker
    ├── service.py                      # Transport-independent `APIService` coordinator dispatching to `modules/*`
    ├── web.py                          # Production WSGI factory (`create_app()`), Flask middleware & routing
    ├── app.py                          # Development-only stdlib HTTP server
    ├── ops.py                          # Operator CLI (DB init, user/lot provisioning, WAL backup/restore)
    ├── requirements.txt                # Pinned Python dependencies
    ├── SCHEMA.md                       # Database schema documentation
    ├── OPERATIONS.md                   # Production operations & recovery runbook
    ├── README.md                       # Backend developer overview
    ├── config/                         # Validated runtime settings
    │   └── settings.py                 # `Settings.load()`, `valid_origin()`, `local_hostname()`, proxy CIDRs
    ├── common/                         # Shared cross-cutting backend infrastructure
    │   ├── constants.py                # Centralized backend limits, cookie/window constants, domain enums & schema metadata
    │   ├── errors.py                   # `APIError` exception class & HTTP status/payload mapping
    │   ├── routing.py                  # Declarative `RouteSpec` & `route()` builder for domain modules
    │   ├── validation.py               # `text()`, `one_of()`, `email_value()`, `integer()`, `iso_timestamp()`, `strict_json()`
    │   ├── security.py                 # Password hashing, session token hashing, `client_ip()`, rate limiting
    │   ├── idempotency.py              # `Idempotency-Key` request hashing, persistence & replay
    │   └── db.py                       # SQLite WAL `connect()`, `transaction()`, `initialize()`, `check_ready()`, `check_inventory()`, seeds
    ├── modules/                        # Feature-based domain modules (`routes.py` -> `service.py` -> `repository.py`)
    │   ├── health/                     # Liveness (`/api/health`), readiness (`/api/ready`), runtime config (`/api/config`)
    │   ├── auth/                       # Registration, login, session management, logout, `/api/auth/me`
    │   ├── lots/                       # Lot listing with live occupancy & `/api/lots/:id/spots` availability
    │   ├── reservations/               # Conflict-checked booking, listing, cancel, end & idempotent extend
    │   ├── profile/                    # Authenticated user profile read & PATCH update
    │   └── notifications/              # Reservation-derived notification feed
    └── tests/                          # Backend unit & integration test suite
        ├── test_api.py                 # API business logic, auth, booking & idempotency tests
        ├── test_web.py                 # Flask WSGI transport & header security tests
        ├── test_proxy.py               # Trusted proxy & client-IP resolution tests
        ├── test_ops.py                 # Operator CLI provisioning & recovery tests
        └── test_modules.py             # Direct unit tests for shared utilities & domain modules
```

---

## 3. Architectural Layer Boundaries

Dependencies flow **strictly downward**. Upward or circular imports between layers are prohibited.

```mermaid
flowchart TD
    Pages["Pages (`src/app/pages/*`)"] --> Components["Components (`src/app/components/*`)"]
    Pages --> Hooks["Hooks (`src/app/hooks/*`)"]
    Components --> UI["UI Primitives (`src/app/components/ui/*`)"]
    Hooks --> API["API Clients (`src/app/api/*`)"]
    Hooks --> Services["Services (`src/app/services/*`)"]
    API --> Models["Models & Constants (`models/`, `constants/`, `config/`)"]
    Services --> Models
    Components --> Utils["Pure Utils (`src/app/utils/*`)"]
```

| Layer | Allowed Imports | Forbidden |
|---|---|---|
| **UI Primitives** (`components/ui/`, `components/figma/`) | `utils/`, `constants/`, Radix/Tailwind | Direct `fetch`/`api()`, router navigation, domain business logic |
| **Shared & Domain Components** (`components/common/`, `layout/`, `parking/`) | `components/ui/`, `models/`, `utils/`, `constants/`, `config/routes` | Direct `api/` calls (receive data & callbacks via props or hooks) |
| **Pages** (`pages/*`) | `components/*`, `hooks/*`, `config/*`, `constants/*`, `models/*`, `utils/*` | Raw `fetch()` calls (must go through `api/` via hooks or typed clients) |
| **Hooks** (`hooks/*`) | `api/*`, `services/*`, `config/*`, `constants/*`, `models/*`, `utils/*` | Rendering JSX (except context providers in `config/`) |
| **API Layer** (`api/*`) | `api/client.ts`, `models/*`, `constants/*` | React imports, DOM UI state, component imports |
| **Services** (`services/*`) | `constants/*`, `models/*`, other `services/*` | React hooks/components |
| **Models / Constants / Utils** (`models/`, `constants/`, `utils/`) | Other `models/`, `constants/`, pure libs | React components, `api/`, browser side effects |
| **Backend Transport** (`server/web.py`, `server/app.py`) | `server/config/`, `server/common/`, `server/modules/` | Direct SQL queries or domain rules |
| **Backend Modules** (`server/modules/*`) | `server/common/*`, `server/config/*` | Flask `request`/`Response` objects (keep modules transport-independent) |

---

## 4. Core Architectural Rules & Naming Conventions

### 4.1 Naming Conventions
- **React Components & Pages:** `PascalCase.tsx` (e.g., `ParkingMapPage.tsx`, `LotCard.tsx`).
- **Page Folder Groups:** `PascalCase/` matching domain areas (`Auth/`, `Parking/`, `Account/`, `Notifications/`).
- **Hooks:** `camelCase.ts` prefixed with `use` (e.g., `useAuth.ts`, `useReservations.ts`).
- **API Clients:** `<domain>.api.ts` (e.g., `lots.api.ts`, `reservations.api.ts`).
- **Models & Types:** `<domain>.model.ts` (e.g., `parking.model.ts`, `reservation.model.ts`).
- **Services & Utilities:** `<name>.service.ts`, `<name>.utils.ts`, `<name>.constants.ts`.
- **UI Primitives (`components/ui/`):** `kebab-case.tsx` (preserving existing Radix/shadcn naming).
- **Python Modules & Functions:** `snake_case.py`, `snake_case` functions, `PascalCase` classes, `UPPER_SNAKE_CASE` constants.

### 4.2 Non-Negotiable Engineering Rules
1. **Strict DRY / Zero Redundancy:** Check Section 5 (Shared Registry) before writing any component, hook, helper, API call, or backend validator. Extend existing abstractions instead of duplicating them.
2. **Single Responsibility:** Keep files focused and small. Extract sub-components when a page exceeds ~200 lines or mixes layout with complex form/card rendering.
3. **No Magic Strings or Numbers:** Route paths live in `config/routes.ts`, storage keys in `constants/storageKeys.ts`, API timeouts/events in `constants/api.constants.ts`, and backend limits (`MAX_BODY`, `LOGIN_WINDOW`, `COOKIE_NAME`) in `server/common/`.
4. **Origin & Session Security:** All frontend API calls MUST go through `api/client.ts` (relative `/api/*` paths only, `credentials: 'same-origin'`, `redirect: 'error'`, 15s timeout, 401 expiry broadcast).
5. **Idempotency for Mutations:** Booking creation (`POST /api/reservations`) and extension (`POST /api/reservations/:id/extend`) MUST acquire and retire intent keys via `services/idempotency.service.ts`.
6. **Transport Independence (Backend):** All business rules, validation, conflict checks, and SQL queries stay inside `server/modules/` and `server/common/`, never inside Flask route wrappers or `app.py`.
7. **Design System Compliance (`guidelines/Guidelines.md`):**
   - Prefer Flexbox/Grid layouts; avoid unnecessary `position: absolute`.
   - Bottom navigation is limited to a maximum of 4 items (never combine with a FAB).
   - Format dates consistently (e.g., `"Jun 10"` via `utils/date.utils.ts`).
   - Use one primary button per section; don't use dropdowns for 2 or fewer options.
8. **Figma Make Compatibility:** Always preserve `src/main.tsx`, `vite.figma.config.ts`, and the `@/*` -> `./src/app/*` path alias in `tsconfig.json`.

---

## 5. Registry of Shared & Reusable Assets

> **Rule:** Before creating any new utility, hook, service, API helper, or UI component, consult this registry. Update it whenever a new shared asset is added or relocated.

### 5.1 Frontend Core Infrastructure & Services (Refactored)

| Asset | Location | Responsibility |
|---|---|---|
| `api<T>()`, `ApiError`, `AUTH_EXPIRED_EVENT` | `src/app/api/client.ts` | Origin-locked `/api/*` fetch wrapper, 15s timeout, structured error parsing, 401 expiry event |
| Domain API clients (`auth`, `config`, `lots`, `reservations`, `profile`, `notifications`) | `src/app/api/*.api.ts` | Typed REST endpoint wrappers |
| Domain models (`User`, `ParkingLot`, `ParkingSpot`, `Reservation`, `NotificationItem`, `RuntimeConfig`) | `src/app/models/*.model.ts` | Core domain TypeScript interfaces & payload DTOs |
| `API_TIMEOUT_MS`, `AUTH_EXPIRED_EVENT`, `PUBLIC_API_ENDPOINTS`, `STORAGE_KEYS`, `MANAGED_ACCOUNTS_NOTICE`, `INVENTORY_DESCRIPTIONS`, `SESSION_EXPIRED_MESSAGE` | `src/app/constants/*.ts` | Centralized constants, storage keys & static notices |
| `ROUTES`, `BOTTOM_NAV_ITEMS` | `src/app/config/routes.ts`, `src/app/config/navigation.ts` | Centralized route path constants & bottom tab configuration |
| `RuntimeConfigContext`, `useRuntimeConfig`, `useInventoryDescription` | `src/app/config/runtimeConfig.tsx` | Runtime environment, inventory mode, registration/payment feature flags |
| `readStorage`, `writeStorage`, `removeStorage` | `src/app/services/storage.service.ts` | Privacy-safe `localStorage`/`sessionStorage` with in-memory fallback |
| `acquireIntent`, `setIntentAccount` | `src/app/services/idempotency.service.ts` | Account-scoped idempotency UUIDs for booking & extend mutations |
| `useAuth` | `src/app/hooks/useAuth.ts` | Session/config boot, login/logout, onboarding & 401 expiry listener |
| `ErrorBoundary`, `ProtectedRoute`, `LoadingScreen`, `ErrorState` | `src/app/components/common/*.tsx` | Top-level crash recovery, route guard, loading & retryable error UI |

### 5.2 Frontend Reusable Components & Hooks (Refactored)

| Asset | Location | Responsibility |
|---|---|---|
| `BottomNavigation` | `src/app/components/layout/BottomNavigation.tsx` | Primary 4-tab mobile navigation bar |
| `ParkingGoogleMap` | `src/app/components/parking/ParkingGoogleMap.tsx` | Privacy-gated full-color Google Map with live GPS route & turn-by-turn link |
| `useGeolocation` | `src/app/hooks/useGeolocation.ts` | Opt-in browser GPS `watchPosition` live location hook |
| `geo.utils` (`haversineDistanceMeters`, `formatDistance`, `estimateTravelTimes`, `buildGoogleMapsEmbedUrl`, `buildGoogleMapsNavigationUrl`) | `src/app/utils/geo.utils.ts` | Pure geospatial distance, ETA & Google Maps URL helpers |
| `ImageWithFallback` | `src/app/components/figma/ImageWithFallback.tsx` | Image renderer with graceful fallback |
| `cn()` utility | `src/app/utils/cn.ts` (re-exported by `components/ui/utils.ts`) | `clsx` + `tailwind-merge` class combiner |
| `useIsMobile()` hook | `src/app/hooks/useMobile.ts` (re-exported by `components/ui/use-mobile.ts`) | Mobile viewport media-query hook |
| Radix/shadcn UI Primitives (46 components) | `src/app/components/ui/*.tsx` | `accordion`, `alert`, `alert-dialog`, `aspect-ratio`, `avatar`, `badge`, `breadcrumb`, `button`, `calendar`, `card`, `carousel`, `chart`, `checkbox`, `collapsible`, `command`, `context-menu`, `dialog`, `drawer`, `dropdown-menu`, `form`, `hover-card`, `input`, `input-otp`, `label`, `menubar`, `navigation-menu`, `pagination`, `popover`, `progress`, `radio-group`, `resizable`, `scroll-area`, `select`, `separator`, `sheet`, `sidebar`, `skeleton`, `slider`, `sonner`, `switch`, `table`, `tabs`, `textarea`, `toggle`, `toggle-group`, `tooltip` |

### 5.3 Frontend Pages (Refactored)

| Page | Location | Route |
|---|---|---|
| `WelcomePage` | `src/app/pages/Auth/WelcomePage.tsx` | `/`, `/welcome` |
| `LoginPage` | `src/app/pages/Auth/LoginPage.tsx` | `/login` |
| `RegisterPage` | `src/app/pages/Auth/RegisterPage.tsx` | `/register` |
| `ParkingMapPage` | `src/app/pages/Parking/ParkingMapPage.tsx` | `/parking-map` |
| `ReserveParkingPage` | `src/app/pages/Parking/ReserveParkingPage.tsx` | `/reserve` |
| `ReservationConfirmationPage` | `src/app/pages/Parking/ReservationConfirmationPage.tsx` | `/confirmation` |
| `ParkingSessionsPage` | `src/app/pages/Parking/ParkingSessionsPage.tsx` | `/sessions` |
| `AccessPermitPage` | `src/app/pages/Parking/AccessPermitPage.tsx` | `/access-permit` |
| `ProfilePage` | `src/app/pages/Account/ProfilePage.tsx` | `/profile` |
| `SettingsPage` | `src/app/pages/Account/SettingsPage.tsx` | `/settings` |
| `PaymentMethodsPage` | `src/app/pages/Account/PaymentMethodsPage.tsx` | `/payment-methods` |
| `NotificationsPage` | `src/app/pages/Notifications/NotificationsPage.tsx` | `/notifications` |

### 5.4 Backend Shared Infrastructure & Domain Services (Refactored)

| Asset | Location | Responsibility |
|---|---|---|
| `Settings`, `valid_origin`, `local_hostname`, `boolean`, `proxy_networks` | `server/config/settings.py` | Validated env/runtime settings & proxy trust boundary |
| Domain & security constants (`USER_FIELDS`, `COOKIE_NAME`, `MAX_BODY`, `LOGIN_WINDOW`, `VALID_*`, `SCHEMA_VERSION`, `LOT_SEEDS`, `SPOT_IDS`) | `server/common/constants.py` | Single source of truth for backend limits, enums & schema metadata |
| `connect`, `transaction`, `initialize`, `check_ready`, `check_inventory`, `guard_inventory` | `server/common/db.py` | SQLite WAL lifecycle, atomic transactions, schema init, health checks & demo seeds |
| `APIError` (`to_payload()`) | `server/common/errors.py` | Typed HTTP error exception with optional `code` |
| `RouteSpec`, `route()` | `server/common/routing.py` | Declarative route metadata for domain modules |
| `text`, `one_of`, `email_value`, `integer`, `iso_timestamp`, `iso`, `strict_json` | `server/common/validation.py` | Strict input, enum & finite-JSON validators |
| `password_hash`, `password_matches`, `token_hash`, `client_ip`, `public_user`, `build_session_cookie`, `extract_session_token`, `check_rate_limit`, `check_approval` | `server/common/security.py` | Authentication crypto, session cookies, proxy-aware client IP, approval checks & rate limiting |
| `execute_idempotent` | `server/common/idempotency.py` | Atomic `Idempotency-Key` request hashing, storage & replay |
| `health` (`routes.py`, `service.py`) | `server/modules/health/` | Liveness, readiness & runtime config module |
| `auth` (`routes.py`, `service.py`, `repository.py`) | `server/modules/auth/` | Registration, login, logout & session lifecycle module |
| `lots` (`routes.py`, `service.py`, `repository.py`) | `server/modules/lots/` | Lot listing with live occupancy & spot availability module |
| `reservations` (`routes.py`, `service.py`, `repository.py`) | `server/modules/reservations/` | Booking, conflict detection, cancel/end/extend lifecycle module |
| `profile` (`routes.py`, `service.py`, `repository.py`) | `server/modules/profile/` | Authenticated profile read & allowlisted PATCH update module |
| `notifications` (`routes.py`, `service.py`) | `server/modules/notifications/` | Reservation-derived activity notification feed (reuses `reservations` repository) |
| `APIService`, `ALL_ROUTES` | `server/service.py` | Transport-independent API coordinator dispatching via composed module routes |
| `create_app()` | `server/web.py` | Production Flask WSGI app & security headers |
| `ParkingServer` | `server/app.py` | Development-only stdlib HTTP transport |
| Operator CLI | `server/ops.py` | Provisioning, user/lot import & WAL backup/restore |

---

## 6. Checklist & Workflow for Adding New Features

Follow this workflow for every new feature or modification:

1. **Check the Registry First:** Review Section 5 of `ARCHITECTURE.md` to verify whether a UI primitive, domain widget, hook, API client, service, or backend validator already exists.
2. **Define Contracts & Types:**
   - Backend: Define request validation in `server/common/validation.py` (or module-local validator) and schema updates in `server/common/db.py` + `server/SCHEMA.md`.
   - Frontend: Add or extend TypeScript interfaces in `src/app/models/<domain>.model.ts` and constants in `src/app/constants/`.
3. **Implement Backend Domain Module:**
   - Add/extend logic in `server/modules/<domain>/` without importing Flask request/response objects.
   - Wire routes in `server/web.py` / `server/app.py` and add unit/integration tests in `server/tests/`.
4. **Implement Frontend Data & State Layer:**
   - Add typed endpoint calls in `src/app/api/<domain>.api.ts` using `api/client.ts`.
   - Wrap stateful fetching/mutations in a focused hook under `src/app/hooks/` (using `idempotency.service.ts` for any non-idempotent POST mutation).
5. **Build UI Components & Page:**
   - Compose from `src/app/components/ui/`, `common/`, `layout/`, and `parking/`.
   - Place the route-level page in the matching `src/app/pages/<Domain>/` directory and register its route constant in `src/app/config/routes.ts` and `src/app/App.tsx`.
6. **Verify Quality Gates:**
   - Run `npm run typecheck` (`tsc --noEmit`).
   - Run `npm run test:api` (Python backend unit tests).
   - Run `npm run test:e2e` (Playwright E2E & API contract tests) when UI or API contracts change.
7. **Update `ARCHITECTURE.md`:** Record any new shared component, hook, service, utility, or domain module in Section 2 and Section 5 in the same step.
