import type { RestaurantRole, UserProfile } from "@/features/auth/types/auth";

export type WorkspaceTabKey =
  | "dashboard"
  | "pos"
  | "overview"
  | "orders"
  | "kitchen"
  | "order_history"
  | "live_floor"
  | "floor_designer"
  | "reservations"
  | "qr_sessions"
  | "service"
  | "billing"
  | "inventory"
  | "analytics"
  | "brands"
  | "branches"
  | "brand_menu"
  | "branch_menu"
  | "customers"
  | "staff";

export function isStaffUser(user: UserProfile | null): boolean {
  return Boolean(user && user.memberships.some((m) => m.is_active));
}

export function isCustomerOnlyUser(user: UserProfile | null): boolean {
  if (!user) return false;
  return !user.is_platform_admin && !isStaffUser(user);
}

/**
 * Determine the safe post-authentication route based strictly on user role.
 * Pure customers are never redirected into staff or admin workspaces.
 */
export function getPostAuthRoute(
  user: UserProfile,
  redirectTarget: string | null | undefined,
): string {
  const safeRedirect =
    redirectTarget && redirectTarget.startsWith("/") && !redirectTarget.startsWith("//")
      ? redirectTarget
      : null;

  if (user.is_platform_admin) {
    if (safeRedirect && !safeRedirect.startsWith("/workspace")) return safeRedirect;
    return "/admin/applications";
  }

  if (isStaffUser(user)) {
    if (safeRedirect && !safeRedirect.startsWith("/admin")) return safeRedirect;
    return "/workspace";
  }

  // Pure customer: never redirect to /workspace or /admin
  if (
    safeRedirect &&
    !safeRedirect.startsWith("/workspace") &&
    !safeRedirect.startsWith("/admin")
  ) {
    return safeRedirect;
  }
  return "/";
}

export function getDefaultWorkspaceTab(roles: Set<RestaurantRole>): WorkspaceTabKey {
  if (roles.has("owner") || roles.has("manager")) return "dashboard";
  if (roles.has("kitchen_staff")) return "kitchen";
  if (roles.has("waiter")) return "live_floor";
  if (roles.has("cashier")) return "pos";
  return "overview";
}
