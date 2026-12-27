"use client";

import { motion, useMotionValue } from "framer-motion";
import { useEffect, useState } from "react";

/**
 * SmoothCursor — trails the pointer with smoothed motion, rotating
 * toward the direction of travel and shrinking slightly at speed.
 * Renders only on fine-pointer devices and hides the native cursor
 * while mounted (restored on unmount).
 */
export function SmoothCursor() {
  const [enabled, setEnabled] = useState(false);
  const x = useMotionValue(-100);
  const y = useMotionValue(-100);
  const rotate = useMotionValue(0);
  const scale = useMotionValue(1);

  useEffect(() => {
    if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    setEnabled(true);
    const root = document.documentElement;
    root.classList.add("smooth-cursor-active");

    const target = { x: -100, y: -100 };
    const current = { x: -100, y: -100 };
    let angle = 0;
    let raf = 0;

    const onMove = (event: MouseEvent) => {
      target.x = event.clientX;
      target.y = event.clientY;
    };

    const tick = () => {
      const prevX = current.x;
      const prevY = current.y;
      current.x += (target.x - current.x) * 0.35;
      current.y += (target.y - current.y) * 0.35;
      const vx = current.x - prevX;
      const vy = current.y - prevY;
      const speed = Math.hypot(vx, vy);

      if (speed > 0.5) {
        const targetAngle = (Math.atan2(vy, vx) * 180) / Math.PI;
        let diff = targetAngle - angle;
        while (diff > 180) diff -= 360;
        while (diff < -180) diff += 360;
        angle += diff * 0.25;
      }

      x.set(current.x);
      y.set(current.y);
      rotate.set(angle);
      scale.set(1 - Math.min(speed / 300, 0.25));
      raf = requestAnimationFrame(tick);
    };

    window.addEventListener("mousemove", onMove, { passive: true });
    raf = requestAnimationFrame(tick);
    return () => {
      window.removeEventListener("mousemove", onMove);
      cancelAnimationFrame(raf);
      root.classList.remove("smooth-cursor-active");
    };
  }, [x, y, rotate, scale]);

  if (!enabled) return null;

  return (
    <motion.div
      aria-hidden="true"
      className="pointer-events-none fixed top-0 left-0 z-[9999]"
      style={{ x, y, rotate, scale }}
    >
      <svg
        width="28"
        height="28"
        viewBox="0 0 24 24"
        fill="none"
        stroke="white"
        strokeWidth="1.6"
        strokeLinejoin="round"
        style={{ filter: "drop-shadow(0 1px 2px rgb(31 35 40 / 0.25))" }}
      >
        <path d="M3 3l7.07 16.97 2.51-7.39 7.39-2.51L3 3z" fill="#2563EB" fillOpacity="0.95" />
      </svg>
    </motion.div>
  );
}
