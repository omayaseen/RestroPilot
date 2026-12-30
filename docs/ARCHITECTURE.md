# RestroPilot — System Architecture

This document describes the implemented architecture of RestroPilot across Phases 1–9. For table-level schema definitions, see [DATABASE_DESIGN.md](DATABASE_DESIGN.md); for rationale behind key trade-offs, see [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md); for cloud provisioning blueprints, see [AWS_DEPLOYMENT.md](AWS_DEPLOYMENT.md).

---

## 1. High-Level System Architecture

RestroPilot is a **modular monolith** backed by a single **PostgreSQL 16+** database. Domain boundaries are enforced cleanly in code (14 backend modules, 15 lazy-loaded frontend feature modules) while keeping cross-domain operations—such as placing an order while locking branch inventory and creating a payment record—inside a single ACID database transaction.

```mermaid
flowchart LR
    subgraph Clients["Browser & Mobile Clients"]
        Customer["Customer Marketplace & Tracking"]
        GuestQR["Guest QR Diner (No Account)"]
        StaffUI["Staff Workspace (KDS / Waiter / Cashier / Manager / Owner)"]
        AdminUI["Platform Admin Console"]
    end

    subgraph Edge["Routing & Static Delivery"]
        Proxy["Vite Dev Proxy / Nginx / AWS ALB"]
    end

    subgraph Backend["FastAPI Application (Single Worker)"]
        MW["Middleware (CORS, Security Headers, Request-ID, Rate Limit)"]
        Routers["REST Routers (/api/v1/*)"]
        WS["Authenticated WebSocket Endpoints (/api/v1/ws/*)"]
        Broker["In-Process Event Broker"]
        Expiry["Lifespan Unpaid-Order Expiry Loop"]
    end

    subgraph Data["Persistence & External"]
        PG[("PostgreSQL 16+ (asyncpg + SQLAlchemy 2.0)")]
        RZP["Razorpay API (mock / live_test)"]
    end

    Clients -->|REST + WS| Proxy
    Proxy --> MW
    MW --> Routers
    MW --> WS
    Routers --> PG
    Routers --> RZP
    Routers -.->|Post-Commit Publish| Broker
    Expiry --> PG
    Expiry -.->|Post-Commit Publish| Broker
    Broker -.->|Push Notifications| WS
    WS -.-> Clients
```

### Module Layout

- **Backend (`backend/app/modules/`)**:
  `analytics`, `auth`, `floor_plans`, `health`, `identity`, `inventory`, `menus`, `onboarding`, `orders`, `payments`, `qr_ordering`, `reservations`, `staff`, `tenants`
- **Backend Core (`backend/app/core/`)**:
  Configuration & production fail-fast validation (`config.py`), async SQLAlchemy engine/session (`database.py`), JWT/bcrypt/SHA-256 helpers (`security.py`), RBAC & tenant dependencies, sliding-window rate limiter, structured logging, security headers, and in-process WebSocket broker.
- **Backend Demo (`backend/app/demo/`)**:
  Deterministic multi-brand Kozhikode seeder, demo info API, and strict production guards (`APP_ENV=production` disables demo resets).
- **Frontend (`frontend/src/features/`)**:
  `analytics`, `auth`, `demo`, `floorPlan`, `inventory`, `marketplace`, `menus`, `onboarding`, `operations`, `payments`, `qrOrdering`, `reservations`, `restaurants`, `staff`, `system`

---

## 2. Frontend & Backend Communication

- **Proxying**: In development, Vite proxies `/api` (including WebSocket upgrades) to `VITE_API_PROXY_TARGET`. In production containers, [nginx.conf](../frontend/nginx.conf) serves the static SPA with history fallback.
- **REST API Client**: Centralized fetch wrapper attaches the short-lived `Authorization: Bearer <access_token>` header, propagates `X-Request-ID`, transparently refreshes expired access tokens using the rotating refresh token, and normalizes backend error envelopes.
- **WebSocket Transport**: Clients connect to scoped WebSocket channels (`/api/v1/ws/...`) using authenticated query/header tokens. Reconnection uses exponential backoff and triggers a **REST state refetch** so dropped frames never leave the UI stale.
- **Code Splitting**: Heavy workspace views (Floor Plan Designer, Analytics, KDS, Admin Console) are lazy-loaded via `React.lazy` and `Suspense` so the public marketplace loads rapidly.

---

## 3. Database Architecture & Tenant/Branch Isolation

