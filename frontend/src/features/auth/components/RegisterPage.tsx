import { ArrowRight, Eye, EyeOff, Loader2, UtensilsCrossed } from "lucide-react";
import { useState, type FormEvent } from "react";
import { PageTransition } from "@/components/ui/PageTransition";
import { useAuth } from "@/features/auth/context/AuthContext";
import { getPostAuthRoute } from "@/features/auth/utils/roleRouting";
import { ApiError } from "@/lib/apiClient";
import { Link, useRouter } from "@/lib/router";

export function RegisterPage() {
  const { register } = useAuth();
  const { navigate, search } = useRouter();
  const redirectTarget = new URLSearchParams(search).get("redirect");

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await register({
        full_name: fullName,
        email,
        phone: phone.trim() || undefined,
        password,
      });
      navigate(getPostAuthRoute(created, redirectTarget));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageTransition className="mx-auto max-w-md py-4 pb-12">
      <div className="rp-card rounded-[28px] p-7">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-blue-900 text-white shadow-sm">
            <UtensilsCrossed className="h-4 w-4" />
          </div>
          <div>
            <h1 className="font-display text-xl font-extrabold text-slate-900">
              Create your account
            </h1>
            <p className="text-xs text-slate-500">Order, reserve, and track across restaurants.</p>
          </div>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">Full name *</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Taylor Brooks"
              className="rp-input w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">Email *</label>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="rp-input w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">
              Phone <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+1 555-0100"
              className="rp-input w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700">Password *</label>
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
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
            className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-blue-900 py-3 text-sm font-semibold text-white shadow-sm shadow-blue-900/20 transition hover:bg-blue-950 disabled:opacity-60"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Creating account...
              </>
            ) : (
              <>
                Create account
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-between text-xs text-slate-500">
          <Link
            to={
              redirectTarget ? `/login?redirect=${encodeURIComponent(redirectTarget)}` : "/login"
            }
            className="font-semibold text-blue-800 hover:underline"
          >
            Already have an account?
          </Link>
          <Link to="/register-owner" className="font-medium hover:text-blue-900 hover:underline">
            Own a restaurant?
          </Link>
        </div>
      </div>
    </PageTransition>
  );
}
