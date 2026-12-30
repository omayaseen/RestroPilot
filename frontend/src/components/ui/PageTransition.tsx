import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { SPRING_CONTROLS } from "@/lib/motion";

export function PageTransition({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10, filter: "blur(4px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      exit={{ opacity: 0, y: -6, filter: "blur(2px)" }}
      transition={SPRING_CONTROLS}
      className={className}
    >
      {children}
    </motion.div>
  );
}
