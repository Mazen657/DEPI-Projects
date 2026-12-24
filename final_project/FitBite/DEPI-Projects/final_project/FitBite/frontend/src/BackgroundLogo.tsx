import { useEffect } from "react";
import { motion, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform, type TargetAndTransition } from "motion/react";
import "./background.css";

/**
 * Big, faint FitBite logo that floats behind the page, with two soft colour blobs.
 *  - variant "light": fixed to the viewport, behind the logged-in pages (colour logo)
 *  - variant "dark":  fills its parent (the green sign-in panel), white silhouette
 * Decorative only: aria-hidden, no pointer events. Idle motion is skipped for reduced-motion users.
 */
const DOTS = [
  { l: "8%", t: "18%", s: 12, o: false, d: 7 }, { l: "22%", t: "62%", s: 8, o: true, d: 9 }, { l: "38%", t: "30%", s: 6, o: false, d: 6 },
  { l: "58%", t: "12%", s: 10, o: true, d: 8 }, { l: "72%", t: "48%", s: 14, o: false, d: 10 }, { l: "88%", t: "26%", s: 8, o: true, d: 7 },
  { l: "64%", t: "78%", s: 10, o: false, d: 9 }, { l: "92%", t: "70%", s: 6, o: true, d: 6 },
];

export default function BackgroundLogo({ variant = "light" }: { variant?: "light" | "dark" }) {
  const calm = useReducedMotion();
  const { scrollY } = useScroll();
  // gentle parallax: the logo drifts up and turns a little while the page scrolls
  const y = useTransform(scrollY, [0, 1600], calm ? [0, 0] : [0, -170]);
  const rotate = useTransform(scrollY, [0, 1600], calm ? [0, 0] : [-6, 5]);

  // mouse parallax (light variant only): logo and dots drift slightly against the cursor
  const mx = useMotionValue(0), my = useMotionValue(0);
  const sx = useSpring(mx, { stiffness: 60, damping: 20 }), sy = useSpring(my, { stiffness: 60, damping: 20 });
  const logoX = useTransform(sx, [-0.5, 0.5], [26, -26]), logoY = useTransform(sy, [-0.5, 0.5], [18, -18]);
  const dotsX = useTransform(sx, [-0.5, 0.5], [-60, 60]), dotsY = useTransform(sy, [-0.5, 0.5], [-40, 40]);
  const live = variant === "light" && !calm;
  useEffect(() => {
    if (!live) return;
    const on = (e: PointerEvent) => { mx.set(e.clientX / window.innerWidth - 0.5); my.set(e.clientY / window.innerHeight - 0.5); };
    window.addEventListener("pointermove", on);
    return () => window.removeEventListener("pointermove", on);
  }, [live, mx, my]);

  const idle = (keyframes: TargetAndTransition, duration: number, delay = 0) =>
    calm ? {} : { animate: keyframes, transition: { duration, delay, repeat: Infinity, ease: "easeInOut" as const } };

  return (
    <div className={`bg-logo bg-${variant}`} aria-hidden="true">
      <motion.span className="bg-blob bg-blob-a" {...idle({ x: [0, 50, -30, 0], y: [0, -40, 30, 0], scale: [1, 1.15, 0.95, 1] }, 24)} />
      <motion.span className="bg-blob bg-blob-b" {...idle({ x: [0, -60, 20, 0], y: [0, 40, -30, 0], scale: [1, 0.92, 1.12, 1] }, 28, 2)} />
      {live && (
        <motion.div className="bg-dots" style={{ x: dotsX, y: dotsY }}>
          {DOTS.map((d, i) => (
            <motion.span
              key={i}
              className={d.o ? "bg-dot bg-dot-o" : "bg-dot"}
              style={{ insetInlineStart: d.l, top: d.t, width: d.s, height: d.s }}
              animate={{ y: [0, -26, 0], opacity: [0.5, 1, 0.5] }}
              transition={{ duration: d.d, delay: i * 0.4, repeat: Infinity, ease: "easeInOut" }}
            />
          ))}
        </motion.div>
      )}
      <motion.div className="bg-logo-wrap" style={{ y, rotate }}>
       <motion.div style={variant === "light" ? { x: logoX, y: logoY } : undefined}>
        <motion.img
          src={variant === "dark" ? "/logo-mark.png" : "/logo-bg.png"}
          alt=""
          draggable={false}
          initial={{ opacity: 0, scale: 0.9 }}
          animate={calm ? { opacity: 1, scale: 1 } : { opacity: 1, scale: [1, 1.04, 1], y: [0, -16, 0], rotate: [-2, 2, -2] }}
          transition={
            calm
              ? { duration: 0.6 }
              : {
                  opacity: { duration: 1.2 },
                  scale: { duration: 16, repeat: Infinity, ease: "easeInOut" },
                  y: { duration: 12, repeat: Infinity, ease: "easeInOut" },
                  rotate: { duration: 18, repeat: Infinity, ease: "easeInOut" },
                }
          }
        />
       </motion.div>
      </motion.div>
    </div>
  );
}
