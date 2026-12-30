# RestroPilot — Database Design

## 1. Design Principles

- **Relational Core**: PostgreSQL 16+ accessed via SQLAlchemy 2.0 async engine (`asyncpg`) and managed exclusively through Alembic migrations.
- **UUID Primary Keys**: All primary keys use native PostgreSQL `UUID` columns to prevent ID enumeration across tenants.
- **Deterministic Naming**: SQLAlchemy `MetaData` uses explicit naming conventions (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`) so migrations remain clean and reversible.
- **Timezone-Aware Timestamps**: All tables include `created_at` and `updated_at` (`TIMESTAMPTZ`, defaulting to `now()`).
- **Composite Foreign Keys for Tenant Isolation**: Tenant-scoped parent entities expose `(id, tenant_id)` unique keys so child rows cannot reference records from a different tenant.

## 2. Core Foundation Schema (Implemented in Migration `20261229_0001`)

### Entity Relationship Overview

```text
tenants (1) ──────────< brands (1) ──────────< branches
   │                                              │
   │                                              │ (optional branch_id,
   │                                              │  composite FK with tenant_id)
   └──────────< restaurant_memberships >──────────┘
                        ▲
                        │
                     users (global platform accounts)
```

### Tables

#### `tenants`
Top-level restaurant business and isolation boundary.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `name` | `VARCHAR(200)` | NOT NULL |
| `slug` | `VARCHAR(100)` | NOT NULL, UNIQUE, indexed |
| `status` | `ENUM(active, suspended, archived)` | NOT NULL, default `active` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NOT NULL |

#### `brands`
Restaurant brands operated by a tenant.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `tenant_id` | `UUID` | NOT NULL, FK → `tenants.id` (`RESTRICT`), indexed |
| `name` | `VARCHAR(200)` | NOT NULL |
| `slug` | `VARCHAR(100)` | NOT NULL; UNIQUE `(tenant_id, slug)` |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NOT NULL |
| *Composite Key* | `(id, tenant_id)` | UNIQUE (referenced by child tables) |

#### `branches`
Physical or virtual storefronts belonging to a brand and tenant.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `tenant_id` | `UUID` | NOT NULL, FK → `tenants.id` (`RESTRICT`), indexed |
| `brand_id` | `UUID` | NOT NULL, indexed; Composite FK `(brand_id, tenant_id)` → `brands(id, tenant_id)` |
| `name` | `VARCHAR(200)` | NOT NULL |
| `code` | `VARCHAR(64)` | NOT NULL; UNIQUE `(tenant_id, code)` |
| `timezone` | `VARCHAR(64)` | NOT NULL, default `'UTC'` |
| `address_line` | `VARCHAR(300)` | NULL |
| `city` | `VARCHAR(100)` | NULL |
| `country_code` | `VARCHAR(2)` | NULL |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NOT NULL |
| *Composite Key* | `(id, tenant_id)` | UNIQUE (referenced by branch-scoped tables) |

#### `users`
Single global account across the entire platform (customers, staff, and platform admins).
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `email` | `VARCHAR(320)` | NOT NULL, UNIQUE, indexed |
| `password_hash` | `VARCHAR(255)` | NOT NULL |
| `full_name` | `VARCHAR(200)` | NOT NULL |
| `phone` | `VARCHAR(32)` | NULL, indexed |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` |
| `is_platform_admin` | `BOOLEAN` | NOT NULL, default `false` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NOT NULL |

#### `restaurant_memberships`
Links a global user to a tenant (and optionally a specific branch) with a restaurant role.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `tenant_id` | `UUID` | NOT NULL, FK → `tenants.id` (`RESTRICT`), indexed |
| `user_id` | `UUID` | NOT NULL, FK → `users.id` (`CASCADE`), indexed |
| `branch_id` | `UUID` | NULL, indexed; Composite FK `(branch_id, tenant_id)` → `branches(id, tenant_id)` |
| `role` | `ENUM(owner, manager, kitchen_staff, waiter, cashier)` | NOT NULL |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | NOT NULL |

Uniqueness is enforced via two PostgreSQL partial unique indexes:
- `(tenant_id, user_id) WHERE branch_id IS NULL` — one tenant-wide membership per user per tenant.
- `(tenant_id, user_id, branch_id) WHERE branch_id IS NOT NULL` — one membership per user per branch.

## 3. Phase 2 Auth, Onboarding & Staff Tables (Migration `20261229_0002`)

#### `refresh_tokens`
Persists SHA-256 hashes of issued JWT refresh tokens for single-use rotation, logout revocation, and replay detection.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `user_id` | `UUID` | NOT NULL, FK → `users.id` (`CASCADE`), indexed |
| `jti` | `VARCHAR(64)` | NOT NULL, UNIQUE, indexed |
| `token_hash` | `VARCHAR(64)` | NOT NULL, UNIQUE, indexed |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL, indexed |
| `revoked_at` | `TIMESTAMPTZ` | NULL |

#### `restaurant_applications`
Tracks restaurant onboarding applications submitted by prospective owners and reviewed by Platform Admins.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `applicant_user_id` | `UUID` | NOT NULL, FK → `users.id` (`RESTRICT`), indexed |
| `business_name`, `brand_name`, `branch_name` | `VARCHAR(200)` | NOT NULL |
| `business_slug` | `VARCHAR(100)` | NOT NULL, indexed; partial unique index on `status IN ('pending','approved','suspended')` |
| `branch_code` | `VARCHAR(64)` | NOT NULL |
| `status` | `ENUM(pending, approved, rejected, suspended)` | NOT NULL, default `pending`, indexed |
| `reviewed_by_user_id` | `UUID` | NULL, FK → `users.id` (`SET NULL`) |
| `reviewed_at` | `TIMESTAMPTZ` | NULL |
| `review_notes` | `TEXT` | NULL |
| `tenant_id` | `UUID` | NULL, UNIQUE, FK → `tenants.id` (`RESTRICT`) |

#### `staff_invitations`
Invitation-based staff onboarding with composite-key tenant/branch isolation and SHA-256 hashed one-time tokens.
| Column | Type | Constraints |
| --- | --- | --- |
| `id` | `UUID` | PK |
| `tenant_id` | `UUID` | NOT NULL, FK → `tenants.id` (`RESTRICT`), indexed |
| `branch_id` | `UUID` | NULL, indexed; Composite FK `(branch_id, tenant_id)` → `branches(id, tenant_id)` |
| `email` | `VARCHAR(320)` | NOT NULL, indexed |
| `role` | `restaurant_role` | NOT NULL |
| `token_hash` | `VARCHAR(64)` | NOT NULL, UNIQUE, indexed |
| `status` | `ENUM(pending, accepted, revoked, expired)` | NOT NULL, default `pending`, indexed |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL, indexed |
| `accepted_at` | `TIMESTAMPTZ` | NULL |

Partial unique indexes prevent duplicate pending invitations for the same `(tenant_id, email)` (tenant-wide) or `(tenant_id, email, branch_id)` (branch-scoped).

## 4. Phase 3 Brand/Branch Profiles & Menu Tables (Migration `20261229_0003`)

- **`brands` extensions**: `description`, `logo_url`, `contact_email`, `contact_phone`, `website_url`, `cuisine_types` (`JSONB`), `is_public`.
- **`branches` extensions**: `state_region`, `postal_code`, `contact_email`, `contact_phone`, `operating_hours` (`JSONB`), `is_ordering_enabled`, `supports_dine_in`, `supports_takeaway`, `supports_delivery`, `branch_config` (`JSONB`), plus composite unique constraint `(id, tenant_id, brand_id)` so branch override tables enforce both tenant AND brand ownership at the DB level.
- **`menu_categories`**: Brand-level ordered categories with `is_visible` and soft-archive `archived_at`.
- **`menu_items`**: Brand-level items with `base_price` (`CHECK >= 0`), `prep_time_minutes`, `image_urls` (`JSONB`), `dietary_labels` (`JSONB`), `is_available`, `sort_order`, `version`, and soft-archive `archived_at`.
- **`menu_option_groups`**: Variant or add-on groups (`ENUM(variant, addon)`) with `is_required`, `min_selections`, `max_selections` check constraints.
- **`menu_options`**: Selectable variant/add-on options with `price_adjustment`, `is_default`, `is_available`, `sort_order`, `archived_at`.
- **`branch_menu_item_overrides`**: Per-branch nullable overrides (`price_override`, `is_available_override`, `prep_time_override_minutes`, `branch_config`) preserved across shared brand menu updates.
- **`branch_menu_option_overrides`**: Per-branch nullable overrides (`is_available_override`, `price_adjustment_override`).

## 5. Phase 4 Customer Ordering Tables (Migration `20261229_0004`)

- **`orders`**: Scoped by `(tenant_id, brand_id, branch_id)` composite FKs and global `customer_user_id`. Includes unique `order_number` (`RP-YYYYMMDD-XXXXXX`), partial unique `(customer_user_id, idempotency_key)` + `request_fingerprint` for duplicate submission protection, `order_type` (`dine_in`, `takeaway`, `delivery`), `status`, `payment_method`/`payment_status`, `Numeric(10, 2)` monetary fields with non-negative checks, venue snapshots, nullable `table_id`/`table_label` for future floor-plan/QR linking, `dine_in_info`, `delivery_address`, and `pickup_info` JSONB columns.
- **`order_items`**: Composite FK `(order_id, tenant_id) -> orders(id, tenant_id)` and `menu_item_id -> menu_items.id` (`RESTRICT`). Stores immutable snapshots of item name, description, version, base/options/unit/line prices, quantity, and notes.
- **`order_item_options`**: Composite FK `(order_item_id, tenant_id) -> order_items(id, tenant_id)` and `menu_option_id -> menu_options.id` (`RESTRICT`). Stores immutable snapshots of group name/type, option name, and price adjustment.

## 6. Phase 5 Order Lifecycle & Audit History (Migration `20261229_0005`)

- **`order_status` enum**: Updated to `placed`, `accepted`, `rejected`, `preparing`, `ready`, `out_for_delivery`, `delivered`, `completed`, `cancelled` (migrating legacy `pending -> placed`, `confirmed -> accepted`).
- **`orders` extensions**: `version` (optimistic concurrency control), `status_updated_at`, `paid_at`, `paid_by_user_id`, `served_at`, `served_by_user_id`, plus composite indexes `(tenant_id, branch_id, created_at)` and `(tenant_id, branch_id, status)`.
- **`order_status_history`**: Immutable audit log with composite FK `(order_id, tenant_id) -> orders(id, tenant_id)` storing `from_status`, `to_status`, `changed_by_user_id`, `changed_by_name_snapshot`, `changed_by_role`, `note`, and `created_at`.

## 7. Phase 6 Visual Floor Plans & Tables (Migration `20261229_0006`)

- **`floors`**: Branch-scoped floor levels (`id, tenant_id, branch_id` composite unique key) with canvas dimensions (`width`, `height`), `canvas_settings` JSONB, `display_order`, `is_active`, and soft-archive `archived_at`.
- **`dining_sections`**: Floor-scoped zones (`dining_section_type`: `indoor`, `outdoor`, `terrace`, `private_dining`, `bar`, `lounge`, `patio`, `other`) with geometry (`pos_x`, `pos_y`, `width`, `height`), `visual_props` JSONB, and soft-archive `archived_at`.
- **`dining_tables`**: Branch- and floor-scoped tables with optional `section_id` composite FK, case-insensitive partial unique index `(tenant_id, branch_id, lower(table_number)) WHERE archived_at IS NULL`, `capacity` (`1..50`), `table_shape` (`round`, `square`, `rectangle`, `oval`, `custom`), geometry + `rotation`, `operational_status_override` (`occupied`, `cleaning`, `unavailable`), and soft-archive `archived_at`.
- **`floor_plan_versions`**: Versioned branch layout snapshots (`status`: `draft`, `published`, `archived`) with unique `(tenant_id, branch_id, version_number)`, partial unique index guaranteeing a single `is_active_published` version per branch, optimistic `edit_revision`, `layout_snapshot` JSONB (floors, sections, tables, and facility elements), and `restored_from_version_id`.
- **`orders.table_id` FK**: Links existing nullable `orders.table_id` to `dining_tables(id)` with `ON DELETE RESTRICT` while retaining `table_label` snapshots so removed/archived tables preserve historical order records.

## 8. Phase 7 Reservations, QR Codes & Table Sessions (Migration `20261229_0007`)

- **`reservations`**: Tenant/brand/branch-scoped booking records (`reservation_status`: `pending`, `confirmed`, `seated`, `completed`, `cancelled`, `no_show`; `reservation_source`: `customer`, `staff`, `walk_in`), unique `reference_code`, local `reservation_date`/`start_time`/`end_time` + UTC `starts_at`/`ends_at`, `party_size` check (`1..100`), venue snapshots, lifecycle timestamps, and `version`.
- **`reservation_tables`**: Many-to-many join linking reservations to one or more `dining_tables` with composite FKs and `table_number_snapshot` / `table_capacity_snapshot` so historical reservations survive table archiving.
- **`table_qr_codes`**: Revocable QR tokens per dining table with SHA-256 `token_hash` (unique) and partial unique index guaranteeing at most one active non-revoked QR code per table.
- **`table_sessions`**: Active dine-in sessions (`table_session_status`: `open`, `closed`) with SHA-256 `session_token_hash`, TTL `expires_at`, optional `qr_code_id`/`reservation_id`, and partial unique index guaranteeing at most one `open` session per table.
- **`orders.table_session_id` FK**: Nullable link to `table_sessions` (`ON DELETE RESTRICT` + composite FK `(table_session_id, tenant_id, branch_id)`) allowing multiple QR orders in one dining session while preserving historical order integrity.

## 9. Phase 8 Inventory, Razorpay Payments & Webhook Tables (Migration `20261229_0008`)

- **`payment_status` enum**: Extended with `failed`, `refunded`, and `partially_refunded` alongside `pending_payment`, `pay_at_counter`, `pay_on_delivery`, and `paid`.
- **`branch_menu_item_inventory`**: Per-branch food-item stock tracking with composite FKs to `branches` and `menu_items`, `quantity_on_hand >= 0`, `low_stock_threshold >= 0`, configurable `unit`, `auto_disable_on_zero`, and `auto_disabled_by_stock`.
- **`inventory_adjustments`**: Immutable ledger recording every `initial_setup`, `manual_restock`, `manual_deduction`, `manual_set`, `order_deduction`, `order_restore`, and `spoilage` delta with before/after quantities and optional `order_id`.
- **`payment_transactions`**: Auditable manual & Razorpay transaction log with composite FKs to `orders` and `branches`, partial unique index on `provider_payment_id`, partial unique index guaranteeing at most one `captured` transaction per order, and refund-ready columns (`refunded_amount`, `refund_reference`, `refund_status`).
- **`payment_webhook_events`**: Idempotent audit table keyed by unique `event_id` storing signature verification result, processing status, and raw JSONB payload.

### Revenue & Lifecycle Rules
- **Stock reservation**: Deducted atomically inside `create_order` using sorted `SELECT ... FOR UPDATE` row locks; restored idempotently on cancellation, rejection, or unpaid online-order expiry.
- **Online payment gate**: `pending_online` orders stay in `placed` and are excluded from KDS incoming and kitchen transitions until verified via Razorpay HMAC-SHA256 signature or webhook (`409 online_payment_required`). Manual confirmation is blocked for `pending_online` orders.
- **Recognised paid revenue**: Sum of `total_amount` for non-cancelled/non-rejected orders with `payment_status IN ('paid', 'partially_refunded')` minus `SUM(refunded_amount)` from `payment_transactions`. Unpaid, failed, cancelled, rejected, and fully refunded orders are excluded.

## 10. Planned Domain Extensions

Future migrations will follow the same composite-key isolation pattern:
- **Subscription Billing & Advanced Reporting**: SaaS plans, shift summaries, and scheduled report exports.
