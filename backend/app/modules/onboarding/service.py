from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.modules.auth.service import issue_token_pair
from app.modules.identity.models import RestaurantMembership, RestaurantRole, User
from app.modules.onboarding.models import RestaurantApplication, RestaurantApplicationStatus
from app.modules.onboarding.schemas import (
    ApplicationSubmissionFields,
    OwnerRegisterRequest,
    OwnerRegisterResponse,
    RestaurantApplicationResponse,
)
from app.modules.tenants.models import Branch, Brand, Tenant, TenantStatus


def _to_response(app: RestaurantApplication, applicant: User) -> RestaurantApplicationResponse:
    return RestaurantApplicationResponse(
        id=app.id,
        applicant_user_id=app.applicant_user_id,
        applicant_email=applicant.email,
        applicant_full_name=applicant.full_name,
        business_name=app.business_name,
        business_slug=app.business_slug,
        brand_name=app.brand_name,
        branch_name=app.branch_name,
        branch_code=app.branch_code,
        timezone=app.timezone,
        address_line=app.address_line,
        city=app.city,
        country_code=app.country_code,
        contact_phone=app.contact_phone,
        notes=app.notes,
        status=app.status,
        reviewed_by_user_id=app.reviewed_by_user_id,
        reviewed_at=app.reviewed_at,
        review_notes=app.review_notes,
        tenant_id=app.tenant_id,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


async def _ensure_slug_available(db: AsyncSession, slug: str) -> None:
    existing_tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == slug))
    ).scalar_one_or_none()
    if existing_tenant is not None:
        raise ConflictError(
            "A restaurant with this business slug already exists",
            code="business_slug_taken",
        )

    existing_app = (
        await db.execute(
            select(RestaurantApplication).where(
                RestaurantApplication.business_slug == slug,
                RestaurantApplication.status.in_(
                    [
                        RestaurantApplicationStatus.PENDING,
                        RestaurantApplicationStatus.APPROVED,
                        RestaurantApplicationStatus.SUSPENDED,
                    ]
                ),
            )
        )
    ).scalar_one_or_none()
    if existing_app is not None:
        raise ConflictError(
            "An active or pending application already uses this business slug",
            code="business_slug_taken",
        )


def _create_application_entity(
    applicant_user_id: UUID,
    payload: ApplicationSubmissionFields,
) -> RestaurantApplication:
    return RestaurantApplication(
        applicant_user_id=applicant_user_id,
        business_name=payload.business_name,
        business_slug=payload.business_slug,
        brand_name=payload.brand_name,
        branch_name=payload.branch_name,
        branch_code=payload.branch_code,
        timezone=payload.timezone,
        address_line=payload.address_line.strip() if payload.address_line else None,
        city=payload.city.strip() if payload.city else None,
        country_code=payload.country_code,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        notes=payload.notes.strip() if payload.notes else None,
        status=RestaurantApplicationStatus.PENDING,
    )


async def register_owner_with_application(
    db: AsyncSession,
    payload: OwnerRegisterRequest,
) -> OwnerRegisterResponse:
    """Create a global user and submit a pending restaurant application atomically."""
    existing_user = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing_user is not None:
        raise ConflictError("An account with this email already exists", code="email_taken")

    await _ensure_slug_available(db, payload.business_slug)

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone.strip() if payload.phone else None,
        is_active=True,
        is_platform_admin=False,
    )
    db.add(user)
    await db.flush()

    application = _create_application_entity(user.id, payload)
    db.add(application)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "Unable to register with this email or business slug",
            code="onboarding_conflict",
        ) from exc

    auth = await issue_token_pair(db, user, commit=True)
    await db.refresh(application)
    return OwnerRegisterResponse(
        auth=auth,
        application=_to_response(application, user),
    )


async def submit_application(
    db: AsyncSession,
    applicant: User,
    payload: ApplicationSubmissionFields,
) -> RestaurantApplicationResponse:
    """Submit a pending restaurant application for an authenticated user."""
    await _ensure_slug_available(db, payload.business_slug)

    application = _create_application_entity(applicant.id, payload)
    db.add(application)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "An active or pending application already uses this business slug",
            code="business_slug_taken",
        ) from exc

    await db.refresh(application)
    return _to_response(application, applicant)


async def list_my_applications(
    db: AsyncSession,
    applicant: User,
) -> list[RestaurantApplicationResponse]:
    stmt = (
        select(RestaurantApplication)
        .where(RestaurantApplication.applicant_user_id == applicant.id)
        .order_by(RestaurantApplication.created_at.desc())
    )
    apps = (await db.execute(stmt)).scalars().all()
    return [_to_response(app, applicant) for app in apps]


