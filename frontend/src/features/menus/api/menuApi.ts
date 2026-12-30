import type {
  BranchEffectiveMenuResponse,
  BrandMenuResponse,
  DietaryLabel,
  MenuCategoryTree,
  MenuItem,
  MenuOption,
  MenuOptionGroup,
  OptionGroupType,
  ValidateSelectionResponse,
} from "@/features/menus/types/menu";
import { apiRequest } from "@/lib/apiClient";

export function fetchBrandMenu(
  tenantId: string,
  brandId: string,
  includeArchived = false,
): Promise<BrandMenuResponse> {
  return apiRequest<BrandMenuResponse>(
    `/tenants/${tenantId}/brands/${brandId}/menu?include_archived=${includeArchived}`,
  );
}

export function createMenuCategory(
  tenantId: string,
  brandId: string,
  payload: { name: string; description?: string | null; sort_order?: number; is_visible?: boolean },
): Promise<MenuCategoryTree> {
  return apiRequest<MenuCategoryTree>(`/tenants/${tenantId}/brands/${brandId}/menu/categories`, {
    method: "POST",
    body: payload,
  });
}

export function updateMenuCategory(
  tenantId: string,
  brandId: string,
  categoryId: string,
  payload: {
    name?: string;
    description?: string | null;
    is_visible?: boolean;
    archived?: boolean;
  },
): Promise<MenuCategoryTree> {
  return apiRequest<MenuCategoryTree>(
    `/tenants/${tenantId}/brands/${brandId}/menu/categories/${categoryId}`,
    { method: "PATCH", body: payload },
  );
}

export function reorderMenuCategories(
  tenantId: string,
  brandId: string,
  orderedIds: string[],
): Promise<MenuCategoryTree[]> {
  return apiRequest<MenuCategoryTree[]>(
    `/tenants/${tenantId}/brands/${brandId}/menu/categories/reorder`,
    { method: "POST", body: { ordered_ids: orderedIds } },
  );
}

export function createMenuItem(
  tenantId: string,
  brandId: string,
  payload: {
    category_id: string;
    name: string;
    description?: string | null;
    image_urls?: string[];
    base_price: string;
    prep_time_minutes: number;
    dietary_labels: DietaryLabel[];
    is_available: boolean;
    sort_order?: number;
  },
): Promise<MenuItem> {
  return apiRequest<MenuItem>(`/tenants/${tenantId}/brands/${brandId}/menu/items`, {
    method: "POST",
    body: payload,
  });
}

export function updateMenuItem(
  tenantId: string,
  brandId: string,
  itemId: string,
  payload: {
    category_id?: string;
    name?: string;
    description?: string | null;
    image_urls?: string[];
    base_price?: string;
    prep_time_minutes?: number;
    dietary_labels?: DietaryLabel[];
    is_available?: boolean;
    archived?: boolean;
  },
): Promise<MenuItem> {
  return apiRequest<MenuItem>(`/tenants/${tenantId}/brands/${brandId}/menu/items/${itemId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function reorderMenuItems(
  tenantId: string,
  brandId: string,
  categoryId: string,
  orderedIds: string[],
): Promise<MenuItem[]> {
  return apiRequest<MenuItem[]>(`/tenants/${tenantId}/brands/${brandId}/menu/items/reorder`, {
    method: "POST",
    body: { category_id: categoryId, ordered_ids: orderedIds },
  });
}

export function createOptionGroup(
  tenantId: string,
  brandId: string,
  itemId: string,
  payload: {
    name: string;
    group_type: OptionGroupType;
    is_required: boolean;
    min_selections: number;
    max_selections: number;
  },
): Promise<MenuOptionGroup> {
  return apiRequest<MenuOptionGroup>(
    `/tenants/${tenantId}/brands/${brandId}/menu/items/${itemId}/option-groups`,
    { method: "POST", body: payload },
  );
}

export function updateOptionGroup(
  tenantId: string,
  brandId: string,
  groupId: string,
  payload: { archived?: boolean; name?: string; is_required?: boolean },
): Promise<MenuOptionGroup> {
  return apiRequest<MenuOptionGroup>(
    `/tenants/${tenantId}/brands/${brandId}/menu/option-groups/${groupId}`,
    { method: "PATCH", body: payload },
  );
}

export function createMenuOption(
  tenantId: string,
  brandId: string,
  groupId: string,
  payload: {
    name: string;
    price_adjustment: string;
    is_default?: boolean;
    is_available?: boolean;
  },
): Promise<MenuOption> {
  return apiRequest<MenuOption>(
    `/tenants/${tenantId}/brands/${brandId}/menu/option-groups/${groupId}/options`,
    { method: "POST", body: payload },
  );
}

export function updateMenuOption(
  tenantId: string,
  brandId: string,
  optionId: string,
  payload: {
    name?: string;
    price_adjustment?: string;
    is_available?: boolean;
    archived?: boolean;
  },
): Promise<MenuOption> {
  return apiRequest<MenuOption>(
    `/tenants/${tenantId}/brands/${brandId}/menu/options/${optionId}`,
    { method: "PATCH", body: payload },
  );
}

export function fetchBranchEffectiveMenu(
  tenantId: string,
  branchId: string,
): Promise<BranchEffectiveMenuResponse> {
  return apiRequest<BranchEffectiveMenuResponse>(`/tenants/${tenantId}/branches/${branchId}/menu`);
}

export function upsertBranchItemOverride(
  tenantId: string,
  branchId: string,
  itemId: string,
  payload: {
    price_override?: string | null;
    is_available_override?: boolean | null;
    prep_time_override_minutes?: number | null;
    branch_config?: Record<string, unknown>;
  },
): Promise<unknown> {
  return apiRequest(`/tenants/${tenantId}/branches/${branchId}/menu/items/${itemId}/override`, {
    method: "PUT",
    body: payload,
  });
}

export function resetBranchItemOverride(
  tenantId: string,
  branchId: string,
  itemId: string,
): Promise<void> {
  return apiRequest<void>(
    `/tenants/${tenantId}/branches/${branchId}/menu/items/${itemId}/override`,
    { method: "DELETE" },
  );
}

export function upsertBranchOptionOverride(
  tenantId: string,
  branchId: string,
  optionId: string,
  payload: {
    is_available_override?: boolean | null;
    price_adjustment_override?: string | null;
  },
): Promise<unknown> {
  return apiRequest(`/tenants/${tenantId}/branches/${branchId}/menu/options/${optionId}/override`, {
    method: "PUT",
    body: payload,
  });
}

export function resetBranchOptionOverride(
  tenantId: string,
  branchId: string,
  optionId: string,
): Promise<void> {
  return apiRequest<void>(
    `/tenants/${tenantId}/branches/${branchId}/menu/options/${optionId}/override`,
    { method: "DELETE" },
  );
}

export function validateBranchItemSelection(
  tenantId: string,
  branchId: string,
  itemId: string,
  payload: { quantity: number; selected_option_ids: string[] },
): Promise<ValidateSelectionResponse> {
  return apiRequest<ValidateSelectionResponse>(
    `/tenants/${tenantId}/branches/${branchId}/menu/items/${itemId}/validate-selection`,
    { method: "POST", body: payload },
  );
}
