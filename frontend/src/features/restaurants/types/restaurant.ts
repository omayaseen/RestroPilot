export interface DayOperatingHours {
  is_open: boolean;
  open_time: string | null;
  close_time: string | null;
}

export type Weekday =
  | "monday"
  | "tuesday"
  | "wednesday"
  | "thursday"
  | "friday"
  | "saturday"
  | "sunday";

export const WEEKDAYS: Weekday[] = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

export interface BrandProfile {
  id: string;
  tenant_id: string;
  name: string;
  slug: string;
  description: string | null;
  logo_url: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  cuisine_types: string[];
  is_public: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface BrandUpdatePayload {
  name?: string;
  slug?: string;
  description?: string | null;
  logo_url?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  website_url?: string | null;
  cuisine_types?: string[];
  is_public?: boolean;
  is_active?: boolean;
}

export interface BranchProfile {
  id: string;
  tenant_id: string;
  brand_id: string;
  brand_name: string;
  name: string;
  code: string;
  timezone: string;
  address_line: string | null;
  city: string | null;
  state_region: string | null;
  postal_code: string | null;
  country_code: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  operating_hours: Record<string, DayOperatingHours>;
  is_ordering_enabled: boolean;
  supports_dine_in: boolean;
  supports_takeaway: boolean;
  supports_delivery: boolean;
  branch_config: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface BranchCreatePayload {
  brand_id: string;
  name: string;
  code: string;
  timezone: string;
  address_line?: string | null;
  city?: string | null;
  state_region?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  operating_hours?: Record<string, DayOperatingHours>;
  is_ordering_enabled?: boolean;
  supports_dine_in?: boolean;
  supports_takeaway?: boolean;
  supports_delivery?: boolean;
  branch_config?: Record<string, unknown>;
}

export type BranchUpdatePayload = Partial<Omit<BranchCreatePayload, "brand_id">> & {
  is_active?: boolean;
};

export interface PublicBrandDetail {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  logo_url: string | null;
  cuisine_types: string[];
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  branches: Array<{
    id: string;
    name: string;
    code: string;
    city: string | null;
    is_ordering_enabled: boolean;
  }>;
}
