import { AnimatePresence } from "framer-motion";
import {
  BarChart3,
  Building2,
  CalendarDays,
  ChefHat,
  ClipboardList,
  CreditCard,
  GitBranch,
  LayoutDashboard,
  LayoutGrid,
  Package,
  PenTool,
  QrCode,
  Receipt,
  Settings2,
  ShoppingBag,
  Store,
  Users,
  Utensils,
} from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { PageTransition } from "@/components/ui/PageTransition";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  WorkspaceShell,
  type WorkspaceNavItem,
  type WorkspaceNotification,
} from "@/components/workspace/WorkspaceShell";
import { useAuth } from "@/features/auth/context/AuthContext";
import { ROLE_LABELS, type RestaurantRole } from "@/features/auth/types/auth";
import {
  getDefaultWorkspaceTab,
  type WorkspaceTabKey,
} from "@/features/auth/utils/roleRouting";
import { BranchMenuPanel } from "@/features/menus/components/BranchMenuPanel";
import { MenuManagementPanel } from "@/features/menus/components/MenuManagementPanel";
import { CashierBillingPanel } from "@/features/operations/components/CashierBillingPanel";
import { KdsBoardPanel } from "@/features/operations/components/KdsBoardPanel";
import { OrdersManagementPanel } from "@/features/operations/components/OrdersManagementPanel";
import { StaffPosPanel } from "@/features/operations/components/StaffPosPanel";
import { WaiterServicePanel } from "@/features/operations/components/WaiterServicePanel";
import { BranchManagementPanel } from "@/features/restaurants/components/BranchManagementPanel";
import { BrandSettingsPanel } from "@/features/restaurants/components/BrandSettingsPanel";
import {
  createStaffInvitation,
  fetchBranches,
  fetchStaffInvitations,
  fetchStaffMembers,
  fetchTenantOverview,
  revokeStaffInvitation,
} from "@/features/staff/api/staffApi";
import { OwnerDashboardPanel } from "@/features/staff/components/OwnerDashboardPanel";
import type {
  Branch,
  StaffInvitation,
  StaffInvitationCreated,
  StaffMember,
  TenantOverview,
} from "@/features/staff/types/staff";
import { ApiError } from "@/lib/apiClient";
import { Link } from "@/lib/router";
import { useRealtimeSocket } from "@/lib/useRealtimeSocket";

const AnalyticsDashboardPanel = lazy(() =>
  import("@/features/analytics/components/AnalyticsDashboardPanel").then((m) => ({
    default: m.AnalyticsDashboardPanel,
  })),
);
const FloorPlanDesignerPage = lazy(() =>
  import("@/features/floorPlan/components/FloorPlanDesignerPage").then((m) => ({
    default: m.FloorPlanDesignerPage,
  })),
);
const LiveFloorOperationsView = lazy(() =>
  import("@/features/floorPlan/components/LiveFloorOperationsView").then((m) => ({
    default: m.LiveFloorOperationsView,
  })),
);
const InventoryManagementPanel = lazy(() =>
  import("@/features/inventory/components/InventoryManagementPanel").then((m) => ({
    default: m.InventoryManagementPanel,
  })),
);
const QrManagementPanel = lazy(() =>
  import("@/features/qrOrdering/components/QrManagementPanel").then((m) => ({
    default: m.QrManagementPanel,
  })),
);
const StaffReservationsPanel = lazy(() =>
  import("@/features/reservations/components/StaffReservationsPanel").then((m) => ({
    default: m.StaffReservationsPanel,
  })),
);

const ALL_ROLES: RestaurantRole[] = ["owner", "manager", "kitchen_staff", "waiter", "cashier"];
const BRANCH_ONLY_ROLES: RestaurantRole[] = ["kitchen_staff", "waiter", "cashier"];

