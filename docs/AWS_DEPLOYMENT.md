# RestroPilot — AWS Deployment Architecture (Prepared, Not Provisioned)

> **Status**: Blueprint and task definitions are ready. **No paid AWS resources have been deployed.**

## Recommended Cost-Conscious Architecture

**ECS Fargate + Application Load Balancer (ALB)** is chosen over App Runner for the backend specifically because ALB natively supports long-lived **WebSocket connections** (`/api/v1/ws/...`) for KDS, Live Floor Operations, and real-time order tracking without idle-connection drops.

```text
Users (Browser / Mobile QR)
   ├── Static SPA ──► Amazon CloudFront (HTTPS) ──► Private S3 Bucket (dist/)
   └── REST + WS  ──► Route 53 (HTTPS / ACM) ──► ALB (idle timeout 120s)
                                                   └──► ECS Fargate (backend:8000)
                                                          ├──► RDS PostgreSQL 16 (private subnet)
                                                          ├──► AWS Secrets Manager
                                                          ├──► S3 (future image uploads)
                                                          └──► CloudWatch Logs (JSON)
```

## Components & Approximate Starting Cost (Single-AZ Portfolio/Staging)

| Component | Spec | Est. Monthly Cost (USD) |
| --- | --- | --- |
| Frontend: S3 + CloudFront | Static build (`dist/`), free tier friendly | ~$1 – $3 |
| Backend: ECS Fargate | 0.5 vCPU, 1 GB RAM (1 task) | ~$18 |
| Load Balancer: ALB | HTTPS listener (ACM cert), 120s idle timeout | ~$18 – $22 |
| Database: RDS PostgreSQL 16 | `db.t4g.micro` (20 GB gp3, automated backups) | ~$15 – $18 |
| Secrets Manager + CloudWatch | 1 secret bundle + JSON logs (14-day retention) | ~$1 – $3 |
| **Total (Dev/Demo)** | | **~$53 – $64 / month** |

*(For high-availability production, enable Multi-AZ RDS and run >= 2 Fargate tasks; note the in-process WebSocket broker should move to a shared pub/sub layer when scaling past 1 backend task.)*

## Deployment Checklist (Run After Explicit Approval)

1. **Secrets**: Create AWS Secrets Manager secret `restropilot/prod` containing `DATABASE_URL`, `JWT_SECRET_KEY` (32+ random bytes), `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`.
2. **Database**: Provision RDS PostgreSQL 16 in private subnets; enable automated daily backups (7-day retention) and deletion protection.
3. **ECR**: Push image built from `backend/Dockerfile`.
4. **Migrations**: Run a one-off ECS task executing `alembic upgrade head` before starting/updating service tasks.
5. **Backend Service**: Register [ecs-task-definition.json](../deploy/aws/ecs-task-definition.json), attach ALB target group with health check `/api/v1/health/live` and deregistration delay 30s. Set ALB **idle timeout to 120s** for WebSockets.
6. **Frontend**: Build with `VITE_API_BASE_URL=https://api.yourdomain.com/api/v1 npm run build`, sync `frontend/dist/` to S3, configure CloudFront SPA fallback (`403/404 -> /index.html` with `200`), and invalidate cache.
7. **Post-deploy verification**: Check `/api/v1/health` (DB latency), confirm security headers, run a Razorpay test-mode webhook ping, and verify WebSocket upgrades.
