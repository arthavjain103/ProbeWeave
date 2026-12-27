"use client";

import {
  motion,
  useAnimationFrame,
  useMotionValue,
  useScroll,
  useSpring,
  useTransform,
  useVelocity,
  type MotionValue,
} from "framer-motion";
import type { ReactNode } from "react";
import { createContext, useContext } from "react";

import { cn } from "@/lib/utils";

function wrap(min: number, max: number, v: number): number {
  const range = max - min;
  return ((((v - min) % range) + range) % range) + min;
}

const VelocityContext = createContext<{ velocityFactor: MotionValue<number> } | null>(null);

export function ScrollVelocityContainer({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  const { scrollY } = useScroll();
  const scrollVelocity = useVelocity(scrollY);
  const smoothVelocity = useSpring(scrollVelocity, { damping: 50, stiffness: 400 });
  const velocityFactor = useTransform(smoothVelocity, [0, 1000], [0, 4.5], { clamp: false });

  return (
    <VelocityContext.Provider value={{ velocityFactor }}>
      <div className={cn("relative flex flex-col gap-3 overflow-hidden md:gap-4", className)}>
        {children}
      </div>
    </VelocityContext.Provider>
  );
}

export function ScrollVelocityRow({
  children,
  baseVelocity = 5,
  direction = 1,
  className,
}: {
  children: ReactNode;
  baseVelocity?: number;
  direction?: 1 | -1;
  className?: string;
}) {
  const context = useContext(VelocityContext);
  if (!context) {
    throw new Error("ScrollVelocityRow must be used within ScrollVelocityContainer");
  }
  const { velocityFactor } = context;
  // Each row owns its own position — sharing one baseX would make
  // opposite-direction rows cancel each other out.
  const baseX = useMotionValue(0);

  const x = useTransform(baseX, (v) => `${wrap(-25, 0, v)}%`);

  useAnimationFrame((_, delta) => {
    const deltaMs = Math.min(delta, 50);
    let moveBy = direction * baseVelocity * (deltaMs / 1000);
    moveBy += direction * Math.abs(velocityFactor.get()) * 2 * (deltaMs / 1000);
    baseX.set(baseX.get() + moveBy);
  });

  const copies = [0, 1, 2, 3];

  return (
    <motion.div className={cn("flex w-max whitespace-nowrap", className)} style={{ x }}>
      {copies.map((i) => (
        <span key={i} className="shrink-0">
          {children}
        </span>
      ))}
    </motion.div>
  );
}
