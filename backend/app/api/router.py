from fastapi import APIRouter

from app.demo.router import demo_router
from app.modules.analytics.router import admin_analytics_router, tenant_analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.floor_plans.router import floor_plan_router
from app.modules.health.router import router as health_router
from app.modules.inventory.router import inventory_router
from app.modules.menus.router import branch_menu_router, brand_menu_router, public_menu_router
from app.modules.onboarding.router import admin_router as admin_onboarding_router
from app.modules.onboarding.router import router as onboarding_router
from app.modules.orders.router import (
    branch_orders_router,
    customer_orders_router,
    public_orders_router,
)
from app.modules.orders.ws import ws_router
from app.modules.payments.router import (
    branch_payments_router,
    customer_payments_router,
    webhooks_router,
)
from app.modules.qr_ordering.router import branch_qr_router, public_qr_router
from app.modules.reservations.router import (
    branch_reservations_router,
    customer_reservations_router,
    public_reservations_router,
)
from app.modules.staff.router import public_router as invitations_router
from app.modules.staff.router import tenant_router as staff_tenant_router
from app.modules.tenants.router import public_router as public_tenants_router
from app.modules.tenants.router import router as tenants_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(demo_router)
api_router.include_router(auth_router)
api_router.include_router(onboarding_router)
api_router.include_router(admin_onboarding_router)
api_router.include_router(tenants_router)
api_router.include_router(staff_tenant_router)
api_router.include_router(invitations_router)
api_router.include_router(brand_menu_router)
api_router.include_router(branch_menu_router)
api_router.include_router(public_tenants_router)
api_router.include_router(public_menu_router)
api_router.include_router(public_orders_router)
api_router.include_router(customer_orders_router)
api_router.include_router(branch_orders_router)
api_router.include_router(floor_plan_router)
api_router.include_router(public_reservations_router)
api_router.include_router(customer_reservations_router)
api_router.include_router(branch_reservations_router)
api_router.include_router(public_qr_router)
api_router.include_router(branch_qr_router)
api_router.include_router(inventory_router)
api_router.include_router(customer_payments_router)
api_router.include_router(branch_payments_router)
api_router.include_router(webhooks_router)
api_router.include_router(tenant_analytics_router)
api_router.include_router(admin_analytics_router)
api_router.include_router(ws_router)
