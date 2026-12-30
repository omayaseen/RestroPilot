# RestroPilot — Manual QA & Local Testing Guide

This guide covers the complete **Kozhikode/Calicut multi-restaurant demo ecosystem** (6 brands, 12 branches, 132 menu items, 15 floors, 191 tables), the **White + Dark Blue** UI design system, **collapsible sidebar workspace**, **POS terminal**, **customer-first marketplace**, and **account-free Guest QR table ordering**.

---

## 1. Local Environment & URLs

RestroPilot runs on its own dedicated local PostgreSQL 19 cluster (`.pgdata` on port `5433`) and backend port `8001` so it **never** interferes with other local services (port `8000`) or system PostgreSQL (port `5432`).

| Resource | URL |
| --- | --- |
| **Frontend (Customer Marketplace)** | http://localhost:5173 |
| **Backend API** | http://127.0.0.1:8001 |
| **Swagger / OpenAPI Docs** | http://127.0.0.1:8001/docs |
| **API Health & DB Readiness** | http://127.0.0.1:8001/api/v1/health |
| **Demo Info (API)** | http://127.0.0.1:8001/api/v1/demo/info |
| **Login (Customer & Staff tabs)** | http://localhost:5173/login |
| **Customer Registration** | http://localhost:5173/register |
| **Customer Profile** | http://localhost:5173/profile |
| **Owner Restaurant Onboarding** | http://localhost:5173/register-owner |
| **Restaurant Staff Workspace** | http://localhost:5173/workspace |
| **Platform Admin Console** | http://localhost:5173/admin/applications |
| **Cart / Checkout** | http://localhost:5173/checkout |
| **Order History** | http://localhost:5173/orders |
| **Customer Reservations** | http://localhost:5173/reservations |

### Seeded Kozhikode Brands & Branches (Currency: INR `₹`, `Asia/Kolkata`)

| Brand | Marketplace URL | Branches (Floors / Tables) | Concept |
| --- | --- | --- | --- |
| **Malabar Spice Pavilion** | `/restaurants/malabar-spice-pavilion` | Beach Road Flagship (2f / 25t), Hilite Bypass Pavilion (1f / 15t) | Premium Malabar Dum & Coastal Seafood |
| **Tharavadu Oottupura** | `/restaurants/tharavadu-oottupura` | Nadakkavu Heritage House (1f / 15t), West Hill Courtyard (1f / 15t) | Traditional Kerala Sadya & Homestyle |
| **Qasr Al Mandi & Grills** | `/restaurants/qasr-al-mandi` | Mavoor Road Royal Hall (2f / 23t), Thondayad Grill House (1f / 15t) | Arabian Mandi, Charcoal Grills & Mezzeh |
| **Beypore Bay Family Kitchen** | `/restaurants/beypore-bay` | Palayam Harbour Hall (2f / 22t), Medical College Branch (1f / 15t) | Multi-Cuisine Family Restaurant |
| **Kozhikode Roastery & Bakehouse** | `/restaurants/kozhikode-roastery` | Beachfront Cafe (1f / 10t), Kotooli Roastery (1f / 10t) | Specialty Coffee, Bakery & Brunch |
| **Spice Silk Wok & Dimsum** | `/restaurants/spice-silk-wok` | Pottammal Wok Bar (1f / 13t), Mankavu Express (1f / 13t) | Chinese, Thai & Asian Comfort |

*Plus **1 pending restaurant application** for Platform Admin QA: **Kallai River Kitchen**.*

### Sample Guest QR Table Ordering URLs (No Sign-In Required)

| Table | URL |
| --- | --- |
| **MSP Beach Road — T1** | http://localhost:5173/dine/demo_qr_msp_t1 |
| **MSP Beach Road — T2** | http://localhost:5173/dine/demo_qr_msp_t2 |
| **MSP Beach Road — T3** | http://localhost:5173/dine/demo_qr_msp_t3 |
| **MSP Beach Road — T4** | http://localhost:5173/dine/demo_qr_msp_t4 |
| **Tharavadu Nadakkavu — K1** | http://localhost:5173/dine/demo_qr_to_k1 |
| **Qasr Al Mandi Mavoor — M1** | http://localhost:5173/dine/demo_qr_qam_m1 |
| **Kozhikode Roastery Beachfront — C1** | http://localhost:5173/dine/demo_qr_krb_c1 |
| **Spice Silk Wok Pottammal — S1** | http://localhost:5173/dine/demo_qr_ssw_s1 |

