import { AnimatePresence, motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  LogOut,
  Menu,
  Pin,
  PinOff,
  Store,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { BellIconButton } from "@/components/ui/MotionPrimitives";
import { useAuth } from "@/features/auth/context/AuthContext";
import { SPRING_CONTROLS, SPRING_SNAPPY } from "@/lib/motion";
import { Link, useRouter } from "@/lib/router";

export interface WorkspaceNavItem {
  key: string;
  label: string;
  icon: ReactNode;
  group?: string;
  badge?: number;
}

export interface WorkspaceNotification {
  id: string;
  title: string;
  detail: string;
  time?: string;
  tone?: "orange" | "green" | "amber" | "blue";
}

export function WorkspaceShell({
  brandLabel,
  roleLabel,
  title,
  subtitle,
  navItems,
  activeKey,
  onSelectKey,
  headerActions,
  notifications = [],
  children,
}: {
  brandLabel: string;
  roleLabel: string;
  title: string;
  subtitle?: string;
  navItems: WorkspaceNavItem[];
  activeKey: string;
  onSelectKey: (key: string) => void;
  headerActions?: ReactNode;
  notifications?: WorkspaceNotification[];
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const { navigate } = useRouter();
  const [hovered, setHovered] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifContainerRef = useRef<HTMLDivElement>(null);
  const notifTriggerRef = useRef<HTMLButtonElement>(null);
  const notifDialogRef = useRef<HTMLDivElement>(null);
  const notifPanelId = "workspace-activity-center";
  const notifTitleId = "workspace-activity-center-title";

  const closeNotif = useCallback((restoreFocus = false) => {
    setNotifOpen(false);
    if (restoreFocus) {
      window.requestAnimationFrame(() => notifTriggerRef.current?.focus());
    }
  }, []);

  useEffect(() => {
    if (!notifOpen) return;
    notifDialogRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeNotif(true);
      }
    };

    const handlePointerDown = (event: PointerEvent) => {
      if (
        notifContainerRef.current &&
        !notifContainerRef.current.contains(event.target as Node)
      ) {
        closeNotif(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [notifOpen, closeNotif]);

  const expanded = hovered || pinned;

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  const renderNavList = (isExpanded: boolean, onItemClick?: () => void) => {
    let lastGroup: string | undefined;
    return (
      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3" aria-label="Workspace navigation">
        {navItems.map((item) => {
          const isActive = item.key === activeKey;
          const showGroupHeader = item.group && item.group !== lastGroup;
          lastGroup = item.group;
          return (
            <div key={item.key}>
              {showGroupHeader && isExpanded ? (
                <p className="mt-3 mb-1 px-2.5 text-[10px] font-bold uppercase tracking-widest text-slate-400">
                  {item.group}
                </p>
              ) : null}
              <button
                type="button"
                title={!isExpanded ? item.label : undefined}
                onClick={() => {
                  onSelectKey(item.key);
                  onItemClick?.();
                }}
                className={`group relative flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-left text-xs font-semibold transition ${
                  isActive
                    ? "text-blue-800"
                    : "text-slate-600 hover:bg-[#F1F5F9]/80 hover:text-slate-900"
                }`}
              >
                {isActive ? (
                  <motion.span
                    layoutId={onItemClick ? "rp-nav-mobile-active" : "rp-nav-active"}
                    transition={SPRING_CONTROLS}
                    className="absolute inset-0 rounded-xl border border-blue-200/80 bg-blue-50/90 shadow-2xs"
                  />
                ) : null}
                <span
                  className={`relative z-10 flex h-5 w-5 shrink-0 items-center justify-center transition-transform duration-200 group-hover:scale-110 ${
                    isActive ? "text-blue-900" : "text-slate-500 group-hover:text-slate-800"
                  }`}
                >
                  {item.icon}
                </span>
                <AnimatePresence initial={false}>
                  {isExpanded ? (
                    <motion.span
                      initial={{ opacity: 0, x: -6 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -6 }}
                      transition={{ duration: 0.14 }}
                      className="relative z-10 flex-1 truncate whitespace-nowrap"
                    >
                      {item.label}
                    </motion.span>
                  ) : null}
                </AnimatePresence>
                {isExpanded && item.badge && item.badge > 0 ? (
                  <span className="relative z-10 rounded-full bg-blue-900 px-1.5 py-0.5 text-[10px] font-bold text-white">
                    {item.badge}
                  </span>
                ) : null}
              </button>
            </div>
          );
        })}
      </nav>
    );
  };

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Desktop Hover-Expandable Collapsible Sidebar */}
      <motion.aside
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
        animate={{ width: expanded ? 252 : 72 }}
        transition={SPRING_CONTROLS}
        className="rp-no-print sticky top-0 z-30 hidden h-screen shrink-0 flex-col border-r border-[#E2E8F0] bg-white shadow-xs lg:flex"
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-[#E2E8F0] px-4">
          <Link to="/" className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-900 to-blue-700 text-white shadow-sm shadow-blue-950/20">
              <UtensilsCrossed className="h-4 w-4" />
            </div>
            <AnimatePresence initial={false}>
              {expanded ? (
                <motion.div
                  initial={{ opacity: 0, x: -4 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -4 }}
                  transition={{ duration: 0.14 }}
                  className="min-w-0 overflow-hidden"
                >
                  <p className="font-display truncate text-sm font-extrabold text-slate-900">
                    RestroPilot
                  </p>
                  <p className="truncate text-[10px] font-medium text-slate-500">{brandLabel}</p>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </Link>

          {expanded ? (
            <button
              type="button"
              onClick={() => setPinned((prev) => !prev)}
              title={pinned ? "Unpin sidebar (auto-collapse)" : "Pin sidebar open"}
              aria-label={pinned ? "Unpin sidebar" : "Pin sidebar"}
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              {pinned ? <PinOff className="h-3.5 w-3.5" /> : <Pin className="h-3.5 w-3.5" />}
            </button>
          ) : null}
        </div>

        {renderNavList(expanded)}

        {/* Sidebar Footer */}
        <div className="space-y-1 border-t border-[#E2E8F0] p-2.5">
          <Link
            to="/"
            title={!expanded ? "Customer Marketplace" : undefined}
            className="flex items-center gap-3 rounded-xl px-2.5 py-2 text-xs font-semibold text-slate-600 transition hover:bg-[#F1F5F9] hover:text-slate-900"
          >
            <Store className="h-4 w-4 shrink-0 text-slate-500" />
            {expanded ? <span className="truncate">Marketplace</span> : null}
          </Link>
          <button
            type="button"
            onClick={() => void handleLogout()}
            title={!expanded ? "Sign out" : undefined}
            className="flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-xs font-semibold text-rose-600 transition hover:bg-rose-50"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {expanded ? <span className="truncate">Sign out</span> : null}
          </button>
          <button
            type="button"
            onClick={() => setPinned((prev) => !prev)}
            className="flex w-full items-center justify-center rounded-xl py-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 active:scale-95"
            aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
          >
            <motion.span
              animate={{ rotate: expanded ? 0 : 180 }}
              transition={SPRING_SNAPPY}
              className="flex items-center"
            >
              {expanded ? <ChevronLeft className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            </motion.span>
          </button>
        </div>
      </motion.aside>

      {/* Mobile / Tablet Slide-Over Drawer */}
      <AnimatePresence>
        {mobileOpen ? (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 bg-slate-950/45 backdrop-blur-xs"
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ type: "spring", stiffness: 360, damping: 34 }}
              className="relative z-10 flex h-full w-72 max-w-[82vw] flex-col bg-white shadow-2xl"
            >
              <div className="flex h-16 items-center justify-between border-b border-[#E2E8F0] px-4">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-900 text-white">
                    <UtensilsCrossed className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="font-display text-sm font-extrabold text-slate-900">RestroPilot</p>
                    <p className="text-[10px] text-slate-500">{brandLabel}</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation drawer"
                  className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              {renderNavList(true, () => setMobileOpen(false))}
              <div className="space-y-1 border-t border-[#E2E8F0] p-3">
                <Link
                  to="/"
                  onClick={() => setMobileOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-[#F1F5F9]"
                >
                  <Store className="h-4 w-4 text-slate-500" />
                  Customer Marketplace
                </Link>
                <button
                  type="button"
                  onClick={() => void handleLogout()}
                  className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                >
                  <LogOut className="h-4 w-4" />
                  Sign out
                </button>
              </div>
            </motion.aside>
          </div>
        ) : null}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Workspace Bar */}
        <header className="rp-glass rp-no-print sticky top-0 z-20 flex min-h-16 flex-wrap items-center justify-between gap-3 border-b px-4 py-2.5 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#E2E8F0] bg-white text-slate-700 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-display truncate text-lg font-extrabold text-slate-900 sm:text-xl">
                  {title}
                </h1>
                <span className="hidden rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[10px] font-bold text-blue-800 sm:inline-block">
                  {roleLabel}
                </span>
              </div>
              {subtitle ? (
                <p className="truncate text-[11px] font-medium text-slate-500">{subtitle}</p>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {headerActions}

            {/* Notification Bell */}
            <div ref={notifContainerRef} className="sm:relative">
              <BellIconButton
                count={notifications.length}
                active={notifOpen}
                buttonRef={notifTriggerRef}
                ariaControls={notifPanelId}
                ariaHasPopup="dialog"
                onClick={() => setNotifOpen((prev) => !prev)}
              />

              <AnimatePresence>
                {notifOpen ? (
                  <motion.div
                    ref={notifDialogRef}
                    id={notifPanelId}
                    role="dialog"
                    aria-modal="false"
                    aria-labelledby={notifTitleId}
                    tabIndex={-1}
                    initial={{ opacity: 0, y: 6, scale: 0.95, filter: "blur(4px)" }}
                    animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
                    exit={{ opacity: 0, y: 4, scale: 0.96, filter: "blur(2px)" }}
                    transition={SPRING_CONTROLS}
                    style={{ transformOrigin: "top right" }}
                    className="rp-dock-glass absolute inset-x-3 top-full z-40 mt-2 rounded-2xl p-3 focus:outline-none sm:inset-x-auto sm:right-0 sm:w-80 sm:max-w-[90vw]"
                  >
                    <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                      <p id={notifTitleId} className="text-xs font-bold text-slate-900">
                        Activity Center
                      </p>
                      <button
                        type="button"
                        onClick={() => closeNotif(true)}
                        aria-label="Close Activity Center"
                        className="text-[11px] font-medium text-slate-400 hover:text-slate-700"
                      >
                        Close
                      </button>
                    </div>
                    {notifications.length === 0 ? (
                      <p className="py-6 text-center text-xs text-slate-400">
                        You&apos;re all caught up!
                      </p>
                    ) : (
                      <ul className="mt-2 max-h-64 space-y-1.5 overflow-y-auto">
                        {notifications.map((n, idx) => (
                          <motion.li
                            key={n.id}
                            initial={{ opacity: 0, y: 6 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ ...SPRING_CONTROLS, delay: idx * 0.03 }}
                            className="rounded-xl border border-slate-100 bg-[#F8FAFC]/90 px-3 py-2 text-xs transition hover:border-blue-200/70 hover:bg-blue-50/40"
                          >
                            <p className="font-semibold text-slate-900">{n.title}</p>
                            <p className="mt-0.5 text-[11px] text-slate-500">{n.detail}</p>
                          </motion.li>
                        ))}
                      </ul>
                    )}
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>

            {user ? (
              <div className="hidden items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white px-2.5 py-1.5 sm:flex">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100 text-[10px] font-bold text-blue-800">
                  {user.full_name.slice(0, 1).toUpperCase()}
                </span>
                <span className="max-w-28 truncate text-xs font-semibold text-slate-800">
                  {user.full_name.split(" ")[0]}
                </span>
              </div>
            ) : null}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
