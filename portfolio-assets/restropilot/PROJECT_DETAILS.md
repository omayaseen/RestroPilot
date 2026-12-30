# RestroPilot — Portfolio Project Details

> Self-contained project dossier and copy-ready showcase content for [omayaseen.vercel.app](https://omayaseen.vercel.app).

---

## Project Identity

- **Project Name**: RestroPilot
- **Tagline**: Multi-tenant restaurant management, visual floor-plan operations, reservations, and account-free QR table ordering platform.
- **Project Type**: Independently developed full-stack portfolio project *(not commercially deployed; no real restaurant customers)*
- **Repository**: https://github.com/omayaseen/RestroPilot
- **Portfolio**: https://omayaseen.vercel.app
- **Licence**: MIT License (`Copyright (c) 2026 Mukhtar Ahmed Yaseen O`; bundled third-party demo photos retain their original Creative Commons / Public Domain licences — see [`docs/IMAGE_ATTRIBUTION.md`](../../docs/IMAGE_ATTRIBUTION.md))

---

## Project Overview

RestroPilot is a full-stack, multi-tenant restaurant SaaS and online ordering platform modeled as a modular monolith. It unifies two halves of restaurant software in one coherent application:

1. **Customer & Guest Experience**: A public food marketplace where visitors discover restaurants, switch branches, customize dishes with variants and add-ons, track orders in real time, and book tables—plus an **account-free QR table ordering flow** for dine-in guests.
2. **Restaurant Operations & Platform Console**: Role-specific workspaces for **Owners**, **Branch Managers**, **Kitchen Staff (KDS)**, **Waiters (Live Floor)**, **Cashiers (POS & Billing)**, and **Platform Admins** (restaurant onboarding approvals, tenant oversight, and platform analytics).

To demonstrate the platform end to end, it includes a deterministic synthetic showcase dataset (6 Kozhikode-inspired fictional restaurant brands, 12 branches, 132 menu items, 15 floors, 191 tables with active QR codes, 36 reservations, 120+ orders, and 72 tracked inventory items).

---

## Problem It Solves

Independent and multi-branch restaurants frequently juggle disconnected tools for online ordering, kitchen tickets, table reservations, floor seating, inventory tracking, and billing—often resulting in stale prices, oversold dishes, double-booked tables, or weak tenant boundaries in multi-restaurant platforms.

RestroPilot demonstrates how a single ACID-backed modular monolith can enforce **strict tenant/branch isolation**, **server-authoritative pricing**, **row-locked inventory and reservation safety**, **real-time WebSocket operations**, and **frictionless guest QR ordering** without sacrificing clean UX.

---

## Main Features

- **Customer Marketplace**: Restaurant discovery, search, cuisine/order-type/open-now filters, branch selection, sticky category navigation, item customization modal, persistent cart, checkout (dine-in, takeaway, delivery), order tracking timeline, order history, and customer reservations.
- **Account-Free Guest QR Table Ordering**: Revocable, SHA-256-hashed QR tokens resolve directly to a verified branch and table session (`/dine/:token`). Guests place single or multiple dine-in rounds with no account registration required.
- **Shared Menus & Branch Overrides**: Brand-level menu templates, categories, variant groups, and add-on groups inherited by branches without overwriting branch-specific prices or availability.
- **Visual Floor Plan Designer & Live Floor Operations**: Interactive layout editor for multiple floors, dining sections, tables (shapes, capacities, rotation), walls, doors, windows, kitchens, and counters with **draft → preview → publish** versioning and version restore. Live Floor displays real-time available, occupied, reserved, awaiting-service, awaiting-payment, cleaning, and unavailable table states.
- **Kitchen Display System (KDS)**: Real-time `Incoming`, `Preparing`, and `Ready` columns with elapsed timers, delayed-order alerts, item customizations, and kitchen notes.
- **Cashier POS Terminal & Billing**: Counter order creation with menu photo grid, order-type selection, table assignment, backend-calculated totals, manual payment confirmation (`pay_at_counter` / `cash_on_delivery`), and payment status visibility.
- **Concurrency-Safe Inventory & Reservations**: Branch-level stock deductions under row locking (`SELECT ... FOR UPDATE`), automatic zero-stock unavailability, immutable stock adjustment history, exact-once restoration on cancellation/rejection/expiry, and reservation conflict prevention across operating hours and buffer windows.
- **Analytics & Platform Admin Console**: SQL-aggregated branch and consolidated multi-branch revenue charts, popular dishes, order/payment breakdowns, CSV exports, onboarding approval/rejection/suspension workflows, and platform-wide metrics.

---

## Technical Architecture

RestroPilot is organized as a **modular monolith** with **14 backend feature modules** and **15 lazy-loaded frontend feature modules**, backed by a single **PostgreSQL 16+** database. Keeping orders, inventory, payments, and floor state in one database enables strong ACID transactions for critical flows while maintaining clean domain boundaries.

### Complete Technology Stack

- **Frontend**: React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, Framer Motion 15, Lucide React
- **Backend**: Python 3.12+ (Docker runtime `3.13-slim`), FastAPI, Uvicorn, Pydantic Settings, httpx
- **Database & Migrations**: PostgreSQL 16+, SQLAlchemy 2.0 (async via `asyncpg`), Alembic (9 sequential migrations)
- **Authentication & Security**: PyJWT (HS256 access tokens + rotating SHA-256-hashed refresh tokens), bcrypt, SHA-256 QR token hashing, sliding-window rate limiting, security headers, CORS allow-lists
- **Quality & Tooling**: pytest, Ruff (lint + format), TypeScript strict typecheck, GitHub Actions CI
- **Containerization & Cloud Blueprint**: Docker (multi-stage backend & Nginx SPA images), Docker Compose (dev & prod), prepared AWS ECS Fargate + ALB + RDS + S3/CloudFront manifests

### Backend Responsibilities
- Tenant/branch authorization derivation (`TenantContext`) and RBAC enforcement on every protected endpoint.
- Server-authoritative cart quoting, variant/add-on rule validation, branch overrides, and `Decimal` monetary calculations.
- Order lifecycle state machine with immutable `order_items` / `order_item_options` snapshots and full `order_status_history` audit trail.
- Row-locked inventory deductions (`SELECT ... FOR UPDATE`) and automated unpaid-order expiry (`SKIP LOCKED`) with exact-once stock restoration.
- Reservation availability engine checking operating hours, capacities, multi-table combinations, and buffers.
- Authenticated, tenant- and branch-scoped WebSocket broker (commit-first broadcasting) and Razorpay signature/webhook verification.
- SQL-aggregated owner and platform analytics plus CSV export generation.

### Frontend Responsibilities
- White and deep navy (`#1E3A8A`) responsive design system with desktop (`1440px`) and mobile (`390px`) layouts and Framer Motion spring interactions.
- Route-level code splitting via `React.lazy` and `Suspense` so the public marketplace loads rapidly.
- Centralized API client with `X-Request-ID` tracing, automatic access-token refresh, and normalized error handling.
- WebSocket client with exponential backoff and automatic REST refetch recovery on reconnect.
- Interactive Floor Plan Designer canvas, read-only Live Floor Operations map, KDS board, POS terminal, and customization modals.

### Database & Multi-Tenant Architecture
- Hierarchy: `tenants → brands → branches`, using UUID primary keys and deterministic constraint naming conventions.
- Three-layer isolation:
  1. Separate identity models for Platform Admins, global Customers, and restaurant employees (`restaurant_memberships`).
  2. JWT- and DB-derived authorization scope (client-supplied tenant IDs are never trusted).
  3. **Composite foreign keys** `(id, tenant_id)` and branch-scoped variants preventing cross-tenant references at the PostgreSQL level.

### Authentication & Authorization
- Passwords hashed with **bcrypt** (72-byte UTF-8 boundary enforced).
- Short-lived HS256 JWT access tokens paired with rotating refresh tokens stored only as **SHA-256 hashes** in PostgreSQL.
- Granular RBAC matrix separating **Platform Admin**, **Owner**, **Branch Manager**, **Kitchen Staff**, **Waiter**, **Cashier**, **Customer**, and **Guest QR Diner**.

### Real-Time Functionality
- Branch- and order-scoped WebSocket endpoints (`/api/v1/ws/...`) push updates for new orders, kitchen transitions, table status changes, reservations, and QR orders.
- **PostgreSQL-first guarantee**: Every database `COMMIT` completes before an event is broadcast; clients perform REST recovery on reconnect so transient socket drops never leave UI state stale.
- **Known limitation**: The current WebSocket broker and sliding-window rate limiter run in process memory (single-worker deployment, `--workers 1` in `backend/Dockerfile`). Scaling horizontally across multiple backend containers requires moving both to Redis pub/sub / shared storage.

### Payment Integration Status
- Supports **`pay_at_counter`** and **`cash_on_delivery`** manual confirmations by authorized roles (`cashier`, `manager`, `owner`).
- Supports **`pending_online` via Razorpay**, currently running in **`mock` mode** by default (`live_test` mode supported for Razorpay test keys).
- Implements backend HMAC-SHA256 signature verification, raw-body webhook validation, idempotent event deduplication, and automated expiry of stale unpaid online orders.
- **Not configured for real money**: Live merchant payouts, production settlement reconciliation, and automated refunds are not enabled.

---

## Testing & Verification

Latest verified baseline on the local development stack:
- **Backend pytest suite**: `32/32` passed
- **Alembic migrations**: Reversible migration cycle `0009 → 0008 → 0009` passed
- **Linting**: Ruff check passed cleanly across `116` Python files
- **Frontend build**: `tsc -b --noEmit && vite build` passed (`2,791` modules)
- **Manual/browser QA**: All 6 role-based journeys verified at desktop (`1440×900`) and mobile (`390×844`) widths (Customer, Kitchen/Waiter, Cashier/POS, Owner/Manager, Platform Admin, and Cross-Role Integration)

---

## Deployment Readiness & Current Limitations

- **GitHub Actions CI**: Configured in `.github/workflows/ci.yml` (PostgreSQL service, Alembic checks, pytest, Ruff, TypeScript typecheck, production build, and Docker builds).
- **Docker**: Multi-stage production Dockerfiles and `docker-compose.prod.yml` are included. *(Local Docker daemon was unavailable during local QA, so container builds rely on CI verification.)*
- **AWS Blueprint**: Prepared ECS Fargate + ALB (120 s WebSocket idle timeout) + RDS PostgreSQL 16 + S3/CloudFront documentation and task definition (`docs/AWS_DEPLOYMENT.md`, `deploy/aws/`). **No AWS resources have been provisioned or deployed.**
- **Deferred items**: Redis pub/sub for multi-worker scaling, live Razorpay merchant onboarding, S3 presigned image uploads, transactional email/SMS (including password reset), and split-bill / full refund workflows.

---

## Copy-Ready Portfolio Descriptions

### Suggested Short Project Description (1–2 sentences)
> RestroPilot is a full-stack, multi-tenant restaurant management and ordering platform featuring a customer marketplace, account-free QR table ordering, an interactive floor-plan designer, a real-time WebSocket KDS, concurrency-safe inventory and reservations, and test-mode Razorpay payments. Built with FastAPI, PostgreSQL, SQLAlchemy 2.0, React 19, TypeScript, and Tailwind CSS v4.

### Suggested Detailed Portfolio Description
> I designed and built RestroPilot as an end-to-end portfolio project exploring the engineering challenges of multi-tenant hospitality SaaS. On the customer side, visitors browse restaurants and branches, customize dishes with variants and add-ons, track live order progress, book tables, and scan revocable QR codes for account-free dine-in ordering. On the operations side, each role—Owner, Branch Manager, Kitchen Staff, Waiter, Cashier, and Platform Admin—gets a dedicated workspace spanning a real-time Kitchen Display System (KDS), a versioned Visual Floor Plan Designer with read-only Live Floor operations, a POS terminal with manual payment confirmation, branch inventory controls, and SQL-aggregated revenue analytics with CSV exports.
>
> Under the hood, a FastAPI modular monolith backed by PostgreSQL enforces tenant and branch isolation using JWT-derived context and database-level composite foreign keys. Pricing, tax calculations, and option validations are strictly server-authoritative with immutable order snapshots, while row-level locking (`SELECT ... FOR UPDATE` and `SKIP LOCKED`) prevents overselling, double-booking, and duplicate unpaid-order expiry restoration. Real-time updates flow over authenticated WebSockets following a PostgreSQL-first commit guarantee with REST recovery on reconnect. Payment integration supports Pay at Counter, Cash on Delivery, and Razorpay in mock/test mode with HMAC-SHA256 webhook verification and idempotency.

### Suggested Technical Highlights
- **Database-enforced multi-tenancy** via PostgreSQL composite foreign keys (`(id, tenant_id)` and branch-scoped constraints) plus JWT-derived `TenantContext`.
- **Immutable order snapshots & backend-authoritative `Decimal` pricing** across marketplace, POS, and anonymous QR ordering flows.
- **Concurrency safety without Redis** using PostgreSQL `SELECT ... FOR UPDATE` for inventory/reservations and `SKIP LOCKED` for automated unpaid-order expiry.
- **Account-free Guest QR table sessions** secured by revocable SHA-256-hashed tokens supporting multiple dine-in rounds per session.
- **Draft / preview / publish Floor Plan Designer** integrated directly with a real-time **Live Floor Operations** view and **Kitchen Display System (KDS)**.
- **Test-mode Razorpay checkout & webhook idempotency** keeping order status and payment status strictly decoupled.
- **Honest scaling design**: Single-worker in-process WebSocket broker and rate limiter pinned to `--workers 1` with documented Redis migration seams.

### Suggested Contribution / Role Description
> **Role**: Solo Full-Stack Developer (Design, Backend, Database, Frontend, QA & DevOps Preparation)
> Independently architected and implemented the complete RestroPilot platform—including the PostgreSQL schema and 9 Alembic migrations, 14 FastAPI backend modules, WebSocket real-time layer, 15 React/TypeScript feature modules, white & deep navy responsive UI system, deterministic demo environment, automated pytest suite, 6-stage manual/browser QA, GitHub Actions CI pipeline, and prepared Docker/AWS deployment blueprints.