*(All 191 dining tables across all 12 branches have active QR codes viewable under Workspace → QR Management.)*

---

## 2. Starting, Seeding & Resetting (Preserving Production Safety)

```bash
cd ~/Documents/RestroPilot
./scripts/start-local.sh            # Safe start (keeps existing .pgdata)
./scripts/start-local.sh --restart  # Restart RestroPilot backend/frontend only
./scripts/stop-local.sh             # Stop RestroPilot cleanly (keeps .pgdata)
```

**Idempotent seed** (safe to re-run; returns `already_seeded` if already populated):
```bash
cd ~/Documents/RestroPilot/backend
DATABASE_URL="postgresql+asyncpg://restropilot:restropilot_dev_password@127.0.0.1:5433/restropilot" \
  DEMO_MODE=true .venv/bin/python -m app.cli seed-demo
```

**Full deterministic reset & reseed** (stop the backend on `8001` first to avoid active DB transaction locks on `TRUNCATE`; strictly blocked outside dev/demo/test and always blocked when `APP_ENV=production`):
```bash
cd ~/Documents/RestroPilot/backend
DATABASE_URL="postgresql+asyncpg://restropilot:restropilot_dev_password@127.0.0.1:5433/restropilot" \
  DEMO_MODE=true .venv/bin/python -m app.cli reset-demo
```

---

## 3. Demo Accounts

There are **93 seeded users** total (`1` Platform Admin, `6` Owners, `12` Managers including multi-branch managers, `16` Kitchen Staff, `16` Waiters, `10` Cashiers, `32` Customers). Quick Demo Sign-In buttons appear at `/login` strictly when `DEMO_MODE=true`, including a **Switch Brand Owner** chip strip for all 6 Kozhikode brands. For local manual login, use Quick Demo Sign-In or reference `DEMO_PASSWORD` in `backend/app/demo/seed.py`.

### Flagship 7-Role Quick Demo Accounts

| Role | Email | Post-Login Destination |
| --- | --- | --- |
| **Platform Admin** | `admin@demo.restropilot.app` | `/admin/applications` |
| **Restaurant Owner (MSP)** | `owner@demo.restropilot.app` | `/workspace` (Overview Dashboard) |
| **Branch Manager (MSP)** | `manager@demo.restropilot.app` | `/workspace` (Overview Dashboard) |
| **Kitchen Staff (MSP)** | `kitchen@demo.restropilot.app` | `/workspace` (Kitchen Display) |
| **Waiter (MSP)** | `waiter@demo.restropilot.app` | `/workspace` (Live Floor) |
| **Cashier (MSP)** | `cashier@demo.restropilot.app` | `/workspace` (POS Terminal) |
| **Customer** | `customer@demo.restropilot.app` | `/` (Marketplace, or checkout redirect) |

### All 6 Brand Owner Accounts

| Brand | Email |
| --- | --- |
| **Malabar Spice Pavilion** | `owner@demo.restropilot.app` |
| **Tharavadu Oottupura** | `owner.tharavadu@demo.restropilot.app` |
| **Qasr Al Mandi & Grills** | `owner.mandi@demo.restropilot.app` |
| **Beypore Bay Family Kitchen** | `owner.beypore@demo.restropilot.app` |
| **Kozhikode Roastery & Bakehouse** | `owner.roastery@demo.restropilot.app` |
| **Spice Silk Wok & Dimsum** | `owner.spicesilk@demo.restropilot.app` |

*(Additional seeded users follow deterministic patterns: `manager2..12@`, `kitchen2..16@`, `waiter2..16@`, `cashier2..10@`, `customer2..32@demo.restropilot.app` — all sharing the local synthetic demo password configured in `backend/app/demo/seed.py`.)*

---

## 4. Seeded Operational Dataset Summary

