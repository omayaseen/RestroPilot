# RestroPilot — Technical Decisions (ADR Summary)

This document captures the key engineering decisions behind RestroPilot, the trade-offs considered, and when each decision should be revisited as the platform scales.

---

## ADR-01: Modular Monolith with FastAPI and PostgreSQL

- **Decision**: Build the backend as a feature-organized modular monolith using **FastAPI** and **PostgreSQL 16+** rather than separate microservices.
- **Rationale**: Core restaurant workflows—validating menus, locking branch inventory, creating immutable order snapshots, recording payment intents, and updating table states—require strong ACID transactions. FastAPI delivers high async concurrency, strict Pydantic v2 validation, and automatic OpenAPI docs with minimal boilerplate.
- **Trade-off**: All modules share one deployment unit and database pool, requiring disciplined module boundaries.
- **Revisit When**: Independent scaling or team ownership of analytics, notifications, or marketplace search justifies extracting specific domains.

## ADR-02: Async SQLAlchemy 2.0 and Alembic

- **Decision**: Use **SQLAlchemy 2.0** (`asyncpg`) with explicit **Alembic** migrations and deterministic naming conventions (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`).
- **Rationale**: Typed 2.0 queries avoid legacy implicit lazy-loading pitfalls in async code while preserving full SQL control (`SELECT ... FOR UPDATE`, `SKIP LOCKED`, aggregate analytics queries). Explicit Alembic migrations ensure repeatable, reversible schema evolution across local, CI, and RDS environments.
- **Trade-off**: Requires careful session scoping and explicit eager loading (`selectinload` / `joinedload`) for nested relationships.

## ADR-03: Composite Foreign Keys for Database-Level Tenant Isolation

- **Decision**: Expose `UNIQUE (id, tenant_id)` (and branch-scoped variants) on parent entities so child tables reference composite foreign keys rather than bare `id` columns.
- **Rationale**: Application-layer checks alone are vulnerable to developer oversight. Composite foreign keys make cross-tenant or cross-branch data corruption physically impossible inside PostgreSQL, complementing JWT-derived `TenantContext` checks.
- **Trade-off**: Slightly more verbose migration definitions and secondary unique indexes—negligible storage overhead compared to the security guarantee.

## ADR-04: Backend-Authoritative Pricing and Totals

- **Decision**: Recalculate every subtotal, variant/add-on adjustment, branch price override, tax, discount, and final total on the backend using `Decimal` arithmetic.
- **Rationale**: Browser carts are untrusted and can become stale if a restaurant updates prices or marks an item unavailable while a customer is browsing. Returning structured staleness issues forces explicit user confirmation before committing an order.
- **Trade-off**: Requires an extra server validation round-trip during cart quoting and checkout.

## ADR-05: Immutable Order Snapshots

- **Decision**: Persist denormalized copies of item names, categories, variants, add-ons, unit prices, and tax totals in `order_items` and `order_item_options` at checkout.
- **Rationale**: Restaurant menus evolve constantly—prices change, dishes are archived, and branch overrides shift. Historical receipts, KDS tickets, and financial analytics must remain mathematically accurate regardless of later menu mutations.
- **Trade-off**: Minor data duplication on write, outweighed by immutable auditability and zero historical-join fragility.

## ADR-06: PostgreSQL Row Locking for Inventory and Reservations

- **Decision**: Use PostgreSQL `SELECT ... FOR UPDATE` (ordered deterministically) for branch inventory deductions and reservation conflict checks, and `SKIP LOCKED` for automated unpaid-order expiry sweeps.
- **Rationale**: Row-level locks inside ACID transactions eliminate overselling, double-booking, and duplicate stock restoration without introducing Redis Redlock or external distributed lock infrastructure.
- **Trade-off**: High contention on a single ultra-hot menu item or table serializes concurrent writes on that row—acceptable at single-restaurant branch concurrency levels.

## ADR-07: PostgreSQL as Source of Truth for Real-Time Events

- **Decision**: Commit every state mutation to PostgreSQL **before** publishing WebSocket events, and require clients to refetch via REST upon reconnection.
- **Rationale**: WebSockets are an inherently best-effort delivery mechanism (dropped tabs, mobile network handoffs, proxy timeouts). Treating PostgreSQL as the single source of truth ensures transient socket failures never lose orders or diverge KDS state.
- **Trade-off**: Clients emit a lightweight REST sync after reconnecting instead of relying on broker event replay logs.

## ADR-08: In-Process WebSocket Broker and Rate Limiter (Single-Worker Scope)

- **Decision**: Implement the WebSocket pub/sub broker and sliding-window rate limiter in Python memory for Phases 1–9, and explicitly pin `--workers 1` in [backend/Dockerfile](../backend/Dockerfile).
- **Rationale**: Keeps local setup, CI, and single-instance portfolio deployments free of Redis operational overhead while maintaining clean internal interfaces for publishing events and checking limits.
- **Current Limitations**:
  - Events published in one worker process cannot reach WebSocket clients connected to another worker process.
  - Rate-limit counters reset on container restart and are not shared across multiple horizontal replicas.
- **Migration Path**: Before running >= 2 backend tasks (e.g., multi-task ECS Fargate), back both the broker interface and rate limiter with **Redis** (`PUB/SUB` for branch/order channels and atomic sorted-set or token-bucket counters) and keep the rest of the application unchanged.
