# RestroPilot — Product Specification

## 1. Product Vision

**RestroPilot** is a multi-tenant restaurant management and online ordering platform that enables restaurant businesses of any size—from single-location outlets to multi-brand hospitality groups—to operate dine-in, takeaway, and online ordering workflows from a unified platform while giving customers one global account across all participating restaurants.

## 2. Core Entities & Domain Hierarchy

1. **Tenant (Restaurant Business)**: The top-level commercial and data-isolation boundary (e.g., *Apex Hospitality Group*).
2. **Brand**: A customer-facing culinary brand operated by a tenant (e.g., *Ember Grill*, *Nori House*). A tenant may run one or multiple brands.
3. **Branch**: A physical or virtual kitchen/storefront belonging to a specific brand and tenant, with its own timezone, operating hours, menus/availability, tables, and live order queue.
4. **Global User Account**: A single platform-wide account (`users`) that allows a customer to order from any participating brand or branch without re-registering. The same identity can also be assigned staff roles at one or more restaurants.

## 3. Roles & Permissions

### Platform Scope (Global)
| Role | Scope | Core Responsibilities |
| --- | --- | --- |
| **Platform Admin** | Global | Tenant onboarding/suspension, platform health and oversight, support operations. Strictly separate from restaurant staff roles. |
| **Customer** | Global | Browse brands/branches, place online orders, track order status, manage profile and order history. |

### Restaurant Scope (Tenant / Branch)
| Role | Typical Scope | Core Responsibilities |
| --- | --- | --- |
| **Owner** | Tenant-wide | Full control over brands, branches, staff memberships, menus, pricing, and reporting. |
| **Manager** | Tenant or Branch | Day-to-day operations, menu availability, staff scheduling/assignments, order overrides, refunds/voids, branch reports. |
| **Kitchen Staff** | Branch | View incoming kitchen tickets, update preparation status (`accepted` → `preparing` → `ready`), mark item availability. |
| **Waiter** | Branch | Manage dine-in tables, create/modify table orders, deliver ready orders, coordinate with kitchen and cashier. |
| **Cashier** | Branch | Manage billing, split checks, record payment settlement, close orders, shift summaries. |

## 4. Core Functional Scope (Planned Phases)

- **Tenant, Brand & Branch Management**: Provisioning tenants, managing brands, branch metadata, operating hours, and service modes (dine-in, pickup, delivery).
- **Identity, Auth & RBAC**: JWT authentication, global customer registration/login, tenant-scoped staff invitations, and branch-aware role authorization.
- **Catalog & Menu Management**: Brand-level menus with branch-level price/availability overrides, categories, modifiers/add-ons, and dietary tags.
- **Order Lifecycle & Operations**: Online ordering cart & checkout, dine-in table ordering, order state machine, and Kitchen Display System (KDS) updates (upgraded to WebSockets in a later phase).
- **Billing & Reporting**: Order totals, tax/service charge rules, manual payment recording initially, and tenant/branch operational dashboards.

## 5. Non-Goals for Foundation Phase

To keep the initial foundation lean and verifiable, the following are explicitly deferred:
- Redis caching or message brokers
- Cloud storage / AWS integrations
- Payment gateway integrations
- AI/ML recommendations or assistants
- WebSocket real-time push infrastructure (REST first; WebSockets introduced in the live operations phase)
