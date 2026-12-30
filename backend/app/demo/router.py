from fastapi import APIRouter

from app.core.config import get_settings
from app.demo.seed import DEMO_ACCOUNTS, DEMO_OWNER_ACCOUNTS, DEMO_QR_TOKENS

demo_router = APIRouter(prefix="/demo", tags=["Demo"])


@demo_router.get("/info")
async def get_demo_info() -> dict:
    """Expose demo login shortcuts and sample QR links strictly when DEMO_MODE=true."""
    settings = get_settings()
    if not settings.demo_mode:
        return {
            "demo_mode": False,
            "notice": None,
            "accounts": [],
            "owner_accounts": [],
            "sample_qr_paths": [],
        }

    return {
        "demo_mode": True,
        "notice": (
            "Demo Environment — Kozhikode multi-restaurant showcase with synthetic data "
            "and mock Razorpay checkout."
        ),
        "accounts": DEMO_ACCOUNTS,
        "owner_accounts": DEMO_OWNER_ACCOUNTS,
        "sample_qr_paths": [
            {"table": tbl, "path": f"/dine/{tok}"} for tbl, tok in DEMO_QR_TOKENS.items()
        ],
    }
