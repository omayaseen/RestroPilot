from dataclasses import dataclass

from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.modules.identity.models import RestaurantRole
from app.modules.orders.models import OrderStatus, OrderType


@dataclass(frozen=True)
class TransitionRule:
    allowed_roles: frozenset[RestaurantRole]
    allowed_order_types: frozenset[OrderType] | None = None
    require_note: bool = False
    allow_waiter_for_dine_in: bool = False


_ALL_OPS_ROLES = frozenset(
    {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.KITCHEN_STAFF}
)
_MANAGER_ROLES = frozenset({RestaurantRole.OWNER, RestaurantRole.MANAGER})
_FULFILLMENT_ROLES = frozenset(
    {RestaurantRole.OWNER, RestaurantRole.MANAGER, RestaurantRole.CASHIER}
)

TRANSITION_RULES: dict[tuple[OrderStatus, OrderStatus], TransitionRule] = {
    (OrderStatus.PLACED, OrderStatus.ACCEPTED): TransitionRule(allowed_roles=_ALL_OPS_ROLES),
    (OrderStatus.PLACED, OrderStatus.REJECTED): TransitionRule(
        allowed_roles=_MANAGER_ROLES,
        require_note=True,
    ),
    (OrderStatus.ACCEPTED, OrderStatus.PREPARING): TransitionRule(allowed_roles=_ALL_OPS_ROLES),
    (OrderStatus.PREPARING, OrderStatus.READY): TransitionRule(allowed_roles=_ALL_OPS_ROLES),
    (OrderStatus.READY, OrderStatus.COMPLETED): TransitionRule(
        allowed_roles=_FULFILLMENT_ROLES,
        allowed_order_types=frozenset({OrderType.DINE_IN, OrderType.TAKEAWAY}),
        allow_waiter_for_dine_in=True,
    ),
    (OrderStatus.READY, OrderStatus.OUT_FOR_DELIVERY): TransitionRule(
        allowed_roles=_FULFILLMENT_ROLES,
        allowed_order_types=frozenset({OrderType.DELIVERY}),
    ),
    (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED): TransitionRule(
        allowed_roles=_FULFILLMENT_ROLES,
        allowed_order_types=frozenset({OrderType.DELIVERY}),
    ),
    (OrderStatus.PLACED, OrderStatus.CANCELLED): TransitionRule(
        allowed_roles=_MANAGER_ROLES,
        require_note=True,
    ),
    (OrderStatus.ACCEPTED, OrderStatus.CANCELLED): TransitionRule(
        allowed_roles=_MANAGER_ROLES,
        require_note=True,
    ),
}

ACTIVE_STATUSES: frozenset[OrderStatus] = frozenset(
    {
        OrderStatus.PLACED,
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.OUT_FOR_DELIVERY,
    }
)

TERMINAL_STATUSES: frozenset[OrderStatus] = frozenset(
    {
        OrderStatus.COMPLETED,
        OrderStatus.DELIVERED,
        OrderStatus.REJECTED,
        OrderStatus.CANCELLED,
    }
)

_ROLE_PRIORITY: list[RestaurantRole] = [
    RestaurantRole.OWNER,
    RestaurantRole.MANAGER,
    RestaurantRole.CASHIER,
    RestaurantRole.KITCHEN_STAFF,
    RestaurantRole.WAITER,
]


def primary_role(roles: frozenset[RestaurantRole]) -> str | None:
    for role in _ROLE_PRIORITY:
        if role in roles:
            return role.value
    return None


def validate_staff_transition(
    *,
    order_type: OrderType,
    current_status: OrderStatus,
    target_status: OrderStatus,
    effective_roles: frozenset[RestaurantRole],
    note: str | None,
) -> None:
    rule = TRANSITION_RULES.get((current_status, target_status))
    if rule is None:
        raise ConflictError(
            f"Cannot transition order from '{current_status.value}' to '{target_status.value}'",
            code="invalid_status_transition",
        )

    if rule.allowed_order_types is not None and order_type not in rule.allowed_order_types:
        raise ConflictError(
            (
                f"Transition '{current_status.value}' → '{target_status.value}' "
                f"is not valid for '{order_type.value}' orders"
            ),
            code="invalid_status_transition",
        )

    permitted = set(rule.allowed_roles)
    if rule.allow_waiter_for_dine_in and order_type == OrderType.DINE_IN:
        permitted.add(RestaurantRole.WAITER)

    if effective_roles.isdisjoint(permitted):
        raise ForbiddenError(
            f"Your role is not permitted to move orders to '{target_status.value}'",
            code="insufficient_role",
        )

    if rule.require_note and len((note or "").strip()) < 3:
        raise BadRequestError(
            f"A reason (min 3 characters) is required to mark an order '{target_status.value}'",
            code="reason_required",
        )


def event_name_for_status(status: OrderStatus) -> str:
    return f"order.{status.value}"
