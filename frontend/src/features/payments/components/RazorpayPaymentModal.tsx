import { motion } from "framer-motion";
import { CheckCircle2, CreditCard, ShieldCheck, X, XCircle } from "lucide-react";
import { useState } from "react";
import {
  createRazorpayOrder,
  simulateMockRazorpayCheckout,
} from "@/features/payments/api/paymentsApi";
import type { RazorpayOrderCreateResponse } from "@/features/payments/types/payment";
import { ApiError } from "@/lib/apiClient";

export function RazorpayPaymentModal({
  orderId,
  orderNumber,
  amount,
  currencyCode,
  onClose,
  onSuccess,
  onFailure,
}: {
  orderId: string;
  orderNumber: string;
  amount: string;
  currencyCode: string;
  onClose: () => void;
  onSuccess: () => void;
  onFailure: (msg: string) => void;
}) {
  const [rzpOrder, setRzpOrder] = useState<RazorpayOrderCreateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleStart = async () => {
    setBusy(true);
    setError(null);
    try {
      const init = await createRazorpayOrder(orderId);
      setRzpOrder(init);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not initialize payment.");
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateSuccess = async () => {
    if (!rzpOrder) return;
    setBusy(true);
    setError(null);
    try {
      await simulateMockRazorpayCheckout(orderId, rzpOrder.razorpay_order_id, true);
      onSuccess();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Payment verification failed.";
      setError(msg);
      onFailure(msg);
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateFailure = async () => {
    if (!rzpOrder) return;
    setBusy(true);
    setError(null);
    try {
      await simulateMockRazorpayCheckout(orderId, rzpOrder.razorpay_order_id, false);
      const msg = "Payment declined (simulated test failure). You can retry anytime.";
      setError(msg);
      onFailure(msg);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record payment failure.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="razorpay-modal-title"
    >
      <motion.div
        initial={{ opacity: 0, scale: 0.95, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 360, damping: 28 }}
        className="w-full max-w-md space-y-4 rounded-3xl border border-[#E2E8F0] bg-white p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between">
          <div>
            <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-blue-800">
              <ShieldCheck className="h-3 w-3" />
              Razorpay Test Mode
            </span>
            <h2 id="razorpay-modal-title" className="font-display mt-2 text-lg font-bold text-slate-900">
              Pay for {orderNumber}
            </h2>
            <p className="text-xs text-slate-500">
              Amount due:{" "}
              <strong className="font-mono text-slate-900">
                {currencyCode} {amount}
              </strong>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close payment modal"
            className="flex h-8 w-8 items-center justify-center rounded-full text-slate-500 hover:bg-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
            {error}
          </div>
        ) : null}

        {!rzpOrder ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleStart()}
            className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-blue-900 py-3 text-sm font-semibold text-white shadow-sm hover:bg-blue-950 disabled:opacity-50"
          >
            <CreditCard className="h-4 w-4" />
            {busy ? "Creating Payment Order..." : "Initialize Razorpay Checkout"}
          </button>
        ) : (
          <div className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
            <div className="flex justify-between text-slate-500">
              <span>Razorpay Order</span>
              <span className="font-mono font-semibold text-slate-800">
                {rzpOrder.razorpay_order_id}
              </span>
            </div>
            <div className="flex justify-between text-slate-500">
              <span>Mode</span>
              <span className="font-semibold uppercase text-blue-800">{rzpOrder.mode}</span>
            </div>
            <p className="text-[11px] text-slate-500">
              No real money is charged. Simulate a verified payment outcome below:
            </p>
            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSimulateSuccess()}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 py-2.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Simulate Success
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSimulateFailure()}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 py-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
              >
                <XCircle className="h-3.5 w-3.5" />
                Simulate Failure
              </button>
            </div>
          </div>
        )}
      </motion.div>
    </div>
  );
}