- **6 approved brands + 1 pending application (`Kallai River Kitchen`)** across **12 branches** (`INR`, `Asia/Kolkata`).
- **29 categories**, **132 menu items**, **64 option groups**, **202 options**, and **12 secondary-branch price overrides**.
- **92 unique local images** (`87` dish-matched Wikimedia/Wikipedia JPEGs in `frontend/public/images/demo/` + `5` local editorial plates in `frontend/public/images/`).
- **15 floors**, **42 dining sections**, **191 non-overlapping tables**, **18 floor plan versions** (12 published v1 + 6 flagship draft v2s).
- **191 active QR codes** and **12 open table sessions**.
- **36 reservations** (6 each of `pending`, `confirmed`, `seated`, `completed`, `cancelled`, `no_show`).
- **120 orders** spanning 14 days + active today (`48` dine-in including `12` Guest QR orders, `48` takeaway, `24` delivery; `72` paid, `24` pay_at_counter, `12` failed, `12` refunded).
- **96 payment transactions** (`72` captured, `12` failed, `12` refunded).
- **72 tracked inventory items** (`12` low stock, `6` out-of-stock auto-disabled) with **144 adjustment ledger entries**.

---

## 5. Manual QA Checklist

### A. Customer & Guest Ordering
- [ ] Visit `/` signed out → White + Dark Blue (`#1E3A8A`) theme, all 6 Kozhikode restaurant cards and cover photos loaded, search (`"Mandi"`, `"Biryani"`) and cuisine filters work.
- [ ] Open **Malabar Spice Pavilion** → switch between Beach Road Flagship and Hilite Bypass Pavilion → confirm branch-specific price overrides in `₹` and variant/add-on modal.
- [ ] Add an item to cart → visit `/checkout` → confirm **"Sign in to confirm your order"** gate appears; sign in as `customer@demo.restropilot.app` → confirm cart is preserved.
- [ ] Complete Takeaway checkout + Mock Razorpay **Simulate Success** → green **Paid** badge, timeline, Payment History, and `/profile`.
- [ ] Sign out completely and visit `/dine/demo_qr_msp_t3` → confirm Table `T3` + **"No sign-in required"** badge → place an order with guest name only → place a second order in the same active table session.

### B. Owner, Multi-Floor Plans & Staff Roles
- [ ] Sign in as **Owner** (`owner@demo.restropilot.app`) → Overview Dashboard shows live `₹` KPIs, revenue chart, popular items, reservations, and low-stock alerts.
- [ ] Open **Live Floor** → toggle between **Ground Floor** and **First Floor** (Majlis & PDR); inspect occupied/reserved/available states and architectural zones.
- [ ] Open **Floor Plans** → inspect published v1 layout and Seasonal Seating Draft v2.
- [ ] Check **Reservations** (all 6 statuses), **QR Management**, **Inventory** (healthy/low/OOS), **Payments**, **Analytics & Reports** (`₹` + CSV export), and **POS Terminal**.
- [ ] Sign in as **Kitchen Staff** → confirm Guest QR orders appear in KDS; advance through Preparing → Ready.
- [ ] Sign in as **Waiter** and **Cashier** → verify role-default tabs and restricted sidebar navigation.
- [ ] Use **Switch Brand Owner** at `/login` to sign in as `owner.tharavadu@demo.restropilot.app` → confirm strict isolation (sees **Tharavadu Oottupura** only, not Malabar Spice Pavilion).

### C. Platform Admin
- [ ] Sign in as **Platform Admin** (`admin@demo.restropilot.app`).
- [ ] Confirm **Kallai River Kitchen** is `pending` and all 6 Kozhikode demo tenants are `approved` and protected from suspension when `DEMO_MODE=true`.
- [ ] Check **Platform Analytics** across all 6 restaurants and 12 branches.

### D. Responsive & Accessibility
- [ ] Test at `1440×900`, `1280×800`, `768×1024`, and `390×844`.
- [ ] Verify mobile hamburger nav (customer), slide-over sidebar drawer (workspace), 0 horizontal overflow, crisp focus rings, and 0 console/network errors.

---

## 6. Known Limitations / Deferred Items
- **Mock Razorpay by default** (`RAZORPAY_MODE=mock`).
- **In-process WebSocket broker & rate limiter** (no Redis required for local/single-instance deployments).
- **Email password recovery** not enabled yet (documented inline on the Login page).
- **Docker daemon**: not running locally; Compose files validated and CI configured in `.github/workflows/ci.yml`.
- **AWS deployment**: blueprints prepared in `deploy/aws/` and `docs/AWS_DEPLOYMENT.md`, not deployed.
