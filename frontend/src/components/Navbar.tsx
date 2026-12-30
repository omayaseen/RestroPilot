import { AnimatePresence, motion } from "framer-motion";
import {
  CalendarDays,
  ChevronDown,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  ShoppingBag,
  Store,
  User,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useState } from "react";
import { RollingNumber } from "@/components/ui/MotionPrimitives";
import { useAuth } from "@/features/auth/context/AuthContext";
import { ROLE_LABELS } from "@/features/auth/types/auth";
import { isStaffUser } from "@/features/auth/utils/roleRouting";
import { useCart } from "@/features/marketplace/context/CartContext";
import { env } from "@/lib/env";
import { SPRING_BOUNCY, SPRING_CONTROLS, SPRING_SNAPPY } from "@/lib/motion";
import { Link, useRouter } from "@/lib/router";

export function Navbar() {
  const { user, isAuthenticated, activeMembership, logout } = useAuth();
  const { itemCount } = useCart();
  const { pathname, navigate } = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);

  const handleLogout = async () => {
    setAccountOpen(false);
    setMobileOpen(false);
    await logout();
    navigate("/");
  };

  const navLinkClass = (target: string) =>
    `relative rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
      pathname === target
        ? "text-blue-900"
        : "text-slate-600 hover:text-slate-900"
    }`;

  const renderTopNavLink = (target: string, label: string) => {
    const active = pathname === target;
    return (
      <Link to={target} className={navLinkClass(target)}>
        {active ? (
          <motion.span
            layoutId="rp-top-nav-pill"
            transition={SPRING_CONTROLS}
            className="absolute inset-0 rounded-full border border-blue-200/80 bg-blue-50/90 shadow-2xs"
          />
        ) : null}
        <span className="relative z-10">{label}</span>
      </Link>
    );
  };

  const staff = isStaffUser(user);

  return (
    <header className="rp-glass rp-no-print sticky top-0 z-40 border-b">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-6">
          <Link to="/" className="group flex items-center gap-2.5">
            <motion.div
              whileHover={{ scale: 1.07, rotate: -4 }}
              whileTap={{ scale: 0.94 }}
              transition={SPRING_SNAPPY}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-900 to-blue-700 text-white shadow-sm shadow-blue-950/25"
            >
              <UtensilsCrossed className="h-4 w-4" />
            </motion.div>
            <div className="leading-tight">
              <span className="font-display block text-base font-bold tracking-tight text-slate-900">
                {env.appName}
              </span>
              <span className="hidden text-[10px] font-medium tracking-wide text-slate-500 sm:block">
                Dining &amp; Ordering
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
            {renderTopNavLink("/", "Explore")}
            {isAuthenticated ? (
              <>
                {renderTopNavLink("/orders", "My Orders")}
                {renderTopNavLink("/reservations", "Reservations")}
              </>
            ) : (
              renderTopNavLink("/register-owner", "For Restaurants")
            )}
            {isAuthenticated && staff ? (
              <Link
                to="/workspace"
                className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800 transition hover:bg-blue-100"
              >
                <LayoutDashboard className="h-3.5 w-3.5" />
                Workspace
              </Link>
            ) : null}
            {user?.is_platform_admin ? (
              <Link
                to="/admin/applications"
                className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                Admin
              </Link>
            ) : null}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          <Link
            to="/checkout"
            className="rp-btn-tactile group inline-flex items-center gap-2 rounded-full bg-blue-900 px-3.5 py-2 text-xs font-semibold text-white shadow-sm shadow-blue-900/20 hover:bg-blue-950"
          >
            <ShoppingBag className="h-3.5 w-3.5 transition-transform duration-200 group-hover:-rotate-6" />
            <span className="hidden sm:inline">Cart</span>
            <motion.span
              key={itemCount}
              initial={{ scale: 0.75 }}
              animate={{ scale: 1 }}
              transition={SPRING_BOUNCY}
              className="flex h-5 min-w-5 items-center justify-center rounded-full bg-white px-1.5 text-[10px] font-bold text-blue-900"
            >
              <RollingNumber value={itemCount} />
            </motion.span>
          </Link>

          {isAuthenticated && user ? (
            <div className="relative hidden md:block">
              <button
                type="button"
                onClick={() => setAccountOpen((prev) => !prev)}
                className="rp-btn-tactile inline-flex items-center gap-2 rounded-full border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 shadow-xs hover:border-blue-200"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-100 text-[10px] font-bold text-blue-800">
                  {user.full_name.slice(0, 1).toUpperCase()}
                </span>
                <span className="max-w-28 truncate">{user.full_name.split(" ")[0]}</span>
                <motion.span
                  animate={{ rotate: accountOpen ? 180 : 0 }}
                  transition={SPRING_SNAPPY}
                  className="flex items-center"
                >
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </motion.span>
              </button>

              <AnimatePresence>
                {accountOpen ? (
                  <motion.div
                    initial={{ opacity: 0, y: 6, scale: 0.95, filter: "blur(4px)" }}
                    animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
                    exit={{ opacity: 0, y: 4, scale: 0.96, filter: "blur(2px)" }}
                    transition={SPRING_CONTROLS}
                    style={{ transformOrigin: "top right" }}
                    className="rp-dock-glass absolute right-0 mt-2 w-56 rounded-2xl p-1.5"
                  >
                    <div className="border-b border-slate-100 px-3 py-2">
                      <p className="truncate text-xs font-semibold text-slate-900">
                        {user.full_name}
                      </p>
                      <p className="truncate text-[11px] text-slate-500">{user.email}</p>
                      {activeMembership ? (
                        <span className="mt-1 inline-block rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-800">
                          {ROLE_LABELS[activeMembership.role]}
                        </span>
                      ) : null}
                    </div>
                    <Link
                      to="/profile"
                      onClick={() => setAccountOpen(false)}
                      className="mt-1 flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <User className="h-3.5 w-3.5 text-slate-400" />
                      Profile
                    </Link>
                    <Link
                      to="/orders"
                      onClick={() => setAccountOpen(false)}
                      className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <ShoppingBag className="h-3.5 w-3.5 text-slate-400" />
                      My Orders
                    </Link>
                    <Link
                      to="/reservations"
                      onClick={() => setAccountOpen(false)}
                      className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <CalendarDays className="h-3.5 w-3.5 text-slate-400" />
                      Reservations
                    </Link>
                    <Link
                      to="/applications"
                      onClick={() => setAccountOpen(false)}
                      className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Store className="h-3.5 w-3.5 text-slate-400" />
                      Applications
                    </Link>
                    <button
                      type="button"
                      onClick={() => void handleLogout()}
                      className="mt-1 flex w-full items-center gap-2 rounded-xl border-t border-slate-100 px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign out
                    </button>
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
          ) : (
            <div className="hidden items-center gap-2 md:flex">
              <Link
                to="/login"
                className="rounded-full border border-[#E2E8F0] bg-white px-4 py-2 text-xs font-semibold text-slate-700 transition hover:border-blue-200 hover:text-blue-900"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                className="rounded-full bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
              >
                Register
              </Link>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#E2E8F0] bg-white text-slate-700 md:hidden"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen ? (
          <motion.nav
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden border-t border-[#E2E8F0] bg-white md:hidden"
            aria-label="Mobile navigation"
          >
            <div className="space-y-1 px-4 py-3 text-sm">
              <Link
                to="/"
                onClick={() => setMobileOpen(false)}
                className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
              >
                Explore Restaurants
              </Link>
              {isAuthenticated ? (
                <>
                  <Link
                    to="/orders"
                    onClick={() => setMobileOpen(false)}
                    className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
                  >
                    My Orders
                  </Link>
                  <Link
                    to="/reservations"
                    onClick={() => setMobileOpen(false)}
                    className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
                  >
                    Reservations
                  </Link>
                  <Link
                    to="/profile"
                    onClick={() => setMobileOpen(false)}
                    className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
                  >
                    Profile
                  </Link>
                  <Link
                    to="/applications"
                    onClick={() => setMobileOpen(false)}
                    className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
                  >
                    Applications
                  </Link>
                  {staff ? (
                    <Link
                      to="/workspace"
                      onClick={() => setMobileOpen(false)}
                      className="block rounded-xl bg-blue-50 px-3 py-2 font-semibold text-blue-800"
                    >
                      Open Staff Workspace
                    </Link>
                  ) : null}
                  {user?.is_platform_admin ? (
                    <Link
                      to="/admin/applications"
                      onClick={() => setMobileOpen(false)}
                      className="block rounded-xl bg-indigo-50 px-3 py-2 font-semibold text-indigo-700"
                    >
                      Platform Admin
                    </Link>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="mt-2 block w-full rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-left font-semibold text-rose-700"
                  >
                    Sign out
                  </button>
                </>
              ) : (
                <>
                  <Link
                    to="/register-owner"
                    onClick={() => setMobileOpen(false)}
                    className="block rounded-xl px-3 py-2 font-medium text-slate-800 hover:bg-blue-50"
                  >
                    For Restaurants
                  </Link>
                  <div className="mt-2 grid grid-cols-2 gap-2 pt-2">
                    <Link
                      to="/login"
                      onClick={() => setMobileOpen(false)}
                      className="rounded-xl border border-[#E2E8F0] py-2 text-center text-xs font-semibold text-slate-800"
                    >
                      Sign in
                    </Link>
                    <Link
                      to="/register"
                      onClick={() => setMobileOpen(false)}
                      className="rounded-xl bg-blue-900 py-2 text-center text-xs font-semibold text-white"
                    >
                      Register
                    </Link>
                  </div>
                </>
              )}
            </div>
          </motion.nav>
        ) : null}
      </AnimatePresence>
    </header>
  );
}