const TAB_TITLES: Record<WorkspaceTabKey, { title: string; subtitle: string }> = {
  dashboard: { title: "Overview Dashboard", subtitle: "Live sales, floor, orders & stock alerts" },
  pos: { title: "POS Terminal", subtitle: "Fast dine-in, takeaway & counter checkout" },
  overview: { title: "Branch Overview", subtitle: "Operational status & quick details" },
  orders: { title: "Orders", subtitle: "Manage incoming, active & past orders" },
  kitchen: { title: "Kitchen Display (KDS)", subtitle: "Real-time ticket queue & prep timers" },
  order_history: { title: "Order History", subtitle: "Completed & past kitchen orders" },
  live_floor: { title: "Live Floor Operations", subtitle: "Table statuses, guests & QR sessions" },
  floor_designer: { title: "Floor Plan Designer", subtitle: "Interactive layout editor & versions" },
  reservations: { title: "Reservations", subtitle: "Bookings, table assignment & seating" },
  qr_sessions: { title: "QR & Table Sessions", subtitle: "Manage revocable QR codes & open rounds" },
  service: { title: "Floor Service", subtitle: "Serve ready dine-in dishes to tables" },
  billing: { title: "Billing & Payments", subtitle: "Manual settlements, payment statuses & history" },
  inventory: { title: "Inventory", subtitle: "Branch stock levels, low-stock alerts & ledger" },
  analytics: { title: "Analytics & Reports", subtitle: "Revenue, best sellers, comparisons & CSV" },
  brands: { title: "Brand Settings", subtitle: "Restaurant profiles, cuisine & visibility" },
  branches: { title: "Branches", subtitle: "Locations, hours, fees & service modes" },
  brand_menu: { title: "Menu & Categories", subtitle: "Shared catalog, variants & add-ons" },
  branch_menu: { title: "Branch Menu Overrides", subtitle: "Local pricing & item availability" },
  customers: { title: "Customers", subtitle: "Guest insights & repeat order stats" },
  staff: { title: "Staff & Invitations", subtitle: "Team roles, branch access & invite links" },
};

