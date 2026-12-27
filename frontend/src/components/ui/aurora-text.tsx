import { motion, useReducedMotion } from "framer-motion";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface AuroraTextProps {
  children: ReactNode;
  className?: string;
  /** Gradient animation duration in seconds (lower = faster). */
  speed?: number;
}

/**
 * AuroraText — animated gradient text using the API Sentinel blue palette.
 * Colors are driven by Tailwind gradient-stop classes on className, e.g.
 * className="from-accent via-sky-300 to-blue-800".
 */
export function AuroraText({ children, className, speed = 1 }: AuroraTextProps) {
  const reduceMotion = useReducedMotion();
  return (
    <motion.span
      className={cn(
        "bg-[linear-gradient(90deg,#2563EB,#60A5FA,#93C5FD,#1D4ED8,#2563EB)] bg-[length:200%_auto] bg-clip-text text-transparent",
        className,
      )}
      animate={reduceMotion ? undefined : { backgroundPosition: ["0% center", "200% center"] }}
      transition={{
        duration: 10 / speed,
        repeat: Infinity,
        ease: "linear",
      }}
    >
      {children}
    </motion.span>
  );
}
