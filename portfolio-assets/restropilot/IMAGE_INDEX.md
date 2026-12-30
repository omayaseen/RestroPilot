# RestroPilot — Portfolio Image Index

All screenshots in this folder are genuine PNG captures from the running RestroPilot application backed by its seeded synthetic Kozhikode demo dataset—no recreated mockups, no error banners, no loading skeletons, and no leaked credentials or tokens.

> **Capture Resolution Note**: Desktop views were captured at a `1440×900` browser viewport (exported by the browser capture tool at `1024×640` PNG). Mobile views were captured at a `390×844` viewport (exported at `473×1024` PNG). `hero.png` is cleanly cropped at native width to `1024×576` (`16:9`) with the demo top strip trimmed off.

---

## Cover Image

| File | Resolution | Size | What It Shows | Recommended Portfolio Usage |
| --- | :---: | :---: | --- | --- |
| `hero.png` | `1024×576` (16:9) | `297 KB` | Customer marketplace top view — RestroPilot navigation, hero headline, food imagery cards, search bar, cuisine chips, and featured restaurants (demo banner cropped out). | Primary project card thumbnail, case-study hero banner, Open Graph preview image. |

---

## Desktop Screenshots (`screenshots/` — 9 images)

| File | Resolution | View / Role | What It Shows | Recommended Portfolio Usage |
| --- | :---: | --- | --- | --- |
| `screenshots/01-customer-marketplace.png` | `1024×640` | Public `/` (Signed out) | Full customer marketplace hero, search/city selector, cuisine/order-type/open-now filters, and Featured Restaurants cards. | Customer experience section or landing-page carousel slide. |
| `screenshots/02-restaurant-menu-customization.png` | `1024×640` | `/restaurants/malabar-spice-pavilion` | Centered **Malabar Chicken Biryani** customization modal over the blurred branch menu, showing dish photo, required Portion Size selector, optional Add-ons, special instructions, and live total button. | Highlighting rich ordering UX and variant/add-on validation. |
| `screenshots/03-guest-qr-ordering.png` | `1024×640` | `/dine/demo_qr_msp_t1` (Signed out) | Account-free Guest QR ordering view verified to **Malabar Spice Pavilion — Table T1** (*Beach Road Flagship*, Seats 4) with the *"No sign-in required"* badge and Dum Biryani menu grid. | Key differentiator card explaining revocable QR table sessions. |
| `screenshots/04-owner-dashboard-analytics.png` | `1024×640` | `/workspace` (Restaurant Owner) | Overview Dashboard with `Live WS` badge, 4 KPI cards (`₹5975.75` Paid Revenue, `18` orders, `4 / 25` occupancy, `2` low-stock alerts), quick-action pills, **Paid Revenue Trend** gradient bar chart, and **Popular Dishes**. | Strongest SaaS dashboard screenshot; great secondary hero or analytics showcase. |
| `screenshots/05-floor-plan-designer.png` | `1024×640` | `/workspace` → Floor Plans (Owner) | Interactive Visual Floor Plan Designer canvas (`Ground Floor`, `Malabar Kitchen`, `Sulaimani Counter`, tables `T1`–`T9`), toolbar (shapes, facilities, undo/redo, zoom, grid/snap), draft/publish controls, and Properties panel. | Architecture / complex interactive UI highlight. |
| `screenshots/06-live-floor-operations.png` | `1024×640` | `/workspace` → Live Floor (Owner / Waiter) | Read-only Live Floor Operations map displaying real-time table counts (`Available 21`, `Occupied 4`), table badges, active status rings, and Table Inspector panel. | Real-time operations & WebSocket state visualization. |
| `screenshots/07-kitchen-display-system.png` | `1024×640` | `/workspace` → Kitchen Display (Kitchen Staff) | Dedicated KDS with populated `Incoming (2)`, `Preparing (3)`, and `Ready (1)` columns, elapsed/delayed badges, item customizations, and role-specific action buttons. | Real-time kitchen workflow showcase. |
| `screenshots/08-cashier-pos-billing.png` | `1024×640` | `/workspace` → POS Terminal (Cashier) | Cashier POS Terminal featuring photo menu grid, category pills, Dine-in/Takeaway/Delivery tabs, table selector, and live local POS Ticket (`INR 735.00`, Cash / Card at Counter). | Point-of-sale and billing operations slide. |
| `screenshots/09-platform-admin-console.png` | `1024×640` | `/admin/applications` → Platform Analytics (Platform Admin) | Global Platform Admin console summarizing `6` active restaurants, `1` pending / `6` approved applications, `12` branches, `128` orders, `₹42478.00` paid revenue, `77` payment transactions, and Restaurant Activity table. | Multi-tenant governance & platform-wide analytics slide. |

---

## Mobile Screenshots (`mobile/` — 4 images)

| File | Resolution | View / Role | What It Shows | Recommended Portfolio Usage |
| --- | :---: | --- | --- | --- |
| `mobile/01-mobile-marketplace.png` | `473×1024` | Public `/` (`390×844` viewport) | Mobile customer marketplace hero, search/city bar, scrollable cuisine filters, and Featured Restaurants preview. | Responsive mobile mockup frame #1. |
| `mobile/02-mobile-guest-qr-ordering.png` | `473×1024` | `/dine/demo_qr_msp_t1` (`390×844` viewport) | Real phone-sized Guest QR table ordering screen for **Malabar Spice Pavilion — Table T1** with *"No sign-in required"* badge and dish cards. | Primary mobile QR ordering showcase frame. |
| `mobile/03-mobile-customer-order-tracking.png` | `473×1024` | `/orders/:id` (Customer, `390×844` viewport) | Live order tracking detail for order `RP-20261230-93A449` showing `Live Updates`, `Ready`, and `Paid` badges, Order Progress Timeline (`Placed → Accepted → Preparing → Ready`), itemized totals (`INR 315.00`), and Payment History (`MANUAL captured`). | Real-time customer tracking mobile mockup frame. |
| `mobile/04-mobile-owner-dashboard.png` | `473×1024` | `/workspace` (Owner, `390×844` viewport) | Mobile-responsive Owner Overview Dashboard with closed slide-over drawer, `Live WS` pill, branch selector, date filter, and stacked KPI cards with zero horizontal overflow. | Proof of responsive staff/owner dashboard design. |