PostgreSQL enforces the hierarchy `tenants → brands → branches` with UUID primary keys and deterministic constraint names (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`). Full table schemas and indexes live in [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

Isolation is enforced in **three layers**:

1. **Identity Separation**: Platform Admins (`users.is_platform_admin`), global Customers, and restaurant staff (`restaurant_memberships`) are distinct concepts. A global customer never receives staff privileges without an active membership row.
2. **Backend-Derived `TenantContext`**: FastAPI authorization dependencies resolve allowed `tenant_id` and `branch_id` sets strictly from the authenticated user's JWT and active PostgreSQL memberships (and tenant status `active`). Client-supplied tenant IDs in URLs or payloads are checked against this context—never trusted as authority.
3. **Composite Foreign Keys**: Tenant-owned parents expose `UNIQUE (id, tenant_id)` (and branch-owned records expose `UNIQUE (id, tenant_id, branch_id)` where required), guaranteeing at the database level that an order, table, menu item, reservation, or payment cannot reference a record from another tenant or branch.

---

## 4. Authentication & Authorization (RBAC)

- **Password Storage**: `bcrypt` with cost factor defaults and strict 72-byte UTF-8 enforcement.
- **Token Lifecycle**:
  - Short-lived HS256 JWT **access tokens** (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, default `30`).
  - Long-lived **refresh tokens** (`JWT_REFRESH_TOKEN_EXPIRE_DAYS`, default `7`) stored strictly as **SHA-256 hashes** in PostgreSQL and rotated/revoked on refresh or logout.
- **Role Permission Matrix**:

| Capability | Platform Admin | Owner | Manager | Kitchen | Waiter | Cashier | Customer | Guest QR |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Approve / suspend tenants | Yes | — | — | — | — | — | — | — |
| Platform-wide analytics | Yes | — | — | — | — | — | — | — |
| Brand & branch CRUD | — | Yes | Branch view/ops | — | — | — | — | — |
| Shared menu & floor-plan publish | — | Yes | Overrides / view | — | — | — | — | — |
| Branch inventory adjustments | — | Yes | Yes | — | — | — | — | — |
| KDS kitchen transitions | — | Yes | Yes | Yes | — | — | — | — |
| Live floor & dine-in service | — | Yes | Yes | Read-limited | Yes | View | — | — |
| POS & manual payment confirm | — | Yes | Yes | — | — | Yes | — | — |
| Reservations management | — | Yes | Yes | — | View / seat | — | Own only | — |
| Public browse & order creation | — | — | — | — | — | — | Yes | Active table only |

---

## 5. Order Lifecycle & Real-Time Updates

Orders follow a strict backend-validated transition graph with full audit entries in `order_status_history` (actor, timestamp, previous/new status, and notes):

- **Core Flow**: `placed → accepted → preparing → ready → completed`
- **Delivery Extension**: `ready → out_for_delivery → delivered`
- **Terminal / Exception States**: `rejected` (from `placed`), `cancelled` (under business rules), `expired` (unpaid online orders past `ONLINE_PAYMENT_EXPIRY_MINUTES`)
- **Immutable Snapshots**: `order_items` and `order_item_options` snapshot dish names, variants, add-ons, quantities, and `Decimal` unit/total prices at checkout time so future menu updates never alter historical orders.

```mermaid
sequenceDiagram
    participant C as Customer / Guest QR
    participant API as FastAPI Backend
    participant PG as PostgreSQL
    participant WS as In-Process WS Broker
    participant KDS as Staff KDS / Waiter

    C->>API: POST order (items, options, idempotency key)
    API->>PG: BEGIN TX — validate menu/branch, lock inventory (FOR UPDATE), insert order snapshot
    PG-->>API: COMMIT
    API-->>C: 201 Created (order_number, server totals)
    API-)WS: Publish order.created (tenant_id, branch_id)
    WS--)KDS: Real-time card arrives in Incoming

    KDS->>API: PATCH status → preparing / ready
    API->>PG: Validate role & transition, update order + append order_status_history
    PG-->>API: COMMIT
    API-)WS: Publish order.status_updated
    WS--)C: Live progress timeline updates
    WS--)KDS: Column & badge counters update
