import { useEffect } from "react";
import { animate, motion, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform } from "motion/react";

/** Thin orange bar at the top of the page that fills as you scroll. */
export function ScrollProgress() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 120, damping: 24, mass: 0.4 });
  return <motion.div className="scroll-bar" style={{ scaleX }} aria-hidden="true" />;
}

/** Material-style ripple on the main buttons. Attached once for the whole app. */
const RIPPLE = ".go,.primary,.btns button,.add,.navbtn,.logout,.dp-btn,.pf-primary,.ai-send,.ai-fab,.dc-meal,.wt-form button";
export function Ripples() {
  useEffect(() => {
    const on = (e: PointerEvent) => {
      const el = (e.target as HTMLElement | null)?.closest<HTMLElement>(RIPPLE);
      if (!el || (el as HTMLButtonElement).disabled) return;
      const r = el.getBoundingClientRect();
      const size = Math.max(r.width, r.height) * 2;
      const dot = document.createElement("span");
      dot.className = "ripple";
      dot.style.cssText = `width:${size}px;height:${size}px;left:${e.clientX - r.left - size / 2}px;top:${e.clientY - r.top - size / 2}px`;
      if (getComputedStyle(el).position === "static") el.style.position = "relative";
      el.style.overflow = "hidden";
      el.appendChild(dot);
      dot.addEventListener("animationend", () => dot.remove());
    };
    document.addEventListener("pointerdown", on);
    return () => document.removeEventListener("pointerdown", on);
  }, []);
  return null;
}

/** Number that counts up (or down) to its value whenever the value changes. */
export function CountUp({ value, decimals = 0, fixed = false }: { value: number; decimals?: number; fixed?: boolean }) {
  const calm = useReducedMotion();
  const mv = useMotionValue(calm ? value : 0);
  const k = 10 ** decimals;
  const text = useTransform(mv, (v) => (fixed ? v.toFixed(decimals) : String(Math.round(v * k) / k)));
  useEffect(() => {
    if (calm) { mv.set(value); return; }
    const c = animate(mv, value, { duration: 0.9, ease: "easeOut" });
    return () => c.stop();
  }, [value, calm, mv]);
  return <motion.span>{text}</motion.span>;
}
