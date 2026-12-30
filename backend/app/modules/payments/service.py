import hashlib
import json
import math
import secrets
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import TenantContext
from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.realtime import realtime_broker
from app.modules.identity.models import User
from app.modules.orders.models import (
    Order,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.orders.service import _hydrate_order_detail
from app.modules.payments.models import (
    PaymentProvider,
    PaymentTransaction,
    PaymentTransactionStatus,
    PaymentWebhookEvent,
)
from app.modules.payments.razorpay_client import (
    compute_payment_signature,
    create_razorpay_order,
    verify_payment_signature,
    verify_webhook_signature,
)
from app.modules.payments.schemas import (
    PaginatedPaymentsResponse,
    PaymentTransactionResponse,
    RazorpayFailRequest,
    RazorpayOrderCreateResponse,
    RazorpayVerifyRequest,
    WebhookAckResponse,
)


def _to_paise(amount: Decimal) -> int:
    return int((amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


async def create_razorpay_order_for_customer(
    db: AsyncSession,
    *,
    customer: User,
    order_id: UUID,
) -> RazorpayOrderCreateResponse:
    settings = get_settings()
    order = (
        await db.execute(
            select(Order)
            .where(Order.id == order_id, Order.customer_user_id == customer.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")
    if order.payment_method != PaymentMethod.PENDING_ONLINE:
        raise BadRequestError(
            "Online Razorpay checkout is only available for pending_online orders",
            code="invalid_payment_method",
        )
    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("This order has already been paid", code="already_paid")
    if order.status in (OrderStatus.CANCELLED, OrderStatus.REJECTED):
        raise ConflictError(
            f"Cannot pay for an order in '{order.status.value}' status",
            code="invalid_order_state",
        )

    # Reuse an existing open CREATED transaction if present so retries don't spam orders
    existing_tx = (
        await db.execute(
            select(PaymentTransaction)
            .where(
                PaymentTransaction.order_id == order.id,
                PaymentTransaction.provider == PaymentProvider.RAZORPAY,
                PaymentTransaction.status == PaymentTransactionStatus.CREATED,
            )
            .order_by(PaymentTransaction.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing_tx is not None and existing_tx.provider_order_id:
        return RazorpayOrderCreateResponse(
            transaction_id=existing_tx.id,
            order_id=order.id,
            order_number=order.order_number,
            razorpay_order_id=existing_tx.provider_order_id,
            key_id=settings.razorpay_key_id,
            amount_paise=_to_paise(existing_tx.amount),
            amount=existing_tx.amount,
            currency_code=existing_tx.currency_code,
            mode=settings.razorpay_mode,
        )

    amount_paise = _to_paise(order.total_amount)
    rzp_order = await create_razorpay_order(
        amount_paise=amount_paise,
        currency=order.currency_code,
        receipt=order.order_number,
        notes={
            "order_id": str(order.id),
            "tenant_id": str(order.tenant_id),
            "branch_id": str(order.branch_id),
        },
    )

    tx = PaymentTransaction(
        tenant_id=order.tenant_id,
        branch_id=order.branch_id,
        order_id=order.id,
        customer_user_id=customer.id,
        provider=PaymentProvider.RAZORPAY,
        payment_method=order.payment_method,
        status=PaymentTransactionStatus.CREATED,
        amount=order.total_amount,
        currency_code=order.currency_code,
        provider_order_id=str(rzp_order["id"]),
        provider_payload=rzp_order,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)

    return RazorpayOrderCreateResponse(
        transaction_id=tx.id,
        order_id=order.id,
        order_number=order.order_number,
        razorpay_order_id=str(rzp_order["id"]),
        key_id=settings.razorpay_key_id,
        amount_paise=amount_paise,
        amount=tx.amount,
        currency_code=tx.currency_code,
        mode=settings.razorpay_mode,
    )


async def _mark_order_captured(
    db: AsyncSession,
    *,
    order: Order,
    tx: PaymentTransaction,
    provider_payment_id: str,
    signature: str | None,
    verified_by_user_id: UUID | None,
    actor_name: str,
    note: str,
) -> None:
    now = datetime.now(UTC)
    tx.status = PaymentTransactionStatus.CAPTURED
    tx.provider_payment_id = provider_payment_id
    if signature:
        tx.provider_signature = signature
    tx.verified_at = now
    tx.verified_by_user_id = verified_by_user_id

    order.payment_status = PaymentStatus.PAID
    order.paid_at = now
    order.paid_by_user_id = verified_by_user_id
    order.version += 1

    db.add(
        OrderStatusHistory(
            tenant_id=order.tenant_id,
            order_id=order.id,
            from_status=order.status,
            to_status=order.status,
            changed_by_user_id=verified_by_user_id,
            changed_by_name_snapshot=actor_name,
            changed_by_role="payment",
            note=note,
            created_at=now,
        )
    )


async def verify_razorpay_payment_for_customer(
    db: AsyncSession,
    *,
    customer: User,
    order_id: UUID,
    payload: RazorpayVerifyRequest,
) -> PaymentTransactionResponse:
    settings = get_settings()
    order = (
        await db.execute(
            select(Order)
            .where(Order.id == order_id, Order.customer_user_id == customer.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")

    tx = (
        await db.execute(
            select(PaymentTransaction)
            .where(
                PaymentTransaction.order_id == order.id,
                PaymentTransaction.provider_order_id == payload.razorpay_order_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if tx is None:
        raise NotFoundError("Payment transaction not found for order", code="payment_not_found")

    # Idempotent replay if already captured with same payment ID
    if (
        tx.status == PaymentTransactionStatus.CAPTURED
        and tx.provider_payment_id == payload.razorpay_payment_id
    ):
        return PaymentTransactionResponse.model_validate(tx)

    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("Order is already paid", code="already_paid")

    if not verify_payment_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        settings.razorpay_key_secret,
    ):
        tx.status = PaymentTransactionStatus.FAILED
        tx.failure_code = "INVALID_SIGNATURE"
        tx.failure_reason = "Razorpay signature verification failed"
        order.payment_status = PaymentStatus.FAILED
        await db.commit()
        await db.refresh(tx)
        raise BadRequestError(
            "Invalid Razorpay payment signature",
            code="invalid_payment_signature",
        )

    await _mark_order_captured(
        db,
        order=order,
        tx=tx,
        provider_payment_id=payload.razorpay_payment_id,
        signature=payload.razorpay_signature,
        verified_by_user_id=customer.id,
        actor_name=customer.full_name,
        note=f"Razorpay payment verified ({payload.razorpay_payment_id})",
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "Duplicate payment detected for this order or payment ID",
            code="duplicate_payment",
        ) from exc

    await db.refresh(tx)
    await db.refresh(order)
    detail = await _hydrate_order_detail(db, order)
    await realtime_broker.broadcast_order_event("order.payment_confirmed", detail)
    await realtime_broker.broadcast_branch_event(
        tenant_id=order.tenant_id,
        branch_id=order.branch_id,
        event="payment.captured",
        data={
            "order_id": str(order.id),
            "order_number": order.order_number,
            "payment_transaction_id": str(tx.id),
            "provider_payment_id": tx.provider_payment_id,
            "amount": str(tx.amount),
            "currency_code": tx.currency_code,
        },
    )
    return PaymentTransactionResponse.model_validate(tx)


async def simulate_mock_razorpay_checkout(
    db: AsyncSession,
    *,
    customer: User,
    order_id: UUID,
    razorpay_order_id: str,
    succeed: bool,
) -> PaymentTransactionResponse:
    settings = get_settings()
    if settings.razorpay_mode != "mock":
        raise ForbiddenError(
            "Mock payment simulation is only available when RAZORPAY_MODE=mock",
            code="mock_disabled",
        )
    if not succeed:
        return await record_razorpay_failure_for_customer(
            db,
            customer=customer,
            order_id=order_id,
            payload=RazorpayFailRequest(
                razorpay_order_id=razorpay_order_id,
                failure_code="MOCK_DECLINED",
                failure_reason="Simulated payment failure in test mode",
            ),
        )
    fake_payment_id = f"pay_mock_{secrets.token_hex(8)}"
    valid_sig = compute_payment_signature(
        razorpay_order_id, fake_payment_id, settings.razorpay_key_secret
    )
    return await verify_razorpay_payment_for_customer(
        db,
        customer=customer,
        order_id=order_id,
        payload=RazorpayVerifyRequest(
            razorpay_order_id=razorpay_order_id,
            razorpay_payment_id=fake_payment_id,
            razorpay_signature=valid_sig,
        ),
    )


async def record_razorpay_failure_for_customer(
    db: AsyncSession,
    *,
    customer: User,
    order_id: UUID,
    payload: RazorpayFailRequest,
) -> PaymentTransactionResponse:
    order = (
        await db.execute(
            select(Order)
            .where(Order.id == order_id, Order.customer_user_id == customer.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")
    if order.payment_status == PaymentStatus.PAID:
        raise ConflictError("Order is already paid", code="already_paid")

    tx = (
        await db.execute(
            select(PaymentTransaction)
            .where(
                PaymentTransaction.order_id == order.id,
                PaymentTransaction.provider_order_id == payload.razorpay_order_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if tx is None:
        raise NotFoundError("Payment transaction not found", code="payment_not_found")
    if tx.status == PaymentTransactionStatus.CAPTURED:
        return PaymentTransactionResponse.model_validate(tx)

    tx.status = PaymentTransactionStatus.FAILED
    tx.failure_code = payload.failure_code
    tx.failure_reason = payload.failure_reason
    order.payment_status = PaymentStatus.FAILED
    await db.commit()
    await db.refresh(tx)

    await realtime_broker.broadcast_branch_event(
        tenant_id=order.tenant_id,
        branch_id=order.branch_id,
        event="payment.failed",
        data={
            "order_id": str(order.id),
            "order_number": order.order_number,
            "payment_transaction_id": str(tx.id),
            "failure_code": tx.failure_code,
        },
    )
    return PaymentTransactionResponse.model_validate(tx)


async def list_customer_order_payments(
    db: AsyncSession, *, customer: User, order_id: UUID
) -> list[PaymentTransactionResponse]:
    order = (
        await db.execute(
            select(Order.id).where(Order.id == order_id, Order.customer_user_id == customer.id)
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Order not found", code="order_not_found")
    rows = (
        (
            await db.execute(
                select(PaymentTransaction)
                .where(PaymentTransaction.order_id == order_id)
                .order_by(PaymentTransaction.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [PaymentTransactionResponse.model_validate(r) for r in rows]


async def list_branch_payments(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    status_filter: PaymentTransactionStatus | None = None,
    provider_filter: PaymentProvider | None = None,
    order_id: UUID | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaginatedPaymentsResponse:
    assert ctx.branch_id is not None
    stmt = select(PaymentTransaction).where(
        PaymentTransaction.tenant_id == ctx.tenant_id,
        PaymentTransaction.branch_id == ctx.branch_id,
    )
    if status_filter is not None:
        stmt = stmt.where(PaymentTransaction.status == status_filter)
    if provider_filter is not None:
        stmt = stmt.where(PaymentTransaction.provider == provider_filter)
    if order_id is not None:
        stmt = stmt.where(PaymentTransaction.order_id == order_id)

    total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    offset = (page - 1) * page_size
    rows = (
        (
            await db.execute(
                stmt.order_by(PaymentTransaction.created_at.desc()).offset(offset).limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedPaymentsResponse(
        items=[PaymentTransactionResponse.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total > 0 else 1,
    )


# ---------------------------------------------------------------------------
# Idempotent Razorpay Webhook Processor
# ---------------------------------------------------------------------------


async def process_razorpay_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature: str | None,
    event_id_header: str | None,
) -> WebhookAckResponse:
    settings = get_settings()
    if not signature or not verify_webhook_signature(
        raw_body, signature, settings.razorpay_webhook_secret
    ):
        raise UnauthorizedError(
            "Invalid Razorpay webhook signature",
            code="invalid_webhook_signature",
        )

    try:
        body = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise BadRequestError("Malformed webhook JSON payload", code="invalid_payload") from exc

    event_id = (
        (event_id_header or "").strip()
        or str(body.get("event_id") or "").strip()
        or hashlib.sha256(raw_body).hexdigest()
    )
    event_type = str(body.get("event") or "unknown")

    # Idempotency check
    existing_evt = (
        await db.execute(
            select(PaymentWebhookEvent).where(PaymentWebhookEvent.event_id == event_id)
        )
    ).scalar_one_or_none()
    if existing_evt is not None and existing_evt.processed:
        return WebhookAckResponse(
            status="duplicate_ignored",
            event_id=event_id,
            event_type=event_type,
        )

    evt_record = existing_evt or PaymentWebhookEvent(
        provider="razorpay",
        event_id=event_id,
        event_type=event_type,
        signature_valid=True,
        processed=False,
        payload=body,
    )
    if existing_evt is None:
        db.add(evt_record)
        await db.flush()

    payment_entity = (body.get("payload") or {}).get("payment", {}).get("entity", {}) or {}
    refund_entity = (body.get("payload") or {}).get("refund", {}).get("entity", {}) or {}

    rzp_order_id = payment_entity.get("order_id")
    rzp_payment_id = payment_entity.get("id") or refund_entity.get("payment_id")

    tx: PaymentTransaction | None = None
    if rzp_payment_id:
        tx = (
            await db.execute(
                select(PaymentTransaction)
                .where(PaymentTransaction.provider_payment_id == rzp_payment_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
    if tx is None and rzp_order_id:
        tx = (
            await db.execute(
                select(PaymentTransaction)
                .where(PaymentTransaction.provider_order_id == rzp_order_id)
                .order_by(PaymentTransaction.created_at.desc())
                .limit(1)
                .with_for_update()
            )
        ).scalar_one_or_none()

    broadcast_captured_order: Order | None = None
    if tx is not None:
        order = (
            await db.execute(select(Order).where(Order.id == tx.order_id).with_for_update())
        ).scalar_one_or_none()
        evt_record.tenant_id = tx.tenant_id
        evt_record.order_id = tx.order_id
        evt_record.payment_transaction_id = tx.id

        if order is not None:
            if event_type == "payment.captured":
                if tx.status != PaymentTransactionStatus.CAPTURED and order.payment_status not in (
                    PaymentStatus.PAID,
                    PaymentStatus.REFUNDED,
                    PaymentStatus.PARTIALLY_REFUNDED,
                ):
                    await _mark_order_captured(
                        db,
                        order=order,
                        tx=tx,
                        provider_payment_id=str(rzp_payment_id or tx.provider_payment_id or ""),
                        signature=None,
                        verified_by_user_id=None,
                        actor_name="Razorpay Webhook",
                        note=f"Payment captured via webhook ({event_id})",
                    )
                    broadcast_captured_order = order
            elif event_type == "payment.failed":
                # Never downgrade an already captured/paid order on a delayed failure webhook.
                if tx.status != PaymentTransactionStatus.CAPTURED and order.payment_status not in (
                    PaymentStatus.PAID,
                    PaymentStatus.REFUNDED,
                    PaymentStatus.PARTIALLY_REFUNDED,
                ):
                    tx.status = PaymentTransactionStatus.FAILED
                    tx.failure_code = str(payment_entity.get("error_code") or "WEBHOOK_FAILED")
                    tx.failure_reason = str(
                        payment_entity.get("error_description") or "Payment failed"
                    )
                    order.payment_status = PaymentStatus.FAILED
            elif event_type == "refund.processed":
                refund_paise = int(refund_entity.get("amount") or 0)
                refund_dec = (Decimal(refund_paise) / Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                new_refunded = min(tx.amount, tx.refunded_amount + refund_dec)
                tx.refunded_amount = new_refunded
                tx.refund_reference = str(refund_entity.get("id") or "")
                tx.refund_status = "processed"
                if new_refunded >= tx.amount:
                    tx.status = PaymentTransactionStatus.REFUNDED
                    order.payment_status = PaymentStatus.REFUNDED
                elif new_refunded > Decimal("0.00"):
                    tx.status = PaymentTransactionStatus.PARTIALLY_REFUNDED
                    order.payment_status = PaymentStatus.PARTIALLY_REFUNDED

    evt_record.processed = True
    await db.commit()

    if broadcast_captured_order is not None:
        await db.refresh(broadcast_captured_order)
        detail = await _hydrate_order_detail(db, broadcast_captured_order)
        await realtime_broker.broadcast_order_event("order.payment_confirmed", detail)

    return WebhookAckResponse(
        status="processed",
        event_id=event_id,
        event_type=event_type,
        details={"matched_transaction": str(tx.id) if tx else None},
    )
