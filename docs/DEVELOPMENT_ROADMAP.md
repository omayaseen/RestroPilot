# RestroPilot — Development Roadmap

## Phase 1: Project Foundation (Completed)
- Monorepo layout (`backend/`, `frontend/`, `docs/`)
- FastAPI modular application structure with unified error handling, request ID logging, and CORS
- Async SQLAlchemy 2.0 + PostgreSQL + Alembic configuration with initial multi-tenant core tables (`tenants`, `brands`, `branches`, `users`, `restaurant_memberships`)
- React + TypeScript + Vite + Tailwind CSS setup with typed API client, error boundary, and live health dashboard
- Docker Compose local development stack and environment templates
- Initial architecture, product, database, and roadmap documentation

## Phase 2: Authentication, RBAC & Restaurant Onboarding (Completed)
- Secure user registration, login, bcrypt password hashing, JWT access/refresh tokens with SHA-256 hashed DB rotation, replay detection, and logout
- Global customer accounts and separate Platform Admin role (`create-platform-admin` CLI bootstrap)
- Restaurant owner registration and onboarding applications (`pending`, `approved`, `rejected`, `suspended`)
- Platform Admin approval, rejection, suspension, and reactivation endpoints + dashboard
- Invitation-based restaurant staff onboarding (`owner`, `manager`, `kitchen_staff`, `waiter`, `cashier`) with hashed one-time tokens, expiry, and revocation
- Reusable FastAPI auth, role, tenant, and branch isolation dependencies preventing cross-tenant/cross-branch access and privilege escalation
- Frontend views for login, customer registration, owner registration, application status, admin approvals, invitation acceptance, and role-aware workspace navigation
- Integration tests covering auth, onboarding lifecycle, all 5 restaurant roles, cross-tenant/branch isolation, and invitation edge cases

## Phase 3: Brand, Branch & Menu Management (Completed)
- Extended brand profiles (description, logo, contact info, website, cuisine types, public visibility) and public brand discovery endpoints
- Extended branch management (address, contact, operating hours, ordering availability, service modes, branch configuration, activate/deactivate)
- Brand-level shared menu templates (`menu_categories`, `menu_items`) with ordering, visibility, dietary labels, images, prep times, versioning, and soft archiving
- Variants & add-ons (`menu_option_groups`, `menu_options`) with required/optional flags, min/max selection limits, and price adjustments
- Branch-specific overrides (`branch_menu_item_overrides`, `branch_menu_option_overrides`) preserved across shared menu updates
- Backend selection and pricing validator endpoint computing effective branch prices and enforcing availability/selection rules
- Full frontend management panels for Brand Settings, Branches, Brand Menu, and Branch Menu Overrides
- Integration tests covering brand/branch CRUD, menu CRUD & ordering, inheritance & overrides, variants/add-ons pricing validation, and cross-tenant/role guards

## Phase 4: Customer Marketplace & Core Ordering (Completed)
- Public restaurant discovery with search (name/cuisine), cuisine/location/order-type/availability filters, and branch config exposure
- Public branch menu browsing and live public variant/add-on selection validation
- Persistent shopping cart with branch-switch handling, quantity controls, and stale-menu price/availability re-validation via `POST /public/branches/{branch_id}/cart/quote`
- Order database schema (`orders`, `order_items`, `order_item_options`) with immutable item/option/venue snapshots, unique `order_number`, and idempotency keys
- Backend-only `Decimal` pricing calculation supporting `dine_in` (table label + future `table_id`), `takeaway` (pickup info), and `delivery` (address + delivery fee) with pay-at-counter / cash-on-delivery / pending-online statuses
- Customer UI: Marketplace homepage, restaurant detail page with branch selector & operating hours, item customization modal, checkout page, order confirmation/detail page, and order history page
- Integration tests covering discovery filters, stale-menu quotes, backend price recalculation, snapshot immutability, idempotency, and cross-customer/cross-tenant isolation

## Phase 5: Operations, KDS & Real-Time Order Management (Completed)
- Full order lifecycle state machine (`placed → accepted/rejected → preparing → ready → completed` or delivery `→ out_for_delivery → delivered`, plus strict cancellation rules)
- Row-locked (`SELECT ... FOR UPDATE`) and optimistic-versioned (`expected_version`) transitions preventing concurrent update races
- Immutable `order_status_history` audit trail capturing every status, payment, and service event with staff user/role snapshots
- Role-specific operations APIs & UI: Manager/Owner orders dashboard (filters, pagination, dates, stats), Kitchen Display System (KDS with Incoming/Preparing/Ready + delayed indicators), Waiter dine-in floor service (`mark-served`), and Cashier manual payment confirmation & completion
- Authenticated tenant/branch-scoped and customer-owned WebSocket broker (`/api/v1/ws/...`) broadcasting committed events with automatic reconnect and REST recovery fallback
- Live customer order tracking timeline, customer cancel while `placed`, and global in-app toast notifications
- Integration tests covering transitions, roles, concurrency, tenant/branch isolation, stats/filtering, and live WebSocket smoke checks

