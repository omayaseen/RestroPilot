import { UtensilsCrossed } from "lucide-react";
import { useState } from "react";

export function FoodImage({
  src,
  alt,
  className = "",
  fallbackText,
  eager = false,
}: {
  src?: string | null;
  alt: string;
  className?: string;
  fallbackText?: string;
  eager?: boolean;
}) {
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br from-[#EFF6FF] via-[#DBEAFE] to-[#BFDBFE] text-blue-800/80 ${className}`}
      >
        <UtensilsCrossed className="h-7 w-7 opacity-70" />
        {fallbackText ? (
          <span className="mt-1.5 text-xs font-semibold tracking-wide text-slate-700">
            {fallbackText}
          </span>
        ) : null}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      onError={() => setFailed(true)}
      className={`object-cover ${className}`}
    />
  );
}
