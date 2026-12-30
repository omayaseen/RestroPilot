import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Eye,
  EyeOff,
  HelpCircle,
  Loader2,
  ShieldCheck,
  Sparkles,
  Store,
  User,
  UtensilsCrossed,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { FoodImage } from "@/components/ui/FoodImage";
import { SegmentedPillTabs } from "@/components/ui/MotionPrimitives";
import { PageTransition } from "@/components/ui/PageTransition";
import { useAuth } from "@/features/auth/context/AuthContext";
import { getPostAuthRoute } from "@/features/auth/utils/roleRouting";
import { fetchDemoInfo, type DemoAccountInfo } from "@/features/demo/api/demoApi";
import { ApiError } from "@/lib/apiClient";
import { SPRING_CONTROLS } from "@/lib/motion";
import { Link, useRouter } from "@/lib/router";

export function LoginPage() {
  const { login } = useAuth();
  const { navigate, search } = useRouter();
  const params = new URLSearchParams(search);
  const redirectTarget = params.get("redirect");
  const initialMode = params.get("mode") === "staff" ? "staff" : "customer";

  const [mode, setMode] = useState<"customer" | "staff">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showForgotInfo, setShowForgotInfo] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccountInfo[]>([]);
  const [ownerAccounts, setOwnerAccounts] = useState<DemoAccountInfo[]>([]);

  useEffect(() => {
    void fetchDemoInfo().then((info) => {
      if (info.demo_mode) {
        setDemoAccounts(info.accounts);
        setOwnerAccounts(info.owner_accounts ?? []);
      }
    });
  }, []);

  const handleQuickDemoLogin = async (acc: DemoAccountInfo) => {
    setError(null);
    setSubmitting(true);
    try {
      const signedIn = await login({ email: acc.email, password: acc.password });
      navigate(getPostAuthRoute(signedIn, redirectTarget));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Demo login failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const signedIn = await login({ email, password });
      navigate(getPostAuthRoute(signedIn, redirectTarget));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid email or password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageTransition className="mx-auto max-w-5xl pb-10">
      <div className="rp-card grid grid-cols-1 overflow-hidden rounded-[28px] lg:grid-cols-12">
        {/* Warm Culinary Left Panel */}
        <div className="relative hidden flex-col justify-between overflow-hidden bg-slate-900 p-8 text-white lg:col-span-5 lg:flex">
          <FoodImage
            src="/images/nori-ramen-cover.jpg"
            alt="RestroPilot warm dining experience"
            className="absolute inset-0 h-full w-full opacity-55"
            eager
          />
          <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-950/50 to-slate-950/40" />

          <div className="relative flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-900 text-white shadow-md">
              <UtensilsCrossed className="h-4 w-4" />
            </div>
            <span className="font-display text-lg font-bold tracking-tight">RestroPilot</span>
          </div>

          <div className="relative space-y-3">
            <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold backdrop-blur-xs">
              <Sparkles className="h-3 w-3 text-amber-300" />
              One platform, every seat
            </span>
            <h2 className="font-display text-2xl font-extrabold leading-snug">
              Great hospitality starts with effortless ordering.
            </h2>
            <p className="text-xs leading-relaxed text-slate-200">
              Diners browse, customize, reserve, and track orders in real time — while owners,
              kitchens, waiters, cashiers, and admins collaborate in tailored workspaces.
            </p>
            <div className="flex items-center gap-2 pt-2 text-[11px] text-amber-200">
              <ShieldCheck className="h-4 w-4" />
              Strict tenant isolation &amp; role-based access
            </div>
          </div>
        </div>

        {/* Right Form Panel */}
        <div className="p-6 sm:p-8 lg:col-span-7">
          <div className="mb-5">
            <h1 className="font-display text-2xl font-extrabold text-slate-900">Welcome back</h1>
            <p className="mt-1 text-sm text-slate-500">
              {mode === "customer"
                ? "Sign in to confirm orders, manage reservations, and track deliveries."
                : "Sign in to access your restaurant operations workspace or admin console."}
            </p>
          </div>

          {/* Customer / Restaurant Staff Switcher */}
          <div className="mb-5">
            <SegmentedPillTabs
              layoutId="rp-login-mode-pill"
              variant="light"
              value={mode}
              onChange={setMode}
              className="w-full"
              options={[
                { value: "customer", label: "Customer", icon: <User className="h-3.5 w-3.5" /> },
                {
                  value: "staff",
                  label: "Restaurant Staff / Admin",
                  icon: <Store className="h-3.5 w-3.5" />,
                },
              ]}
            />
          </div>

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-xs font-semibold text-slate-700">
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={
                  mode === "customer" ? "you@example.com" : "staff@yourrestaurant.com"
                }
                className="rp-input w-full rounded-xl px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="login-password" className="text-xs font-semibold text-slate-700">
                  Password
                </label>
                <button
                  type="button"
                  onClick={() => setShowForgotInfo((prev) => !prev)}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-800 hover:underline"
                >
                  <HelpCircle className="h-3 w-3" />
                  Forgot password?
                </button>
              </div>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="rp-input w-full rounded-xl py-2.5 pr-10 pl-3.5 text-sm"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute top-1/2 right-3 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <AnimatePresence>
              {showForgotInfo ? (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="overflow-hidden rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900"
                >
                  Automated email password recovery is not enabled in this build yet. For staff
                  accounts, ask your Restaurant Owner or Platform Admin for a reset. In demo mode,
                  use any Quick Demo Sign-In button below (password:{" "}
                  <code className="font-mono font-semibold">DemoPass123!</code>).
                </motion.div>
              ) : null}
            </AnimatePresence>

            {error ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
              >
                {error}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={submitting}
              className="rp-btn-tactile inline-flex w-full items-center justify-center gap-2 rounded-full bg-blue-900 py-3 text-sm font-semibold text-white shadow-sm shadow-blue-900/20 hover:bg-blue-950 disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Signing in...
                </>
              ) : (
                <>
                  Sign in
                  <ArrowRight className="rp-arrow-hover h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <Link
              to={
                redirectTarget
                  ? `/register?redirect=${encodeURIComponent(redirectTarget)}`
                  : "/register"
              }
              className="font-semibold text-blue-800 hover:underline"
            >
              Create customer account
            </Link>
            <Link to="/register-owner" className="font-semibold text-slate-700 hover:text-blue-900 hover:underline">
              Register a restaurant
            </Link>
          </div>

          {demoAccounts.length > 0 ? (
            <div className="mt-6 rounded-2xl border border-blue-200/80 bg-[#EFF6FF] p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-blue-900">
                  Quick Demo Sign-In
                </p>
                <span className="rounded-full bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                  DemoPass123!
                </span>
              </div>
              <p className="mt-0.5 text-[11px] text-slate-600">
                One-click role login (shown only when DEMO_MODE=true).
              </p>
              <div className="mt-3 grid grid-cols-1 gap-1.5">
                {demoAccounts.map((acc) => (
                  <motion.button
                    key={acc.email}
                    type="button"
                    disabled={submitting}
                    whileHover={{ x: 2 }}
                    whileTap={{ scale: 0.985 }}
                    transition={SPRING_CONTROLS}
                    onClick={() => void handleQuickDemoLogin(acc)}
                    className="flex items-center justify-between gap-3 rounded-xl border border-blue-200/70 bg-white px-3 py-2 text-left text-xs shadow-2xs transition hover:border-blue-500 hover:bg-blue-50/80 disabled:opacity-50"
                  >
                    <span className="shrink-0 font-semibold text-slate-900">{acc.role_label}</span>
                    <span className="break-all font-mono text-[10px] text-slate-500 sm:break-normal">
                      {acc.email}
                    </span>
                  </motion.button>
                ))}
              </div>
              {ownerAccounts.length > 1 ? (
                <div className="mt-3 border-t border-blue-200/70 pt-3">
                  <p className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-blue-900/80">
                    Switch Brand Owner ({ownerAccounts.length} Kozhikode Brands)
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {ownerAccounts.map((acc) => (
                      <motion.button
                        key={acc.email}
                        type="button"
                        disabled={submitting}
                        whileHover={{ y: -1, scale: 1.02 }}
                        whileTap={{ scale: 0.96 }}
                        transition={SPRING_CONTROLS}
                        onClick={() => void handleQuickDemoLogin(acc)}
                        title={`${acc.full_name} (${acc.email})`}
                        className="rounded-full border border-blue-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-blue-900 transition hover:border-blue-600 hover:bg-blue-900 hover:text-white disabled:opacity-50"
                      >
                        {acc.role_label}
                      </motion.button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </PageTransition>
  );
}