export function RestaurantWorkspacePage() {
  const { user, activeMembership, setActiveMembership } = useAuth();
  const tenantId = activeMembership?.tenant_id ?? null;

  const [overview, setOverview] = useState<TenantOverview | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [selectedBranchId, setSelectedBranchId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTabKey>("dashboard");
  const [initializedDefaultTab, setInitializedDefaultTab] = useState(false);

  const [staffMembers, setStaffMembers] = useState<StaffMember[]>([]);
  const [invitations, setInvitations] = useState<StaffInvitation[]>([]);
  const [lastCreatedInvite, setLastCreatedInvite] = useState<StaffInvitationCreated | null>(null);
  const [notifications, setNotifications] = useState<WorkspaceNotification[]>([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Staff invite form
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<RestaurantRole>("waiter");
  const [inviteBranchId, setInviteBranchId] = useState<string>("");

  const effectiveRoles = useMemo(
    () =>
      new Set<RestaurantRole>(
        overview?.effective_roles ?? (activeMembership ? [activeMembership.role] : []),
      ),
    [overview?.effective_roles, activeMembership],
  );
  const isOwner = effectiveRoles.has("owner");
  const isOwnerOrManager = isOwner || effectiveRoles.has("manager");
  const isTenantWideOwnerOrManager = Boolean(overview?.has_tenant_wide_access) && isOwnerOrManager;

  const invitableRoles = useMemo<RestaurantRole[]>(() => {
    if (isOwner) return ALL_ROLES;
    if (isTenantWideOwnerOrManager) return ["manager", ...BRANCH_ONLY_ROLES];
    return BRANCH_ONLY_ROLES;
  }, [isOwner, isTenantWideOwnerOrManager]);

  const navItems = useMemo<WorkspaceNavItem[]>(() => {
    const items: WorkspaceNavItem[] = [];

    if (isOwnerOrManager) {
      items.push(
        { key: "dashboard", label: "Overview", icon: <LayoutDashboard className="h-4 w-4" />, group: "Main" },
        { key: "pos", label: "POS Terminal", icon: <CreditCard className="h-4 w-4" />, group: "Operations" },
        { key: "orders", label: "Orders", icon: <ClipboardList className="h-4 w-4" />, group: "Operations" },
        { key: "kitchen", label: "Kitchen Display", icon: <ChefHat className="h-4 w-4" />, group: "Operations" },
        { key: "live_floor", label: "Live Floor", icon: <LayoutGrid className="h-4 w-4" />, group: "Floor" },
      );
      if (isOwner) {
        items.push({ key: "floor_designer", label: "Floor Plans", icon: <PenTool className="h-4 w-4" />, group: "Floor" });
      }
      items.push(
        { key: "reservations", label: "Reservations", icon: <CalendarDays className="h-4 w-4" />, group: "Floor" },
        { key: "qr_sessions", label: "QR Management", icon: <QrCode className="h-4 w-4" />, group: "Floor" },
        { key: "service", label: "Floor Service", icon: <Utensils className="h-4 w-4" />, group: "Floor" },
        { key: "billing", label: "Payments", icon: <Receipt className="h-4 w-4" />, group: "Business" },
        { key: "inventory", label: "Inventory", icon: <Package className="h-4 w-4" />, group: "Business" },
        { key: "analytics", label: "Analytics & Reports", icon: <BarChart3 className="h-4 w-4" />, group: "Business" },
        { key: "brand_menu", label: "Menu & Options", icon: <ShoppingBag className="h-4 w-4" />, group: "Setup" },
        { key: "branch_menu", label: "Branch Overrides", icon: <Settings2 className="h-4 w-4" />, group: "Setup" },
        { key: "branches", label: "Branches", icon: <GitBranch className="h-4 w-4" />, group: "Setup" },
        { key: "brands", label: "Brand Settings", icon: <Building2 className="h-4 w-4" />, group: "Setup" },
        { key: "staff", label: "Staff & Invitations", icon: <Users className="h-4 w-4" />, group: "Setup" },
      );
      return items;
    }

    if (effectiveRoles.has("kitchen_staff")) {
      items.push(
        { key: "kitchen", label: "Kitchen Display", icon: <ChefHat className="h-4 w-4" />, group: "Kitchen" },
        { key: "live_floor", label: "Live Floor", icon: <LayoutGrid className="h-4 w-4" />, group: "Kitchen" },
        { key: "inventory", label: "Inventory", icon: <Package className="h-4 w-4" />, group: "Kitchen" },
      );
    } else if (effectiveRoles.has("waiter")) {
      items.push(
        { key: "live_floor", label: "Floor Operations", icon: <LayoutGrid className="h-4 w-4" />, group: "Service" },
        { key: "service", label: "Dine-in Service", icon: <Utensils className="h-4 w-4" />, group: "Service" },
        { key: "reservations", label: "Reservations", icon: <CalendarDays className="h-4 w-4" />, group: "Service" },
        { key: "qr_sessions", label: "QR & Tables", icon: <QrCode className="h-4 w-4" />, group: "Service" },
        { key: "inventory", label: "Stock Check", icon: <Package className="h-4 w-4" />, group: "Service" },
      );
    } else if (effectiveRoles.has("cashier")) {
      items.push(
        { key: "pos", label: "POS / Billing", icon: <CreditCard className="h-4 w-4" />, group: "Counter" },
        { key: "billing", label: "Orders & Payments", icon: <Receipt className="h-4 w-4" />, group: "Counter" },
        { key: "qr_sessions", label: "Table Sessions", icon: <QrCode className="h-4 w-4" />, group: "Counter" },
        { key: "live_floor", label: "Live Floor", icon: <LayoutGrid className="h-4 w-4" />, group: "Counter" },
      );
    } else {
      items.push(
        { key: "live_floor", label: "Live Floor", icon: <LayoutGrid className="h-4 w-4" /> },
      );
    }
    return items;
  }, [effectiveRoles, isOwner, isOwnerOrManager]);

  const loadTenantBase = useCallback(async () => {
    if (!tenantId) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, brs] = await Promise.all([
        fetchTenantOverview(tenantId),
        fetchBranches(tenantId),
      ]);
      setOverview(ov);
      setBranches(brs);
      setSelectedBranchId((prev) =>
        prev && brs.some((b) => b.id === prev) ? prev : (brs[0]?.id ?? null),
      );
      setInviteBranchId((prev) =>
        prev && brs.some((b) => b.id === prev) ? prev : (brs[0]?.id ?? ""),
      );
      if (!initializedDefaultTab) {
        setActiveTab(getDefaultWorkspaceTab(new Set(ov.effective_roles)));
        setInitializedDefaultTab(true);
      }
    } catch (err) {
      setOverview(null);
      setBranches([]);
      setError(err instanceof ApiError ? err.message : "Unable to load restaurant workspace.");
    } finally {
      setLoading(false);
    }
  }, [tenantId, initializedDefaultTab]);

  useEffect(() => {
    void loadTenantBase();
  }, [loadTenantBase]);

  useEffect(() => {
    if (navItems.length > 0 && !navItems.some((t) => t.key === activeTab)) {
      setActiveTab(navItems[0].key as WorkspaceTabKey);
    }
  }, [navItems, activeTab]);

  // Live WebSocket feed for Notification Bell
  const wsState = useRealtimeSocket(
    tenantId && selectedBranchId
      ? `/ws/tenants/${tenantId}/branches/${selectedBranchId}/orders`
      : "",
    {
      enabled: Boolean(tenantId && selectedBranchId),
      onEvent: (evt) => {
        if (evt.event === "order.created" || evt.event === "qr_order.received") {
          setNotifications((prev) => [
            {
              id: `${Date.now()}-${Math.random()}`,
              title:
                evt.event === "qr_order.received"
                  ? `QR Order ${evt.order_number ?? ""}`
                  : `New Order ${evt.order_number ?? ""}`,
              detail: evt.table_label
                ? `Table ${evt.table_label} · ${evt.total_amount ?? ""}`
                : "Sent to kitchen queue",
              tone: "orange",
            },
            ...prev.slice(0, 14),
          ]);
        } else if (evt.event === "inventory.low_stock") {
          setNotifications((prev) => [
            {
              id: `${Date.now()}-${Math.random()}`,
              title: "Low Stock Alert",
              detail: String(evt.item_name ?? "An item is running low"),
              tone: "amber",
            },
            ...prev.slice(0, 14),
          ]);
        }
      },
    },
  );

  const loadStaffTab = useCallback(async () => {
    if (!tenantId || !isOwnerOrManager) return;
    try {
      const [members, invs] = await Promise.all([
        fetchStaffMembers(tenantId),
        fetchStaffInvitations(tenantId),
      ]);
      setStaffMembers(members);
      setInvitations(invs);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load staff records.");
    }
  }, [tenantId, isOwnerOrManager]);

  useEffect(() => {
    if (activeTab === "staff") {
      void loadStaffTab();
    }
  }, [activeTab, loadStaffTab]);

  if (!user || !activeMembership || !tenantId) {
    return (
      <div className="mx-auto max-w-lg py-12">
        <div className="rp-card rounded-3xl p-8 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-blue-800">
            <Store className="h-6 w-6" />
          </div>
          <h1 className="font-display text-xl font-bold text-slate-900">
            Restaurant Staff Access Required
          </h1>
          <p className="mt-2 text-sm text-slate-500">
            Your account does not have an active restaurant staff membership. Browse the
            marketplace, register your restaurant, or sign in with a staff account.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2.5">
            <Link
              to="/"
              className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950"
            >
              Browse Marketplace
            </Link>
            <Link
              to="/login?redirect=/workspace&mode=staff"
              className="rounded-full border border-[#E2E8F0] bg-white px-5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Staff Sign In
            </Link>
            <Link
              to="/register-owner"
              className="rounded-full border border-[#E2E8F0] bg-white px-5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Register Restaurant
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const handleCreateInvite = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setLastCreatedInvite(null);
    const requiresBranch = BRANCH_ONLY_ROLES.includes(inviteRole);
    const resolvedBranchId =
      inviteRole === "owner"
        ? null
        : requiresBranch
          ? inviteBranchId || branches[0]?.id || null
          : inviteBranchId || null;
    try {
      const created = await createStaffInvitation(tenantId, {
        email: inviteEmail,
        role: inviteRole,
        branch_id: resolvedBranchId,
      });
      setLastCreatedInvite(created);
      setInviteEmail("");
      setNotice(`Invitation created for ${created.email}.`);
      await loadStaffTab();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create invitation.");
    }
  };

  const handleRevokeInvite = async (invitationId: string) => {
    setError(null);
    setNotice(null);
    try {
      await revokeStaffInvitation(tenantId, invitationId);
      setNotice("Invitation revoked.");
      await loadStaffTab();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to revoke invitation.");
    }
  };

  const selectedBranch = branches.find((b) => b.id === selectedBranchId) ?? null;
  const inviteFullUrl = lastCreatedInvite
    ? `${window.location.origin}${lastCreatedInvite.invite_path}`
    : "";
  const headerMeta = TAB_TITLES[activeTab] ?? {
    title: "Restaurant Workspace",
    subtitle: "",
  };

  const headerActions = (
    <>
      <StatusBadge
        label={wsState === "connected" ? "Live WS" : "Syncing"}
        tone={wsState === "connected" ? "green" : "neutral"}
        dot
      />
      {new Set(user.memberships.map((m) => m.tenant_id)).size > 1 ? (
        <select
          value={activeMembership.membership_id}
          onChange={(e) => setActiveMembership(e.target.value)}
          aria-label="Select restaurant tenant"
          className="rp-input rounded-xl px-2.5 py-1.5 text-xs font-semibold"
        >
          {Array.from(
            new Map(user.memberships.map((m) => [m.tenant_id, m])).values(),
          ).map((m) => (
            <option key={m.membership_id} value={m.membership_id}>
              {m.tenant_name}
            </option>
          ))}
        </select>
      ) : null}
      {branches.length > 0 ? (
        <select
          value={selectedBranchId ?? ""}
          onChange={(e) => setSelectedBranchId(e.target.value)}
          aria-label="Select branch"
          className="rp-input rounded-xl px-3 py-1.5 text-xs font-semibold"
        >
          {branches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name} ({b.code})
            </option>
          ))}
        </select>
      ) : null}
    </>
  );

  return (
    <WorkspaceShell
      brandLabel={overview?.name ?? activeMembership.tenant_name}
      roleLabel={ROLE_LABELS[activeMembership.role]}
      title={headerMeta.title}
      subtitle={`${overview?.name ?? activeMembership.tenant_name}${selectedBranch ? ` · ${selectedBranch.name}` : ""} — ${headerMeta.subtitle}`}
      navItems={navItems}
      activeKey={activeTab}
      onSelectKey={(key) => setActiveTab(key as WorkspaceTabKey)}
      headerActions={headerActions}
      notifications={notifications}
    >
      {error ? (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700"
        >
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
          {notice}
        </div>
      ) : null}

      {loading && !selectedBranchId ? (
        <Skeleton className="h-72 w-full rounded-2xl" />
      ) : (
        <AnimatePresence mode="wait">
          <PageTransition key={activeTab}>
            <Suspense fallback={<Skeleton className="h-72 w-full rounded-2xl" />}>
              {activeTab === "dashboard" && isOwnerOrManager && selectedBranchId ? (
                <OwnerDashboardPanel
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  branchName={selectedBranch?.name ?? "Branch"}
                  onNavigateTab={setActiveTab}
                />
              ) : null}

              {activeTab === "pos" && selectedBranchId ? (
                <StaffPosPanel
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  brandName={overview?.name ?? activeMembership.tenant_name}
                  branchName={selectedBranch?.name ?? "Branch"}
                  currencyCode="INR"
                />
              ) : null}

              {activeTab === "live_floor" && selectedBranchId ? (
                <LiveFloorOperationsView
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  roles={effectiveRoles}
                />
              ) : null}

              {activeTab === "floor_designer" && isOwner && selectedBranchId ? (
                <FloorPlanDesignerPage tenantId={tenantId} branchId={selectedBranchId} />
              ) : null}

              {activeTab === "reservations" &&
              (isOwnerOrManager || effectiveRoles.has("waiter")) &&
              selectedBranchId ? (
                <StaffReservationsPanel
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  roles={effectiveRoles}
                />
              ) : null}

              {activeTab === "qr_sessions" &&
              (isOwnerOrManager || effectiveRoles.has("waiter") || effectiveRoles.has("cashier")) &&
              selectedBranchId ? (
                <QrManagementPanel
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  roles={effectiveRoles}
                />
              ) : null}

              {activeTab === "inventory" &&
              (isOwnerOrManager ||
                effectiveRoles.has("kitchen_staff") ||
                effectiveRoles.has("waiter")) &&
              selectedBranchId ? (
                <InventoryManagementPanel
                  tenantId={tenantId}
                  branchId={selectedBranchId}
                  roles={effectiveRoles}
                />
              ) : null}

              {activeTab === "analytics" && isOwnerOrManager ? (
                <AnalyticsDashboardPanel tenantId={tenantId} branches={branches} />
              ) : null}

              {activeTab === "orders" && isOwnerOrManager && selectedBranchId ? (
                <OrdersManagementPanel tenantId={tenantId} branchId={selectedBranchId} />
              ) : null}

              {activeTab === "kitchen" &&
              (isOwnerOrManager || effectiveRoles.has("kitchen_staff")) &&
              selectedBranchId ? (
                <KdsBoardPanel tenantId={tenantId} branchId={selectedBranchId} />
              ) : null}

              {activeTab === "service" &&
              (isOwnerOrManager || effectiveRoles.has("waiter")) &&
              selectedBranchId ? (
                <WaiterServicePanel tenantId={tenantId} branchId={selectedBranchId} />
              ) : null}

              {activeTab === "billing" &&
              (isOwnerOrManager || effectiveRoles.has("cashier")) &&
              selectedBranchId ? (
                <CashierBillingPanel tenantId={tenantId} branchId={selectedBranchId} />
              ) : null}

              {activeTab === "brands" && isOwnerOrManager ? (
                <BrandSettingsPanel
                  tenantId={tenantId}
                  canEdit={isOwner}
                  onChanged={() => void loadTenantBase()}
                />
              ) : null}

              {activeTab === "branches" && isOwnerOrManager ? (
                <BranchManagementPanel
                  tenantId={tenantId}
                  canCreateOrDeactivate={isTenantWideOwnerOrManager}
                  onChanged={() => void loadTenantBase()}
                />
              ) : null}

              {activeTab === "brand_menu" && isOwnerOrManager ? (
                <MenuManagementPanel
                  tenantId={tenantId}
                  canEditBrandMenu={isTenantWideOwnerOrManager}
                />
              ) : null}

              {activeTab === "branch_menu" && isOwnerOrManager ? (
                selectedBranchId ? (
                  <BranchMenuPanel
                    tenantId={tenantId}
                    branchId={selectedBranchId}
                    canManageOverrides={isOwnerOrManager}
                  />
                ) : (
                  <div className="rp-card rounded-2xl p-6 text-sm text-slate-500">
                    Select or create a branch to manage branch-specific menu overrides.
                  </div>
                )
              ) : null}

              {activeTab === "staff" && isOwnerOrManager ? (
                <div className="space-y-6">
                  <div className="rp-card rounded-2xl p-5">
                    <h2 className="font-display text-base font-bold text-slate-900">
                      Invite Staff Member
                    </h2>
                    <form
                      onSubmit={(e) => void handleCreateInvite(e)}
                      className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-4"
                    >
                      <input
                        type="email"
                        required
                        placeholder="staff@restaurant.com"
                        value={inviteEmail}
                        onChange={(e) => setInviteEmail(e.target.value)}
                        className="rp-input rounded-xl px-3 py-2 text-xs sm:col-span-2"
                      />
                      <select
                        value={inviteRole}
                        onChange={(e) => setInviteRole(e.target.value as RestaurantRole)}
                        className="rp-input rounded-xl px-3 py-2 text-xs"
                      >
                        {invitableRoles.map((r) => (
                          <option key={r} value={r}>
                            {ROLE_LABELS[r]}
                          </option>
                        ))}
                      </select>
                      <select
                        disabled={inviteRole === "owner"}
                        value={inviteRole === "owner" ? "" : inviteBranchId}
                        onChange={(e) => setInviteBranchId(e.target.value)}
                        className="rp-input rounded-xl px-3 py-2 text-xs disabled:opacity-50"
                      >
                        {inviteRole === "owner" || (inviteRole === "manager" && isOwner) ? (
                          <option value="">All Branches (Tenant-wide)</option>
                        ) : null}
                        {branches.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                      <button
                        type="submit"
                        className="rounded-full bg-blue-900 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-950 sm:w-fit"
                      >
                        Send Invitation
                      </button>
                    </form>

                    {lastCreatedInvite ? (
                      <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
                        <p className="font-semibold">
                          One-time invite link created (share directly with {lastCreatedInvite.email}):
                        </p>
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <code className="break-all rounded-lg bg-white px-2.5 py-1.5 text-emerald-800 border border-emerald-200">
                            {inviteFullUrl}
                          </code>
                          <button
                            type="button"
                            onClick={() => void navigator.clipboard?.writeText(inviteFullUrl)}
                            className="rounded-lg bg-emerald-600 px-3 py-1 font-semibold text-white hover:bg-emerald-700"
                          >
                            Copy
                          </button>
                        </div>
                      </div>
                    ) : null}
                  </div>

                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    <div className="rp-card rounded-2xl p-5">
                      <h2 className="font-display text-base font-bold text-slate-900">
                        Active Staff
                      </h2>
                      <ul className="mt-3 space-y-2">
                        {staffMembers.map((m) => (
                          <li
                            key={m.membership_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5 text-xs"
                          >
                            <div>
                              <p className="font-semibold text-slate-900">{m.full_name}</p>
                              <p className="text-slate-500">{m.email}</p>
                            </div>
                            <div className="text-right">
                              <StatusBadge label={ROLE_LABELS[m.role]} tone="orange" />
                              <p className="mt-1 text-[11px] text-slate-500">
                                {m.branch_name || "All branches"}
                              </p>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="rp-card rounded-2xl p-5">
                      <h2 className="font-display text-base font-bold text-slate-900">
                        Invitations
                      </h2>
                      {invitations.length === 0 ? (
                        <p className="mt-3 text-xs text-slate-500">No invitations sent yet.</p>
                      ) : (
                        <ul className="mt-3 space-y-2">
                          {invitations.map((inv) => (
                            <li
                              key={inv.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5 text-xs"
                            >
                              <div>
                                <p className="font-semibold text-slate-900">{inv.email}</p>
                                <p className="text-slate-500">
                                  {ROLE_LABELS[inv.role]} · {inv.branch_name || "All branches"}
                                </p>
                              </div>
                              <div className="flex items-center gap-2">
                                <StatusBadge label={inv.status} tone="neutral" />
                                {inv.status === "pending" ? (
                                  <button
                                    type="button"
                                    onClick={() => void handleRevokeInvite(inv.id)}
                                    className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-0.5 font-semibold text-rose-700 hover:bg-rose-100"
                                  >
                                    Revoke
                                  </button>
                                ) : null}
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </div>
              ) : null}
            </Suspense>
          </PageTransition>
        </AnimatePresence>
      )}
    </WorkspaceShell>
  );
}
