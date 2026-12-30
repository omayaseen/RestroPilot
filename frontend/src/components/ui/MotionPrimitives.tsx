import { AnimatePresence, motion } from "framer-motion";
import { Bell, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode, type Ref } from "react";
import { SPRING_BOUNCY, SPRING_CONTROLS, SPRING_SNAPPY } from "@/lib/motion";

/**
 * Vertically rolls only changing digits/characters with subtle blur crossfade.
 * Uses `tabular-nums` so prices, timers, and counters never jitter.
 */
export function RollingNumber({
  value,
  className = "",
}: {
  value: string | number;
  className?: string;
}) {
  const str = String(value);
  return (
    <span className={`inline-flex items-baseline tabular-nums ${className}`} aria-live="off">
      {str.split("").map((char, idx) => {
        const keyFromRight = str.length - idx;
        return (
          <span
            key={keyFromRight}
            className="relative inline-flex h-[1.2em] items-center justify-center overflow-hidden"
          >
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.span
                key={char}
                initial={{ y: "0.55em", opacity: 0, filter: "blur(2px)" }}
                animate={{ y: "0em", opacity: 1, filter: "blur(0px)" }}
                exit={{ y: "-0.55em", opacity: 0, filter: "blur(2px)" }}
                transition={SPRING_CONTROLS}
                className="inline-block leading-none"
              >
                {char}
              </motion.span>
            </AnimatePresence>
          </span>
        );
      })}
    </span>
  );
}

/**
 * Unified pill quantity stepper with tactile circular hit targets and rolling digit.
 */
export function TactileStepper({
  value,
  min = 1,
  max = 100,
  onChange,
  size = "md",
  disabled = false,
}: {
  value: number;
  min?: number;
  max?: number;
  onChange: (next: number) => void;
  size?: "sm" | "md";
  disabled?: boolean;
}) {
  const btnCls =
    size === "sm" ? "h-6 w-6 text-slate-600" : "h-8 w-8 text-slate-700";
  const iconCls = size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5";
  const numCls = size === "sm" ? "min-w-6 text-xs" : "min-w-8 text-sm";

  return (
    <div
      className={`inline-flex items-center rounded-full border border-slate-200/90 bg-white shadow-xs ${
        size === "sm" ? "gap-0.5 p-0.5" : "gap-1 p-1"
      } ${disabled ? "opacity-55" : ""}`}
    >
      <motion.button
        type="button"
        disabled={disabled || value <= min}
        whileHover={{ backgroundColor: "rgba(30, 58, 138, 0.09)" }}
        whileTap={{ scale: 0.88 }}
        transition={SPRING_SNAPPY}
        onClick={() => onChange(Math.max(min, value - 1))}
        aria-label="Decrease quantity"
        className={`flex items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${btnCls}`}
      >
        <Minus className={iconCls} />
      </motion.button>
      <span className={`inline-flex justify-center font-mono font-bold text-slate-900 ${numCls}`}>
        <RollingNumber value={value} />
      </span>
      <motion.button
        type="button"
        disabled={disabled || value >= max}
        whileHover={{ backgroundColor: "rgba(30, 58, 138, 0.09)" }}
        whileTap={{ scale: 0.88 }}
        transition={SPRING_SNAPPY}
        onClick={() => onChange(Math.min(max, value + 1))}
        aria-label="Increase quantity"
        className={`flex items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${btnCls}`}
      >
        <Plus className={iconCls} />
      </motion.button>
    </div>
  );
}

/**
 * Shared-layout sliding segmented pill tabs.
 */
