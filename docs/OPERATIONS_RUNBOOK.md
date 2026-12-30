# RestroPilot — Operations, Demo & Reliability Runbook

## 1. Demo Environment Management

When `DEMO_MODE=true` is enabled in an isolated demo environment, use the **Quick Demo Sign-In** selector on `/login` for preconfigured synthetic accounts (`@demo.restropilot.app`):

| Role | Email | Default Route |
| --- | --- | --- |
| Platform Admin | `admin@demo.restropilot.app` | `/admin/applications` |
| Restaurant Owner | `owner@demo.restropilot.app` | `/workspace` |
| Branch Manager | `manager@demo.restropilot.app` | `/workspace` |
| Kitchen Staff | `kitchen@demo.restropilot.app` | `/workspace` |
| Waiter | `waiter@demo.restropilot.app` | `/workspace` |
| Cashier | `cashier@demo.restropilot.app` | `/workspace` |
| Customer | `customer@demo.restropilot.app` | `/` |

Sample Guest QR ordering routes after seeding (across the 6 Kozhikode demo brands and 12 branches): see [MANUAL_QA_GUIDE.md](MANUAL_QA_GUIDE.md) for the full list of brands, QR URLs, and test credentials kept outside public README docs.

Commands (run from `backend/`):
```bash
# Idempotent seed (safe to run multiple times)
python -m app.cli seed-demo

# Full reset back to clean initial demo state (stop backend first; blocked in production)
python -m app.cli reset-demo

# Manual one-shot unpaid online order expiry sweep
python -m app.cli expire-unpaid-orders
```

> **Safety**: Set `DEMO_MODE=true` only in isolated demo environments. Never seed demo accounts into a production customer database. In `DEMO_MODE=true`, primary demo tenants are protected from destructive suspension/reset actions, and `reset-demo` is strictly blocked when `APP_ENV=production`.

## 2. Database Backup & Restore

### Logical Backup (`pg_dump`)
```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges \
  -f "restropilot_$(date +%Y%m%d_%H%M%S).dump"
```

### Restore Verification
```bash
createdb restropilot_restore_check
pg_restore --clean --if-exists --no-owner --no-privileges \
  -d "postgresql://.../restropilot_restore_check" restropilot_YYYYMMDD_HHMMSS.dump
alembic current
```

### AWS RDS Automated Backups
- Retain automated snapshots for at least **7 days** (enable Point-in-Time Recovery / PITR).
- Take a manual snapshot before every major Alembic migration.

## 3. Diagnosing Common Failures

| Symptom | Check | Mitigation |
| --- | --- | --- |
| Backend fails to boot in production | CloudWatch logs for `Invalid production configuration:` | Verify `DEBUG=false`, `JWT_SECRET_KEY` (>= 32 chars), explicit `CORS_ORIGINS`, and non-default Razorpay secrets. |
| `503` on `/api/v1/health` | Check DB connectivity, security group, RDS CPU/connections | Adjust `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` or inspect long-running transactions. |
| WebSocket disconnects repeatedly | Check ALB idle timeout & proxy headers | Set ALB idle timeout >= 120s; verify client reconnects and falls back to REST polling. |
| `429 rate_limit_exceeded` | Check `X-Request-ID` & `Retry-After` header | Verify `TRUST_PROXY_HEADERS=true` behind ALB/nginx so clients don't share one proxy IP bucket. |
| Razorpay webhook returns `401` | Inspect `X-Razorpay-Signature` & `RAZORPAY_WEBHOOK_SECRET` | Confirm raw body is forwarded unaltered and webhook secret matches Razorpay dashboard. |
| Unpaid online order stuck in `placed` | Query `orders` with `payment_method='pending_online' AND status='placed'` | Verify `ENABLE_BACKGROUND_SCHEDULER=true` or trigger `python -m app.cli expire-unpaid-orders`. |
