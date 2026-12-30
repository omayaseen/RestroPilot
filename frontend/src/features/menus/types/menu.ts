export type OptionGroupType = "variant" | "addon";

export type DietaryLabel =
  | "vegetarian"
  | "vegan"
  | "gluten_free"
  | "halal"
  | "kosher"
  | "dairy_free"
  | "nut_free"
  | "spicy"
  | "contains_nuts";

export const DIETARY_LABELS: Array<{ value: DietaryLabel; label: string }> = [
  { value: "vegetarian", label: "Vegetarian" },
  { value: "vegan", label: "Vegan" },
  { value: "gluten_free", label: "Gluten-Free" },
  { value: "halal", label: "Halal" },
  { value: "kosher", label: "Kosher" },
  { value: "dairy_free", label: "Dairy-Free" },
  { value: "nut_free", label: "Nut-Free" },
  { value: "spicy", label: "Spicy" },
  { value: "contains_nuts", label: "Contains Nuts" },
];

export interface MenuOption {
  id: string;
  option_group_id: string;
  name: string;
  price_adjustment: string;
  is_default: boolean;
  is_available: boolean;
  sort_order: number;
  archived_at: string | null;
}

export interface MenuOptionGroup {
  id: string;
  menu_item_id: string;
  name: string;
  description: string | null;
  group_type: OptionGroupType;
  is_required: boolean;
  min_selections: number;
  max_selections: number;
  sort_order: number;
  archived_at: string | null;
  options: MenuOption[];
}

export interface MenuItem {
  id: string;
  tenant_id: string;
  brand_id: string;
  category_id: string;
  name: string;
  description: string | null;
  image_urls: string[];
  base_price: string;
  prep_time_minutes: number;
  dietary_labels: string[];
  is_available: boolean;
  sort_order: number;
  version: number;
  archived_at: string | null;
  option_groups: MenuOptionGroup[];
}

export interface MenuCategoryTree {
  id: string;
  tenant_id: string;
  brand_id: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_visible: boolean;
  archived_at: string | null;
  items: MenuItem[];
}

export interface BrandMenuResponse {
  brand_id: string;
  brand_name: string;
  categories: MenuCategoryTree[];
}

export interface EffectiveMenuOption {
  id: string;
  option_group_id: string;
  name: string;
  base_price_adjustment: string;
  price_adjustment_override: string | null;
  effective_price_adjustment: string;
  is_default: boolean;
  base_is_available: boolean;
  is_available_override: boolean | null;
  effective_is_available: boolean;
  has_override: boolean;
  sort_order: number;
}

export interface EffectiveOptionGroup {
  id: string;
  name: string;
  description: string | null;
  group_type: OptionGroupType;
  is_required: boolean;
  min_selections: number;
  max_selections: number;
  sort_order: number;
  options: EffectiveMenuOption[];
}

export interface EffectiveMenuItem {
  id: string;
  category_id: string;
  name: string;
  description: string | null;
  image_urls: string[];
  dietary_labels: string[];
  version: number;
  sort_order: number;
  base_price: string;
  price_override: string | null;
  effective_price: string;
  base_is_available: boolean;
  is_available_override: boolean | null;
  effective_is_available: boolean;
  base_prep_time_minutes: number;
  prep_time_override_minutes: number | null;
  effective_prep_time_minutes: number;
  branch_config: Record<string, unknown>;
  has_override: boolean;
  option_groups: EffectiveOptionGroup[];
}

export interface BranchEffectiveMenuResponse {
  branch_id: string;
  branch_name: string;
  brand_id: string;
  brand_name: string;
  is_ordering_enabled: boolean;
  categories: Array<{
    id: string;
    name: string;
    description: string | null;
    sort_order: number;
    is_visible: boolean;
    items: EffectiveMenuItem[];
  }>;
}

export interface ValidateSelectionResponse {
  menu_item_id: string;
  item_name: string;
  quantity: number;
  base_unit_price: string;
  options_total: string;
  unit_price: string;
  line_total: string;
  selected_options: Array<{
    option_id: string;
    group_id: string;
    group_name: string;
    group_type: OptionGroupType;
    name: string;
    price_adjustment: string;
  }>;
}
