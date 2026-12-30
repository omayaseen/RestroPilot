import { QrCode, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { fetchDemoInfo, type DemoInfoResponse } from "@/features/demo/api/demoApi";
import { Link } from "@/lib/router";

export function DemoBanner() {
  const [info, setInfo] = useState<DemoInfoResponse | null>(null);

  useEffect(() => {
    void fetchDemoInfo().then(setInfo);
  }, []);

  if (!info?.demo_mode) return null;

  const sampleQr = info.sample_qr_paths[0];

  return (
    <div
      role="status"
      className="rp-no-print border-b border-blue-200/80 bg-gradient-to-r from-[#EFF6FF] via-[#F8FAFC] to-[#EFF6FF] px-4 py-1.5 text-center text-[11px] text-slate-700"
    >
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-3 gap-y-1">
        <span className="inline-flex items-center gap-1 font-semibold text-blue-800">
          <Sparkles className="h-3 w-3" />
          DEMO MODE
        </span>
        <span className="hidden text-slate-600 sm:inline">
          Synthetic restaurant data &amp; mock Razorpay test checkout.
        </span>
        <Link
          to="/login"
          className="whitespace-nowrap font-semibold text-blue-800 underline decoration-blue-300 underline-offset-2 hover:text-blue-950"
        >
          Quick Role Sign-In
        </Link>
        {sampleQr ? (
          <Link
            to={sampleQr.path}
            className="inline-flex items-center gap-1 whitespace-nowrap font-medium text-slate-700 underline decoration-slate-300 underline-offset-2 hover:text-blue-900"
          >
            <QrCode className="h-3 w-3" />
            Try QR Menu ({sampleQr.table})
          </Link>
        ) : null}
      </div>
    </div>
  );
}
