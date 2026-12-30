# RestroPilot

**A multi-tenant restaurant management, visual floor-plan operations, reservation, and online ordering platform.**

RestroPilot is a full-stack modular monolith built with **FastAPI**, **async SQLAlchemy 2.0**, **PostgreSQL**, **React 19**, **TypeScript**, and **Tailwind CSS v4**. It supports multiple restaurant businesses (*tenants*), brands, and branches on a single platform with database-enforced tenant isolation, real-time Kitchen Display System (KDS) updates over WebSockets, an interactive Floor Plan Designer, concurrency-safe reservations and inventory, account-free QR table ordering, and test-mode Razorpay payments.

> **Portfolio Status**: Phases 1–9 and six end-to-end QA stages (Customer, Kitchen/Waiter, Cashier/POS, Owner/Manager, Platform Admin, and Cross-Role Integration) are complete and verified locally. See [Deployment Status & Known Limitations](#deployment-status--known-limitations) for what is production-ready versus deferred.

---

## Table of Contents

- [Key Capabilities](#key-capabilities)
- [Features by User Role](#features-by-user-role)
- [Technology Stack](#technology-stack)
- [High-Level Architecture](#high-level-architecture)
- [Multi-Tenant Architecture](#multi-tenant-architecture)
- [Screenshots & Visual Showcase](#screenshots--visual-showcase)
- [Local Setup](#local-setup)
- [Environment Configuration](#environment-configuration)
- [Database Migrations](#database-migrations)
- [Demo Environment](#demo-environment)
- [Testing & Verification](#testing--verification)
- [Deployment Status & Known Limitations](#deployment-status--known-limitations)
- [Future Improvements](#future-improvements)
- [Documentation Index](#documentation-index)

---

## Key Capabilities

- **Customer-First Marketplace**: Public restaurant discovery with search, cuisine/order-type filters, branch switching, menu browsing, required/optional item customizations, persistent cart, and checkout (dine-in, takeaway, delivery).
- **Account-Free Guest QR Table Ordering**: Cryptographically random, revocable QR table tokens open a verified dining session where guests can place multiple dine-in orders without registering an account.
- **Database-Enforced Multi-Tenancy**: `Tenant → Brand → Branch` hierarchy backed by PostgreSQL composite foreign keys and JWT-derived authorization context.
- **Shared Menus & Non-Destructive Branch Overrides**: Brand-level menu templates, categories, variant groups, and add-on groups inherited by branches without overwriting branch-specific prices or availability.
- **Visual Floor Plan Designer & Live Operations**: Interactive layout editor for floors, dining sections, tables (shapes, capacities, rotation), walls, doors, and facilities with draft/preview/publish versioning and a read-only Live Operations view.
- **Real-Time Order Lifecycle & KDS**: Validated backend state machine with order status history, role-specific operations, and branch-scoped WebSocket updates with REST recovery on reconnect.
- **Concurrency-Safe Inventory & Reservations**: PostgreSQL row-level locking (`SELECT ... FOR UPDATE`) prevents overselling and double-booking; cancelled, rejected, or expired orders restore stock exactly once.
- **Payments & Analytics**: Pay at Counter, Cash on Delivery, and Razorpay (mock/test mode) with HMAC-SHA256 webhook signature verification, idempotent processing, automated unpaid-order expiry, SQL-aggregated revenue analytics, and CSV exports.
- **Refined UI & Motion**: White and deep navy (`#1E3A8A`) design system with responsive desktop/mobile layouts, code-split routes, and Framer Motion spring interactions.

---

## Features by User Role

| Role | Capabilities |
| --- | --- |
| **Customer** *(Global Account)* | Browse marketplace without signing in, customize dishes, manage persistent cart, authenticate at checkout, pay via Counter/COD/Razorpay test mode, track live order progress, cancel eligible orders, book/manage reservations, and view order history. |
| **Guest QR Diner** *(Anonymous Session)* | Scan a branch table QR code (`/dine/:token`), verify active table session without login, browse the branch menu, and submit one or more dine-in orders bound to that table session. |
| **Kitchen Staff** | Dedicated **Kitchen Display System (KDS)** with `Incoming`, `Preparing`, and `Ready` columns, elapsed timers, delayed-order alerts, item customizations/notes, real-time WebSocket updates, and strict restriction to kitchen transitions. |
| **Waiter** | Read-only **Live Floor Operations** view displaying available, occupied, reserved, awaiting-service, awaiting-payment, cleaning, and unavailable tables; manage dine-in service actions and mark reservations seated. |
| **Cashier** | **POS Terminal** for creating walk-in/counter orders with backend-calculated pricing, billing inspection, manual payment confirmation (`pay_at_counter` / `cash_on_delivery`), payment-status visibility, and prevention of unauthorized overrides on online orders. |
| **Branch Manager** | Manage branch orders, menu overrides (price & availability), reservations, QR codes/sessions, branch inventory adjustments, low-stock alerts, branch analytics, and permitted staff operations. |
| **Restaurant Owner** | Full brand and branch configuration, shared menus (categories, items, variants, add-ons), **Floor Plan Designer** with version history & restore, staff invitations, multi-branch consolidated analytics, and CSV exports. |
| **Platform Admin** *(Global Role)* | Review pending restaurant onboarding applications (approve/reject with reason), oversee all tenants and branches, suspend/restore restaurants (preserving data), and monitor platform-wide aggregated analytics. |

---

## Technology Stack

### Backend
- **Framework**: Python 3.12+ (Docker runtime: `3.13-slim`), **FastAPI**, **Uvicorn**
- **Data & Migrations**: **PostgreSQL 16+**, **SQLAlchemy 2.0** (async via `asyncpg`), **Alembic** (9 sequential migrations)
- **Auth & Security**: **PyJWT** (HS256 access/refresh rotation), **bcrypt**, SHA-256 token hashing, Pydantic Settings
- **Integrations & Quality**: **httpx** (Razorpay test-mode client), **pytest**, **Ruff** (lint + format)

### Frontend
- **Core**: **React 19**, **TypeScript 5.7**, **Vite 6**
- **Styling & Motion**: **Tailwind CSS v4**, **Framer Motion 15**, **Lucide React**
- **Delivery**: Route-level lazy loading, Nginx SPA container, responsive mobile-first layouts

### Infrastructure & Tooling
- **Containers**: **Docker** (multi-stage backend & frontend production images), **Docker Compose** (dev & prod)
- **CI/CD**: **GitHub Actions** ([.github/workflows/ci.yml](.github/workflows/ci.yml)) running Alembic checks, pytest, Ruff, TypeScript typecheck, production build, and Docker image builds
- **Cloud Blueprint**: Prepared AWS ECS Fargate + ALB + RDS PostgreSQL + S3/CloudFront architecture ([docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md))

---

## High-Level Architecture

RestroPilot is structured as a **modular monolith** to preserve strong transactional consistency across orders, inventory, payments, and floor operations without premature microservice complexity.

```mermaid
flowchart LR
    Customer["Customer / Guest QR"] -->|HTTPS / REST + WS| Proxy["Vite Dev Proxy / Nginx / ALB"]
    Staff["Staff & Owner Workspace"] -->|HTTPS / REST + WS| Proxy
    Admin["Platform Admin Console"] -->|HTTPS / REST| Proxy

    Proxy --> API["FastAPI Modular Monolith"]
    API --> DB[("PostgreSQL 16+ (ACID + Row Locks)")]
    API --> Broker["In-Process WebSocket Broker"]
    API --> Scheduler["Unpaid Order Expiry Task"]
    API --> Razorpay["Razorpay API (Mock / Test Mode)"]
    Broker -.->|Branch / Order Events| Staff
    Broker -.->|Order Status Updates| Customer
```

### Repository Structure

```text
RestroPilot/
├── backend/
│   ├── alembic/versions/       # 9 sequential migrations (0001..0009)
│   ├── app/
│   │   ├── core/               # Config, async DB, security, rate limiting, WS broker, middleware
│   │   ├── demo/               # Deterministic Kozhikode multi-restaurant seed & demo API
│   │   ├── modules/            # Feature modules: analytics, auth, floor_plans, health,
│   │   │                       #   identity, inventory, menus, onboarding, orders,
│   │   │                       #   payments, qr_ordering, reservations, staff, tenants
│   │   ├── cli.py              # Admin creation, demo seed/reset, manual order expiry
│   │   └── main.py             # FastAPI app factory, lifespan scheduler, router registration
│   ├── tests/                  # Integration & regression test suite (32 tests)
│   ├── Dockerfile              # Multi-stage non-root production image (--workers 1)
│   └── requirements.txt
├── frontend/
│   ├── public/images/          # Local menu & brand assets
│   ├── src/
│   │   ├── components/         # Shared UI primitives, MotionPrimitives, WorkspaceShell
│   │   ├── features/           # analytics, auth, demo, floorPlan, inventory, marketplace,
│   │   │                       #   menus, onboarding, operations, payments, qrOrdering,
│   │   │                       #   reservations, restaurants, staff, system
│   │   ├── lib/                # API client, token refresh, WebSocket helper, utilities
│   │   └── App.tsx             # Lazy-loaded routes & role-aware guards
│   ├── Dockerfile.prod         # Multi-stage Nginx SPA production image
│   └── nginx.conf
├── deploy/aws/                 # Prepared ECS Fargate task definition blueprint
├── docs/                       # Specs, architecture, schema, ADRs, deployment, QA guides
├── scripts/                    # Local macOS/Linux start/stop helpers
├── .github/workflows/ci.yml    # Automated CI workflow
├── docker-compose.yml          # Local development stack
└── docker-compose.prod.yml     # Production-style local compose stack
```

For full sequence diagrams and subsystem internals, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md).

---

## Multi-Tenant Architecture

RestroPilot enforces tenant and branch isolation across three independent layers:

1. **Identity Separation**: Platform Admins (`is_platform_admin`), global Customers, and restaurant employees (`restaurant_memberships` scoped to `tenant_id` and optional `branch_id`) are modeled distinctly so privileges never bleed across boundaries.
2. **Backend-Derived Scope**: Every protected endpoint derives `tenant_id` and `branch_id` from the authenticated user's verified JWT and active database memberships—client-supplied tenant IDs are never trusted as authorization proof.
3. **Database-Level Composite Foreign Keys**: Parent tables (`brands`, `branches`, `menu_items`, `dining_tables`, etc.) expose `(id, tenant_id)` (and `(id, tenant_id, branch_id)` where branch-scoped) unique keys. Child tables reference these composite keys so cross-tenant rows are physically impossible even in the event of an application bug.

---

## Screenshots & Visual Showcase

Real screenshots captured directly from the running application using the seeded synthetic Kozhikode demo dataset. Full-resolution copies, mobile captures, and ready-to-use portfolio metadata live in [`portfolio-assets/restropilot/`](portfolio-assets/restropilot/) — see [IMAGE_INDEX.md](portfolio-assets/restropilot/IMAGE_INDEX.md) and [PROJECT_DETAILS.md](portfolio-assets/restropilot/PROJECT_DETAILS.md).

### Customer Marketplace & Guest QR Ordering

| Customer Marketplace | Menu & Item Customization | Account-Free Guest QR (`T1`) |
| :---: | :---: | :---: |
| ![RestroPilot Customer Marketplace](portfolio-assets/restropilot/screenshots/01-customer-marketplace.png) | ![Restaurant Menu & Item Customization Modal](portfolio-assets/restropilot/screenshots/02-restaurant-menu-customization.png) | ![Account-Free Guest QR Table Ordering](portfolio-assets/restropilot/screenshots/03-guest-qr-ordering.png) |

### Owner Workspace, Floor Plans & Live Operations

| Owner Overview Dashboard | Visual Floor Plan Designer | Live Floor Operations |
| :---: | :---: | :---: |
| ![Owner Overview Dashboard & Analytics](portfolio-assets/restropilot/screenshots/04-owner-dashboard-analytics.png) | ![Visual Floor Plan Designer](portfolio-assets/restropilot/screenshots/05-floor-plan-designer.png) | ![Live Floor Operations Map](portfolio-assets/restropilot/screenshots/06-live-floor-operations.png) |

### Kitchen Display, Cashier POS & Platform Admin

| Kitchen Display System (KDS) | Cashier POS Terminal | Platform Admin Console |
| :---: | :---: | :---: |
| ![Kitchen Display System (KDS)](portfolio-assets/restropilot/screenshots/07-kitchen-display-system.png) | ![Cashier POS Terminal & Ticket](portfolio-assets/restropilot/screenshots/08-cashier-pos-billing.png) | ![Platform Admin Analytics Console](portfolio-assets/restropilot/screenshots/09-platform-admin-console.png) |

### Responsive Mobile Views (`390×844` viewport)

| Marketplace | Guest QR Ordering | Live Order Tracking | Owner Dashboard |
| :---: | :---: | :---: | :---: |
| <img src="portfolio-assets/restropilot/mobile/01-mobile-marketplace.png" alt="Mobile Marketplace" width="180" /> | <img src="portfolio-assets/restropilot/mobile/02-mobile-guest-qr-ordering.png" alt="Mobile Guest QR Ordering" width="180" /> | <img src="portfolio-assets/restropilot/mobile/03-mobile-customer-order-tracking.png" alt="Mobile Order Tracking" width="180" /> | <img src="portfolio-assets/restropilot/mobile/04-mobile-owner-dashboard.png" alt="Mobile Owner Dashboard" width="180" /> |

---

## Local Setup

### Prerequisites

- **Option A (Recommended for quick start)**: Docker Engine + Docker Compose v2
- **Option B (Native development)**: Python 3.12+, Node.js 20+, and PostgreSQL 16+

### Option A: Docker Compose (Development)

```bash
# 1. Copy environment template and review local values
cp .env.example .env

# 2. Build and start PostgreSQL, FastAPI backend, and Vite frontend
docker compose up --build

# 3. In another terminal, apply database migrations
docker compose exec backend alembic upgrade head
```

Access the application:
- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000` (Swagger UI: `http://localhost:8000/docs`)

### Option B: Native Local Setup

```bash
# 1. Prepare environment file
cp .env.example .env

# 2. Backend setup
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest ruff
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend setup (in a separate terminal)
cd frontend
npm ci
npm run dev
```

*(If port `8000` or `5432` is already used by another local project, update `BACKEND_PORT`, `DATABASE_URL`, and `VITE_API_PROXY_TARGET` in `.env`—for example, RestroPilot's included helper scripts [scripts/start-local.sh](scripts/start-local.sh) and [scripts/stop-local.sh](scripts/stop-local.sh) support an isolated local setup.)*

---

## Environment Configuration

Copy [.env.example](.env.example) to `.env` for local development (or [.env.production.example](.env.production.example) as a production reference). Never commit `.env` files.

| Variable | Default / Example | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | `development`, `staging`, `production`, or `test`. Enables strict fail-fast startup checks in production. |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async SQLAlchemy connection string for PostgreSQL. |
| `JWT_SECRET_KEY` | *(generate 32+ bytes)* | HS256 signing secret (`openssl rand -hex 32`). Rejected in production if left at default or too short. |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed browser origins. |
| `DEMO_MODE` | `false` | Enables synthetic demo endpoints and Quick Demo Sign-In UI. Keep `false` in real production. |
| `RAZORPAY_MODE` | `mock` | `mock` for deterministic local payments/tests, or `live_test` with `rzp_test_*` keys. |
| `ENABLE_BACKGROUND_SCHEDULER` | `true` | Runs the periodic unpaid online order expiry sweep inside the backend lifespan. |
| `TRUST_PROXY_HEADERS` | `false` | Set `true` behind Nginx/ALB so rate limiting reads client IP safely. |
| `VITE_API_BASE_URL` | `/api/v1` | API base path consumed by the React SPA. |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Backend target used by the Vite dev proxy. |

---

## Database Migrations

Migrations are managed exclusively through Alembic in `backend/alembic/versions/` (`0001` through `0009`).

```bash
cd backend

# Apply all pending migrations
alembic upgrade head

# Check current applied revision
alembic current

# Create a global Platform Admin account interactively
python -m app.cli create-platform-admin \
  --email "admin@example.com" \
  --password "<strong-password>" \
  --full-name "Platform Admin"
```

---

## Demo Environment

When `DEMO_MODE=true` in an isolated local or portfolio demo environment, RestroPilot includes a deterministic, repeatable Kozhikode-inspired showcase dataset:

- **6 restaurant brands** & **12 branches** (Malabar, traditional Kerala, Arabian grills, multi-cuisine family, specialty cafe, and Asian comfort concepts)
- **132 menu items** with local dish photography, categories, variants, add-ons, and branch overrides
- **15 floors**, **42 dining sections**, **191 tables**, and **191 active QR table codes**
- **36 reservations**, **120+ historical and active orders**, **72 tracked inventory items**, and **1 pending onboarding application** for Platform Admin review

### Seeding & Resetting Demo Data

```bash
cd backend
export DEMO_MODE=true

# Idempotent seed (safe to run multiple times)
python -m app.cli seed-demo

# Full reset back to clean initial demo state (blocked in production)
python -m app.cli reset-demo
```

### Signing In as Demo Roles

Open `/login` with `DEMO_MODE=true` and use the built-in **Quick Demo Sign-In** selector to switch between synthetic accounts (`@demo.restropilot.app`):

- Platform Admin, Restaurant Owner, Branch Manager, Kitchen Staff, Waiter, Cashier, and Customer

For security hygiene, demo passwords are not hardcoded in this public README; review `backend/app/demo/seed.py` or your local [docs/MANUAL_QA_GUIDE.md](docs/MANUAL_QA_GUIDE.md) when running the environment locally. All demo records and accounts are 100% synthetic.

> **Safety**: Never enable `DEMO_MODE=true` or run `reset-demo` against a real customer database. `reset-demo` is programmatically blocked when `APP_ENV=production`.

---

## Testing & Verification

### Backend Checks

```bash
cd backend

# Lint and formatting
.venv/bin/ruff check .
.venv/bin/ruff format --check .

# Automated integration & regression tests (requires PostgreSQL)
DATABASE_URL="postgresql+asyncpg://restropilot:<password>@localhost:5432/restropilot_test" \
  .venv/bin/pytest -q

# Verify migration reversibility on a test database
alembic upgrade head && alembic downgrade -1 && alembic upgrade head
```

### Frontend Checks

```bash
cd frontend

# TypeScript strict typecheck
npm run typecheck

# Production bundle build
npm run build
```

### Latest Verified Baseline

- **Backend pytest suite**: `32/32` passed
- **Alembic migration cycle**: `0009 → 0008 → 0009` passed
- **Ruff check**: Clean across `116` Python files
- **Frontend**: `tsc -b --noEmit && vite build` passed (`2791` modules)
- **End-to-end manual/browser QA**: All 6 role stages verified on desktop (`1440×900`) and mobile (`390×844`)

---

## Deployment Status & Known Limitations

| Area | Current Status |
| --- | --- |
| **Local Development & QA** | Fully working and verified across 6 QA stages. |
| **GitHub Actions CI** | Configured in [.github/workflows/ci.yml](.github/workflows/ci.yml) (Postgres service, Alembic, pytest, Ruff, frontend build, Docker build). |
| **Production Dockerfiles** | Multi-stage images prepared ([backend/Dockerfile](backend/Dockerfile), [frontend/Dockerfile.prod](frontend/Dockerfile.prod), [docker-compose.prod.yml](docker-compose.prod.yml)); local Docker daemon was unavailable during final local QA, so image builds are verified via CI only. |
| **AWS Deployment** | Blueprint prepared ([docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md), [deploy/aws/ecs-task-definition.json](deploy/aws/ecs-task-definition.json)); **no AWS infrastructure has been provisioned**. |

### Honest Architectural Limitations

- **Single-Worker WebSocket Broker & Rate Limiter**: Both run in-process to keep local/demo deployments Redis-free. [backend/Dockerfile](backend/Dockerfile) intentionally pins `--workers 1`; horizontal scaling across multiple backend tasks requires moving both to Redis pub/sub / shared storage.
- **Test/Mock Payments Only**: Razorpay integration supports `mock` and `live_test` modes with full signature verification and webhook idempotency. Live merchant payouts, automated refunds, and settlement reconciliation are not enabled.
- **Deferred Communications**: Transactional emails/SMS (verification, password reset, staff invitation delivery) are not wired to an SMTP/SMS provider yet.
- **No Automated File Upload Pipeline**: Menu/brand assets currently use local static paths or validated URLs; S3 presigned uploads are planned for production.

---

## Future Improvements

- Replace the in-process WebSocket broker and sliding-window rate limiter with **Redis** for multi-worker horizontal scaling.
- Add **Amazon S3** presigned image uploads and CloudFront resizing for brand logos and dish photography.
- Integrate **transactional email/SMS** for password reset, staff invitation delivery, and order/reservation notifications.
- Expand **payment operations** with full refund management, split bills, and automated payout reconciliation.
- Add **OpenTelemetry** tracing and Prometheus metrics dashboards alongside existing structured JSON logs.

---

## Documentation Index

| Document | Purpose |
| --- | --- |
| [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) | Product goals, user personas, and core functional scope |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Detailed system architecture, module map, RBAC, and Mermaid workflow diagrams |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Complete PostgreSQL schema, constraints, indexes, and composite FK design |
| [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md) | Engineering ADRs explaining key trade-offs and current scaling boundaries |
| [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) | Phase-by-phase build history from foundation through hardening |
| [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) | Prepared ECS Fargate + ALB + RDS + S3/CloudFront deployment blueprint |
| [docs/OPERATIONS_RUNBOOK.md](docs/OPERATIONS_RUNBOOK.md) | Demo CLI operations, PostgreSQL backups, and failure diagnostics |
| [docs/MANUAL_QA_GUIDE.md](docs/MANUAL_QA_GUIDE.md) | Local QA URLs, seeded Kozhikode brands, sample QR links, and test checklists |