## Phase 6: Visual Restaurant Floor Plan Designer & Live Operations (Completed)
- Branch-scoped floor plan schema (`floors`, `dining_sections`, `dining_tables`, `floor_plan_versions`) with composite FKs, case-insensitive unique active table numbers, and `orders.table_id` FK (`ON DELETE RESTRICT`)
- Validated layout snapshots covering floors, dining sections, 5 table shapes, and facility elements (`wall`, `door`, `window`, `partition`, `kitchen`, `reception`, `counter`, `bar`, `restroom`, `other`)
- Safe versioning workflow: draft creation/editing with optimistic concurrency (`expected_edit_revision`), branch-locked atomic publish syncing normalized tables (including label swaps & soft-archiving without breaking historical orders), and one-click version restoration
- Interactive SVG Floor Plan Designer (owner-only): zoom/pan, grid & snapping, drag-and-drop with alignment guides, Shift-click multi-select, resize/rotation handles, undo/redo, floor switching, preview mode, and version history drawer
- Read-only Live Floor Operations Mode for staff: derived live statuses (`available`, `occupied`, `awaiting_service`, `awaiting_payment`, `cleaning`, `unavailable`), active dine-in order drawer with role-gated actions, and WebSocket real-time broadcasts (`floor_plan.published`, `floor_plan.table_updated`) with REST polling fallback
- Integration tests covering CRUD, duplicate table numbers, snapshot validation, optimistic concurrency, swaps, restoration, historical order integrity, live status derivation, role permissions, and cross-tenant isolation

## Phase 7: Reservations & QR-Based Dine-In Ordering (Completed)
- Tenant/branch-scoped reservations schema (`reservations`, `reservation_tables`) with multi-table assignment snapshots and full lifecycle (`pending`, `confirmed`, `seated`, `completed`, `cancelled`, `no_show`)
- Backend availability engine respecting branch operating hours, active table capacity, configurable duration/buffer/slot intervals, single- and multi-table combinations, and branch-locked (`FOR UPDATE`) concurrent booking protection
- Customer booking pages (`/restaurants/:slug/reserve`, `/reservations`) and staff management panel (`owner`/`manager` full control, `waiter` view & seat)
- Live Floor integration displaying actual `reserved` and `seated` reservation states, active QR sessions, and rejecting incompatible manual status changes (`409`)
- Revocable table QR codes (`table_qr_codes`), multi-order table sessions (`table_sessions`), pure-TypeScript QR SVG generator, customer `/dine/:qrToken` flow integrated with existing cart/checkout, and `orders.table_session_id` composite FK
- Real-time branch WebSocket events (`reservation.*`, `table.reserved`, `table.released`, `qr_session.*`, `qr_order.received`) and full integration test coverage

## Phase 8: Inventory Management, Razorpay Payments & Business Analytics (Completed)
- Branch-level food-item inventory (`branch_menu_item_inventory`) with configurable units, low-stock thresholds, auto-disable at zero, availability restoration, and immutable `inventory_adjustments` ledger
- Concurrency-safe order integration (`SELECT ... FOR UPDATE` in sorted ID order) preventing overselling on normal & QR orders, plus idempotent stock restoration on cancel/reject/expire
- Razorpay test-mode integration (`payment_transactions`, `payment_webhook_events`) with mock/live_test modes, server-side HMAC-SHA256 verification, idempotent webhook processing, refund-ready fields, and strict kitchen/manual-confirm payment gates
- SQL-aggregated owner/manager analytics (recognised paid revenue, AOV, time series, order-type & payment-method breakdowns, best/least-selling items, branch comparison, inventory alerts, paginated reports, CSV export)
- Platform Admin analytics overview with restaurant/application counts, order/payment volumes, and activity breakdown (no customer PII)
- Modular frontend panels for Inventory, Razorpay checkout modal/history, Owner Analytics dashboard, and Admin Platform Analytics

## Phase 9: Production Hardening, Demo Environment, CI/CD & AWS Preparation (Completed)
- Production startup validation (`validate_production_settings`), security headers middleware, path-only structured JSON logging, exception monitoring hook (`capture_exception`), and in-process sliding-window rate limiting on auth, QR, and public routes
- Multi-worker-safe automated unpaid online-order expiry (`FOR UPDATE SKIP LOCKED`) with idempotent stock restoration, audit history (`changed_by_role="system"`), WebSocket broadcasts, and `expire-unpaid-orders` CLI fallback
- Deterministic, resettable demo environment (`seed-demo` / `reset-demo` CLI, 7 preconfigured accounts, 2 brands, 2 branches, pending admin application, floor plan, QR codes/sessions, reservations, inventory, live & historical orders) with `DEMO_MODE`-gated `/api/v1/demo/info`, demo banner, quick sign-in UI, and suspension protection
- Frontend production optimization: route-level & workspace tab `React.lazy` code splitting, `vendor-react` manual chunking, lazy-decoded images, and production-safe `ErrorBoundary`
- Multi-stage non-root backend Dockerfile, Nginx production frontend Dockerfile, `docker-compose.prod.yml`, GitHub Actions CI workflow (`.github/workflows/ci.yml`), AWS ECS task definition, `docs/AWS_DEPLOYMENT.md`, and `docs/OPERATIONS_RUNBOOK.md`
- Deferred / optional beyond Phase 9: live AWS deployment (requires explicit approval), Redis-backed distributed pub/sub for horizontal multi-instance scaling
