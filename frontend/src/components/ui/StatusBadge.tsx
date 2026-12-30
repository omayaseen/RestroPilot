export type BadgeTone =
  | "neutral"
  | "orange"
  | "green"
  | "amber"
  | "red"
  | "blue"
  | "indigo";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-slate-200 bg-slate-100 text-slate-700",
  orange: "border-blue-200 bg-blue-50 text-blue-800",
  green: "border-emerald-200 bg-emerald-50 text-emerald-700",
  amber: "border-amber-200 bg-amber-50 text-amber-800",
  red: "border-rose-200 bg-rose-50 text-rose-700",
  blue: "border-sky-200 bg-sky-50 text-sky-700",
  indigo: "border-indigo-200 bg-indigo-50 text-indigo-700",
};

export function StatusBadge({
  label,
  tone = "neutral",
  dot = false,
  className = "",
}: {
  label: string;
  tone?: BadgeTone;
  dot?: boolean;
  className?: string;
}) {
  const dotColor: Record<BadgeTone, string> = {
    neutral: "bg-slate-400",
    orange: "bg-blue-800",
    green: "bg-emerald-500",
    amber: "bg-amber-500",
    red: "bg-rose-500",
    blue: "bg-sky-500",
    indigo: "bg-indigo-500",
  };
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${TONE_CLASSES[tone]} ${className}`}
    >
      {dot ? <span className={`h-1.5 w-1.5 rounded-full ${dotColor[tone]}`} /> : null}
      {label}
    </span>
  );
}

export function getOrderStatusTone(status: string): BadgeTone {
  switch (status) {
    case "placed":
      return "amber";
    case "accepted":
    case "out_for_delivery":
      return "blue";
    case "preparing":
      return "orange";
    case "ready":
    case "completed":
    case "delivered":
      return "green";
    case "rejected":
    case "cancelled":
      return "red";
    default:
      return "neutral";
  }
}

export function getPaymentStatusTone(status: string): BadgeTone {
  switch (status) {
    case "paid":
      return "green";
    case "failed":
    case "refunded":
    case "partially_refunded":
      return "red";
    case "pending_payment":
      return "amber";
    case "pay_at_counter":
    case "pay_on_delivery":
      return "blue";
    default:
      return "neutral";
  }
}