async def list_all_applications(
    db: AsyncSession,
    status_filter: RestaurantApplicationStatus | None = None,
) -> list[RestaurantApplicationResponse]:
    stmt = (
        select(RestaurantApplication, User)
        .join(User, User.id == RestaurantApplication.applicant_user_id)
        .order_by(RestaurantApplication.created_at.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(RestaurantApplication.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [_to_response(app, user) for app, user in rows]


async def _get_application_with_applicant(
    db: AsyncSession,
    application_id: UUID,
) -> tuple[RestaurantApplication, User]:
    stmt = (
        select(RestaurantApplication, User)
        .join(User, User.id == RestaurantApplication.applicant_user_id)
        .where(RestaurantApplication.id == application_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise NotFoundError("Restaurant application not found", code="application_not_found")
    return row[0], row[1]


async def get_application_detail(
    db: AsyncSession,
    application_id: UUID,
) -> RestaurantApplicationResponse:
    app, applicant = await _get_application_with_applicant(db, application_id)
    return _to_response(app, applicant)


async def approve_application(
    db: AsyncSession,
    *,
    application_id: UUID,
    admin_user: User,
    review_notes: str | None = None,
) -> RestaurantApplicationResponse:
    app, applicant = await _get_application_with_applicant(db, application_id)
    now = datetime.now(UTC)

    if app.status == RestaurantApplicationStatus.PENDING:
        existing_tenant = (
            await db.execute(select(Tenant).where(Tenant.slug == app.business_slug))
        ).scalar_one_or_none()
        if existing_tenant is not None:
            raise ConflictError(
                "Tenant slug is already in use",
                code="business_slug_taken",
            )

        tenant = Tenant(
            name=app.business_name,
            slug=app.business_slug,
            status=TenantStatus.ACTIVE,
        )
        db.add(tenant)
        await db.flush()

        brand = Brand(
            tenant_id=tenant.id,
            name=app.brand_name,
            slug=app.business_slug,
            is_active=True,
        )
        db.add(brand)
        await db.flush()

        branch = Branch(
            tenant_id=tenant.id,
            brand_id=brand.id,
            name=app.branch_name,
            code=app.branch_code,
            timezone=app.timezone,
            address_line=app.address_line,
            city=app.city,
            country_code=app.country_code,
            is_active=True,
        )
        db.add(branch)

        owner_membership = RestaurantMembership(
            tenant_id=tenant.id,
            user_id=app.applicant_user_id,
            branch_id=None,
            role=RestaurantRole.OWNER,
            is_active=True,
        )
        db.add(owner_membership)

        app.tenant_id = tenant.id
        app.status = RestaurantApplicationStatus.APPROVED
        app.reviewed_by_user_id = admin_user.id
        app.reviewed_at = now
        app.review_notes = review_notes.strip() if review_notes else None
        await db.commit()
        await db.refresh(app)
        return _to_response(app, applicant)

    if app.status == RestaurantApplicationStatus.SUSPENDED:
        if app.tenant_id is not None:
            tenant = await db.get(Tenant, app.tenant_id)
            if tenant is not None:
                tenant.status = TenantStatus.ACTIVE
        app.status = RestaurantApplicationStatus.APPROVED
        app.reviewed_by_user_id = admin_user.id
        app.reviewed_at = now
        app.review_notes = review_notes.strip() if review_notes else app.review_notes
        await db.commit()
        await db.refresh(app)
        return _to_response(app, applicant)

    raise ConflictError(
        f"Cannot approve an application in '{app.status.value}' status",
        code="invalid_application_transition",
    )


async def reject_application(
    db: AsyncSession,
    *,
    application_id: UUID,
    admin_user: User,
    review_notes: str,
) -> RestaurantApplicationResponse:
    app, applicant = await _get_application_with_applicant(db, application_id)
    if app.status != RestaurantApplicationStatus.PENDING:
        raise ConflictError(
            f"Only pending applications can be rejected (current status: '{app.status.value}')",
            code="invalid_application_transition",
        )

    app.status = RestaurantApplicationStatus.REJECTED
    app.reviewed_by_user_id = admin_user.id
    app.reviewed_at = datetime.now(UTC)
    app.review_notes = review_notes
    await db.commit()
    await db.refresh(app)
    return _to_response(app, applicant)


async def suspend_application(
    db: AsyncSession,
    *,
    application_id: UUID,
    admin_user: User,
    review_notes: str | None = None,
) -> RestaurantApplicationResponse:
    app, applicant = await _get_application_with_applicant(db, application_id)
    if app.status != RestaurantApplicationStatus.APPROVED:
        raise ConflictError(
            f"Only approved applications can be suspended (current status: '{app.status.value}')",
            code="invalid_application_transition",
        )

    settings = get_settings()
    from app.demo.seed import DEMO_PROTECTED_SLUGS

    if settings.demo_mode and app.business_slug in DEMO_PROTECTED_SLUGS:
        raise ForbiddenError(
            "Primary demo restaurants cannot be suspended in demo mode",
            code="demo_protected_resource",
        )

    if app.tenant_id is not None:
        tenant = await db.get(Tenant, app.tenant_id)
        if tenant is not None:
            tenant.status = TenantStatus.SUSPENDED

    app.status = RestaurantApplicationStatus.SUSPENDED
    app.reviewed_by_user_id = admin_user.id
    app.reviewed_at = datetime.now(UTC)
    app.review_notes = review_notes.strip() if review_notes else app.review_notes
    await db.commit()
    await db.refresh(app)
    return _to_response(app, applicant)
