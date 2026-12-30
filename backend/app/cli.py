"""Operational CLI helpers for RestroPilot (Platform Admin, demo seeding, order expiry)."""

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.demo.seed import seed_demo_environment
from app.modules.auth.schemas import normalize_email
from app.modules.identity.models import User
from app.modules.orders.expiry import expire_stale_unpaid_online_orders


async def _create_or_promote_platform_admin(
    *,
    email: str,
    password: str,
    full_name: str,
) -> None:
    cleaned_email = normalize_email(email)
    async with AsyncSessionLocal() as session:
        existing = (
            await session.execute(select(User).where(User.email == cleaned_email))
        ).scalar_one_or_none()
        if existing is not None:
            existing.is_platform_admin = True
            existing.is_active = True
            existing.password_hash = hash_password(password)
            existing.full_name = full_name.strip()
            await session.commit()
            print(f"Updated existing user '{cleaned_email}' as Platform Admin.")
        else:
            session.add(
                User(
                    email=cleaned_email,
                    password_hash=hash_password(password),
                    full_name=full_name.strip(),
                    is_active=True,
                    is_platform_admin=True,
                )
            )
            await session.commit()
            print(f"Created Platform Admin account '{cleaned_email}'.")
    await engine.dispose()


async def _run_demo_seed(*, reset: bool) -> None:
    async with AsyncSessionLocal() as session:
        result = await seed_demo_environment(session, reset=reset)
        print(f"Demo seed result: {result}")
    await engine.dispose()


async def _run_expire_unpaid() -> None:
    async with AsyncSessionLocal() as session:
        count = await expire_stale_unpaid_online_orders(session)
        print(f"Expired {count} stale unpaid online order(s).")
    await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RestroPilot backend CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    admin_parser = subparsers.add_parser(
        "create-platform-admin",
        help="Create or promote a global Platform Admin account.",
    )
    admin_parser.add_argument("--email", required=True, help="Admin email address")
    admin_parser.add_argument("--password", required=True, help="Admin password (8-72 chars)")
    admin_parser.add_argument("--full-name", required=True, help="Admin display name")

    subparsers.add_parser("seed-demo", help="Seed deterministic demo data (idempotent).")
    subparsers.add_parser("reset-demo", help="Truncate DB and re-seed deterministic demo data.")
    subparsers.add_parser(
        "expire-unpaid-orders",
        help="One-shot sweep cancelling stale unpaid online orders and restoring inventory.",
    )

    args = parser.parse_args(argv)
    if args.command == "create-platform-admin":
        if len(args.password) < 8 or len(args.password.encode("utf-8")) > 72:
            print("Error: password must be 8 to 72 UTF-8 bytes.", file=sys.stderr)
            return 1
        asyncio.run(
            _create_or_promote_platform_admin(
                email=args.email,
                password=args.password,
                full_name=args.full_name,
            )
        )
        return 0
    if args.command == "seed-demo":
        asyncio.run(_run_demo_seed(reset=False))
        return 0
    if args.command == "reset-demo":
        asyncio.run(_run_demo_seed(reset=True))
        return 0
    if args.command == "expire-unpaid-orders":
        asyncio.run(_run_expire_unpaid())
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