```

> **Reliability Guarantee**: Database `COMMIT` always precedes WebSocket broadcast. If a socket drops, clients recover the authoritative state via REST immediately upon reconnection.

---

## 6. Payment Processing & Webhook Verification

Order status and payment status are tracked **separately** so unpaid online orders are never prematurely treated as paid.

Supported methods:
- **`pay_at_counter`** and **`cash_on_delivery`**: Confirmed manually by authorized roles (`cashier`, `manager`, `owner`).
- **`pending_online` (Razorpay)**: Uses `RAZORPAY_MODE=mock` (default local/CI) or `live_test` (`rzp_test_*`). Secret keys never leave the backend.

```mermaid
sequenceDiagram
    participant C as Customer Browser
    participant API as FastAPI Payments Module
    participant RZP as Razorpay (Mock / Test)
    participant PG as PostgreSQL

    C->>API: Initiate online payment for order
    API->>RZP: Create Razorpay order (server-side amount)
    RZP-->>API: razorpay_order_id
    API->>PG: Persist pending payment transaction
    API-->>C: Checkout payload (public key_id + order_id)

    C->>API: Submit signature callback after checkout
    API->>API: Verify HMAC-SHA256 signature
    API->>PG: Mark payment captured (atomic, idempotent)

    RZP->>API: POST /api/v1/payments/webhooks/razorpay
    API->>API: Verify X-Razorpay-Signature against raw body
    API->>PG: Deduplicate event ID & apply idempotent update
    API-->>RZP: 200 OK
```

- **Unpaid Order Expiry**: A lightweight asyncio lifespan loop (plus CLI command `python -m app.cli expire-unpaid-orders`) sweeps stale `pending_online` orders using `SELECT ... FOR UPDATE SKIP LOCKED`, marks them `expired`, and restores reserved inventory **exactly once**.

---

## 7. Inventory Concurrency

Branch-level food-item inventory supports both marketplace and QR orders through a single code path:

1. **Row Locking**: During order creation, tracked branch inventory rows are fetched with `SELECT ... FOR UPDATE` in deterministic ID order (avoiding deadlocks) before checking and deducting quantities.
2. **Automatic Availability**: When stock reaches `0`, the item is automatically marked unavailable for that branch; replenishment allows authorized staff to restore availability.
3. **Immutable Audit Trail**: Every deduction, manual adjustment, and cancellation/rejection/expiry restoration inserts an append-only row into the stock adjustment history table.
4. **Exact-Once Restoration**: Order cancellation, rejection, and expiry transition checks occur under the same transaction/lock so stock can never be double-restored by concurrent requests.

---

## 8. Reservations, Floor Plans & Account-Free QR Sessions

- **Visual Floor Plans**: Each branch supports multiple floors, dining sections, positioned/rotated tables, and non-table layout elements (walls, doors, windows, kitchen, counters). Layouts follow a **draft → preview → publish** versioning workflow so edits never mutate the live floor silently; earlier published versions can be restored cleanly.
- **Reservation Availability Engine**: Evaluates branch operating hours, configurable reservation duration and buffer windows, table capacities (including multi-table combinations for larger parties), and overlapping `confirmed` / `seated` bookings under PostgreSQL locking.
- **Secure Guest QR Ordering**: Each active table has a revocable token stored only as a **SHA-256 hash**. Scanning opens a branch-validated dining session supporting multiple orders until staff close the session or revoke/regenerate the QR code.

```mermaid
flowchart TD
    Scan["Guest Scans Table QR (/dine/:token)"] --> Validate["Backend Hashes Token & Verifies Branch/Table Active"]
    Validate -->|Revoked / Inactive| Deny["403 / 404 Session Unavailable"]
    Validate -->|Valid| Session["Load or Open Active Table Session"]
    Session --> Browse["Browse Branch Menu (With Overrides)"]
    Browse --> Place["Place Dine-In Order (Same Pricing & Inventory Engine)"]
    Place --> Floor["Live Floor Shows Occupied + Active Orders"]
    Place --> Repeat{"Order More?"}
    Repeat -->|Yes| Browse
    Repeat -->|No| Close["Staff Closes Session / Payment Completed"]
    Close --> Release["Table Cleared → Future Stale Session Rejected"]
```

---

## 9. Deployment Architecture & Scaling Boundaries

- **Prepared Blueprint**: Production Dockerfiles ([backend/Dockerfile](../backend/Dockerfile), [frontend/Dockerfile.prod](../frontend/Dockerfile.prod)), [docker-compose.prod.yml](../docker-compose.prod.yml), GitHub Actions CI ([ci.yml](../.github/workflows/ci.yml)), and AWS ECS Fargate + ALB (120s idle timeout for WebSockets) + RDS PostgreSQL 16 + S3/CloudFront manifests ([AWS_DEPLOYMENT.md](AWS_DEPLOYMENT.md)).
- **Single-Worker Constraint**: Because the WebSocket broker and sliding-window rate limiter live in process memory to avoid introducing Redis prematurely, `backend/Dockerfile` pins `--workers 1`. Scaling horizontally across multiple backend containers requires plugging in a shared Redis pub/sub and rate-limit store.
- **Observability & Operations**: Structured JSON logging with `X-Request-ID` correlation, `/api/v1/health/live` and `/api/v1/health` (DB readiness), production fail-fast config validation, and operational recovery procedures in [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md).
