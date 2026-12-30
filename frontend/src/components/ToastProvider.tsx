import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { SPRING_BOUNCY, SPRING_CONTROLS } from "@/lib/motion";

export type ToastTone = "info" | "success" | "warning" | "error";

interface ToastItem {
  id: string;
  title: string;
  message?: string;
  tone: ToastTone;
}

interface ToastContextValue {
  pushToast: (toast: Omit<ToastItem, "id">) => void;
}

const TOAST_DURATION_MS = 5200;
const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((toast: Omit<ToastItem, "id">) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, TOAST_DURATION_MS);
  }, []);

  const value = useMemo(() => ({ pushToast }), [pushToast]);

  const toneStyles: Record<ToastTone, { card: string; bar: string; icon: ReactNode }> = {
    success: {
      card: "border-emerald-200/90 text-slate-900",
      bar: "bg-emerald-500",
      icon: <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />,
    },
    warning: {
      card: "border-amber-200/90 text-slate-900",
      bar: "bg-amber-500",
      icon: <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />,
    },
    error: {
      card: "border-rose-200/90 text-slate-900",
      bar: "bg-rose-500",
      icon: <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />,
    },
    info: {
      card: "border-blue-200/90 text-slate-900",
      bar: "bg-blue-900",
      icon: <Info className="h-4 w-4 shrink-0 text-blue-800" />,
    },
  };

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="rp-no-print pointer-events-none fixed right-4 bottom-4 z-[80] flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
      >
        <AnimatePresence mode="popLayout">
          {toasts.map((t) => {
            const style = toneStyles[t.tone];
            return (
              <motion.div
                key={t.id}
                layout
                initial={{ opacity: 0, y: 18, scale: 0.92, filter: "blur(4px)" }}
                animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
                exit={{ opacity: 0, x: 28, scale: 0.94, filter: "blur(3px)" }}
                transition={SPRING_CONTROLS}
                className={`rp-dock-glass pointer-events-auto relative overflow-hidden rounded-2xl border p-3.5 ${style.card}`}
              >
                <div className="flex items-start gap-2.5">
                  <motion.span
                    initial={{ scale: 0.5, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    transition={SPRING_BOUNCY}
                    className="mt-0.5 flex shrink-0"
                  >
                    {style.icon}
                  </motion.span>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-semibold text-slate-900">{t.title}</p>
                    {t.message ? (
                      <p className="mt-0.5 text-xs text-slate-500">{t.message}</p>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    onClick={() => dismiss(t.id)}
                    className="rounded-lg p-0.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 active:scale-90"
                    aria-label="Dismiss notification"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <motion.div
                  aria-hidden="true"
                  initial={{ scaleX: 1 }}
                  animate={{ scaleX: 0 }}
                  transition={{ duration: TOAST_DURATION_MS / 1000, ease: "linear" }}
                  style={{ transformOrigin: "left center" }}
                  className={`absolute right-0 bottom-0 left-0 h-[2px] opacity-75 ${style.bar}`}
                />
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
