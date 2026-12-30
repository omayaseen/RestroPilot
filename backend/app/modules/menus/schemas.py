from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

from app.modules.menus.models import DietaryLabel, OptionGroupType

Money = Annotated[Decimal, PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str)]
OptionalMoney = Annotated[
    Decimal | None,
    PlainSerializer(lambda v: None if v is None else f"{Decimal(v):.2f}", return_type=str | None),
]


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


def _validate_image_urls(urls: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in urls:
        item = raw.strip()
        if not item:
            continue
        if not (item.startswith("http://") or item.startswith("https://") or item.startswith("/")):
            raise ValueError("Image URLs must start with http://, https://, or /")
        cleaned.append(item[:500])
    if len(cleaned) > 10:
        raise ValueError("A maximum of 10 image URLs is allowed per item")
    return cleaned


def _validate_dietary_labels(labels: list[DietaryLabel]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for label in labels:
        val = label.value if isinstance(label, DietaryLabel) else str(label)
        if val not in seen:
            seen.add(val)
            result.append(val)
    return result


# --- Categories ---


class MenuCategoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=0, le=10_000)
    is_visible: bool = True

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty")
        return cleaned


class MenuCategoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    is_visible: bool | None = None
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty")
        return cleaned


class MenuCategoryReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordered_ids: list[UUID] = Field(min_length=1)


class MenuCategoryResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    name: str
    description: str | None
    sort_order: int
    is_visible: bool
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


# --- Option Groups & Options ---


class MenuOptionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    price_adjustment: Decimal = Decimal("0.00")
    is_default: bool = False
    is_available: bool = True
    sort_order: int = Field(default=0, ge=0, le=10_000)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Option name cannot be empty")
        return cleaned

    @field_validator("price_adjustment")
    @classmethod
    def _quantize(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)


class MenuOptionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    price_adjustment: Decimal | None = None
    is_default: bool | None = None
    is_available: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Option name cannot be empty")
        return cleaned

    @field_validator("price_adjustment")
    @classmethod
    def _quantize(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else _quantize_money(value)


class MenuOptionResponse(BaseModel):
    id: UUID
    option_group_id: UUID
    name: str
    price_adjustment: Money
    is_default: bool
    is_available: bool
    sort_order: int
    archived_at: datetime | None


class MenuOptionGroupCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    group_type: OptionGroupType
    is_required: bool = False
    min_selections: int = Field(default=0, ge=0, le=50)
    max_selections: int = Field(default=1, ge=1, le=50)
    sort_order: int = Field(default=0, ge=0, le=10_000)
    options: list[MenuOptionCreateRequest] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Option group name cannot be empty")
        return cleaned

    @model_validator(mode="after")
    def _validate_bounds(self) -> "MenuOptionGroupCreateRequest":
        if self.max_selections < self.min_selections:
            raise ValueError("max_selections must be greater than or equal to min_selections")
        if self.is_required and self.min_selections < 1:
            raise ValueError("Required option groups must have min_selections >= 1")
        if self.group_type == OptionGroupType.ADDON:
            for opt in self.options:
                if opt.price_adjustment < 0:
                    raise ValueError("Add-on option price_adjustment cannot be negative")
        return self


class MenuOptionGroupUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    is_required: bool | None = None
    min_selections: int | None = Field(default=None, ge=0, le=50)
    max_selections: int | None = Field(default=None, ge=1, le=50)
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Option group name cannot be empty")
        return cleaned


class MenuOptionGroupResponse(BaseModel):
    id: UUID
    menu_item_id: UUID
    name: str
    description: str | None
    group_type: OptionGroupType
    is_required: bool
    min_selections: int
    max_selections: int
    sort_order: int
    archived_at: datetime | None
    options: list[MenuOptionResponse]


# --- Menu Items ---


class MenuItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    image_urls: list[str] = Field(default_factory=list)
    base_price: Decimal = Field(ge=0)
    prep_time_minutes: int = Field(default=15, ge=0, le=480)
    dietary_labels: list[DietaryLabel] = Field(default_factory=list)
    is_available: bool = True
    sort_order: int = Field(default=0, ge=0, le=10_000)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Item name cannot be empty")
        return cleaned

    @field_validator("base_price")
    @classmethod
    def _quantize_price(cls, value: Decimal) -> Decimal:
        return _quantize_money(value)

    @field_validator("image_urls")
    @classmethod
    def _clean_urls(cls, value: list[str]) -> list[str]:
        return _validate_image_urls(value)

    @field_validator("dietary_labels")
    @classmethod
    def _dedupe_labels(cls, value: list[DietaryLabel]) -> list[str]:
        return _validate_dietary_labels(value)


class MenuItemUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    image_urls: list[str] | None = None
    base_price: Decimal | None = Field(default=None, ge=0)
    prep_time_minutes: int | None = Field(default=None, ge=0, le=480)
    dietary_labels: list[DietaryLabel] | None = None
    is_available: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Item name cannot be empty")
        return cleaned

    @field_validator("base_price")
    @classmethod
    def _quantize_price(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else _quantize_money(value)

    @field_validator("image_urls")
    @classmethod
    def _clean_urls(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _validate_image_urls(value)

    @field_validator("dietary_labels")
    @classmethod
    def _dedupe_labels(cls, value: list[DietaryLabel] | None) -> list[str] | None:
        return None if value is None else _validate_dietary_labels(value)


class MenuItemReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID
    ordered_ids: list[UUID] = Field(min_length=1)


class MenuItemResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    category_id: UUID
    name: str
    description: str | None
    image_urls: list[str]
    base_price: Money
    prep_time_minutes: int
    dietary_labels: list[str]
    is_available: bool
    sort_order: int
    version: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    option_groups: list[MenuOptionGroupResponse]


class BrandMenuCategoryTree(MenuCategoryResponse):
    items: list[MenuItemResponse]


class BrandMenuResponse(BaseModel):
    brand_id: UUID
    brand_name: str
    categories: list[BrandMenuCategoryTree]


# --- Branch Overrides & Effective Menu ---


class BranchItemOverrideUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_override: Decimal | None = Field(default=None, ge=0)
    is_available_override: bool | None = None
    prep_time_override_minutes: int | None = Field(default=None, ge=0, le=480)
    branch_config: dict[str, Any] | None = None

    @field_validator("price_override")
    @classmethod
    def _quantize(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else _quantize_money(value)


class BranchOptionOverrideUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_available_override: bool | None = None
    price_adjustment_override: Decimal | None = None

    @field_validator("price_adjustment_override")
    @classmethod
    def _quantize(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else _quantize_money(value)


class BranchItemOverrideResponse(BaseModel):
    id: UUID
    branch_id: UUID
    menu_item_id: UUID
    price_override: OptionalMoney
    is_available_override: bool | None
    prep_time_override_minutes: int | None
    branch_config: dict[str, Any]
    updated_at: datetime


class BranchOptionOverrideResponse(BaseModel):
    id: UUID
    branch_id: UUID
    menu_option_id: UUID
    is_available_override: bool | None
    price_adjustment_override: OptionalMoney
    updated_at: datetime


class EffectiveMenuOptionResponse(BaseModel):
    id: UUID
    option_group_id: UUID
    name: str
    base_price_adjustment: Money
    price_adjustment_override: OptionalMoney
    effective_price_adjustment: Money
    is_default: bool
    base_is_available: bool
    is_available_override: bool | None
    effective_is_available: bool
    has_override: bool
    sort_order: int


class EffectiveOptionGroupResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    group_type: OptionGroupType
    is_required: bool
    min_selections: int
    max_selections: int
    sort_order: int
    options: list[EffectiveMenuOptionResponse]


class EffectiveMenuItemResponse(BaseModel):
    id: UUID
    category_id: UUID
    name: str
    description: str | None
    image_urls: list[str]
    dietary_labels: list[str]
    version: int
    sort_order: int
    base_price: Money
    price_override: OptionalMoney
    effective_price: Money
    base_is_available: bool
    is_available_override: bool | None
    effective_is_available: bool
    base_prep_time_minutes: int
    prep_time_override_minutes: int | None
    effective_prep_time_minutes: int
    branch_config: dict[str, Any]
    has_override: bool
    option_groups: list[EffectiveOptionGroupResponse]


class EffectiveMenuCategoryResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    sort_order: int
    is_visible: bool
    items: list[EffectiveMenuItemResponse]


class BranchEffectiveMenuResponse(BaseModel):
    branch_id: UUID
    branch_name: str
    brand_id: UUID
    brand_name: str
    is_ordering_enabled: bool
    categories: list[EffectiveMenuCategoryResponse]


# --- Pricing & Selection Validation ---


class ValidateSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(default=1, ge=1, le=100)
    selected_option_ids: list[UUID] = Field(default_factory=list)


class ValidatedOptionLine(BaseModel):
    option_id: UUID
    group_id: UUID
    group_name: str
    group_type: OptionGroupType
    name: str
    price_adjustment: Money


class ValidateSelectionResponse(BaseModel):
    menu_item_id: UUID
    item_name: str
    quantity: int
    base_unit_price: Money
    options_total: Money
    unit_price: Money
    line_total: Money
    selected_options: list[ValidatedOptionLine]