export function SegmentedPillTabs<T extends string>({
  options,
  value,
  onChange,
  layoutId,
  variant = "light",
  size = "md",
  className = "",
}: {
  options: Array<{ value: T; label: string; icon?: ReactNode }>;
  value: T;
  onChange: (val: T) => void;
  layoutId: string;
  variant?: "light" | "navy";
  size?: "sm" | "md";
  className?: string;
}) {
  const trackCls =
    variant === "navy"
      ? "rounded-full border border-[#E2E8F0] bg-[#F1F5F9]/85 p-1"
      : "rounded-2xl border border-[#E2E8F0] bg-[#F1F5F9]/90 p-1";

  const pillCls =
    variant === "navy"
      ? "rounded-full bg-blue-900 shadow-sm shadow-blue-900/20"
      : "rounded-xl bg-white shadow-sm ring-1 ring-slate-900/5";

  const padCls = size === "sm" ? "px-2.5 py-1.5 text-[11px]" : "px-3.5 py-2 text-xs";

  return (
    <div className={`inline-flex items-center gap-0.5 ${trackCls} ${className}`}>
      {options.map((opt) => {
        const active = opt.value === value;
        const textCls = active
          ? variant === "navy"
            ? "text-white"
            : "text-blue-900"
          : "text-slate-600 hover:text-slate-900";
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            className={`relative inline-flex flex-1 items-center justify-center gap-1.5 font-semibold whitespace-nowrap transition-colors ${padCls} ${textCls}`}
          >
            {active ? (
              <motion.span
                layoutId={layoutId}
                transition={SPRING_CONTROLS}
                className={`absolute inset-0 ${pillCls}`}
              />
            ) : null}
            {opt.icon ? <span className="relative z-10 flex items-center">{opt.icon}</span> : null}
            <span className="relative z-10">{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/**
 * Spring-animated toggle switch with subtle thumb stretch on press.
 */
export function TactileToggle({
  checked,
  onChange,
  label,
  ariaLabel,
  disabled = false,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: string;
  ariaLabel?: string;
  disabled?: boolean;
}) {
  return (
    <label
      className={`inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-full border border-[#E2E8F0] bg-white py-1 pr-3 pl-1.5 text-xs font-semibold text-slate-700 shadow-2xs transition hover:border-blue-300 ${
        disabled ? "cursor-not-allowed opacity-55" : ""
      }`}
    >
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={ariaLabel ?? label ?? "Toggle"}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition-colors duration-200 ${
          checked ? "bg-blue-900" : "bg-slate-200"
        }`}
      >
        <motion.span
          layout
          transition={SPRING_SNAPPY}
          whileTap={{ width: 20 }}
          className={`block h-4 w-4 rounded-full bg-white shadow-sm ${
            checked ? "ml-auto" : "mr-auto"
          }`}
        />
      </button>
      {label ? <span className="whitespace-nowrap">{label}</span> : null}
    </label>
  );
}

/**
 * Top-pivot pendulum-ringing notification bell with spring unread count badge.
 */
export function BellIconButton({
  count,
  onClick,
  active = false,
  buttonRef,
  ariaControls,
  ariaHasPopup,
}: {
  count: number;
  onClick: () => void;
  active?: boolean;
  buttonRef?: Ref<HTMLButtonElement>;
  ariaControls?: string;
  ariaHasPopup?: "dialog" | "menu" | "listbox" | "tree" | "grid" | boolean;
}) {
  const [ringKey, setRingKey] = useState(0);
  const prevCount = useRef(count);

  useEffect(() => {
    if (count > prevCount.current) {
      setRingKey((k) => k + 1);
    }
    prevCount.current = count;
  }, [count]);

  return (
    <motion.button
      ref={buttonRef}
      type="button"
      onClick={onClick}
      onMouseEnter={() => setRingKey((k) => k + 1)}
      whileTap={{ scale: 0.92 }}
      transition={SPRING_SNAPPY}
      aria-label="Notifications"
      aria-expanded={active}
      aria-controls={ariaControls}
      aria-haspopup={ariaHasPopup}
      className={`relative flex h-9 w-9 items-center justify-center rounded-xl border bg-white text-slate-600 shadow-2xs transition ${
        active
          ? "border-blue-300 bg-blue-50/70 text-blue-900"
          : "border-[#E2E8F0] hover:border-blue-300 hover:text-blue-900"
      }`}
    >
      <motion.span
        key={ringKey}
        initial={ringKey > 0 ? { rotate: 0 } : false}
        animate={ringKey > 0 ? { rotate: [0, -14, 12, -8, 4, 0] } : undefined}
        transition={{ duration: 0.52, ease: "easeInOut" }}
        style={{ transformOrigin: "top center" }}
        className="flex items-center justify-center"
      >
        <Bell className="h-4 w-4" />
      </motion.span>
      <AnimatePresence>
        {count > 0 ? (
          <motion.span
            key="bell-badge"
            initial={{ scale: 0.4, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.4, opacity: 0 }}
            transition={SPRING_BOUNCY}
            className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-blue-900 px-1 text-[9px] font-bold text-white shadow-xs ring-2 ring-white"
          >
            {count > 9 ? "9+" : <RollingNumber value={count} />}
          </motion.span>
        ) : null}
      </AnimatePresence>
    </motion.button>
  );
}
