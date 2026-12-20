"use client";

import { MeshGradient } from "@paper-design/shaders-react";
import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useId, useRef, useState } from "react";

const DYNAMISM_SHADER_COLORS = [
  "#ffffff", // Crisp paper white
  "#fafafa", // Soft white highlight
  "#fb0000", // DYNAMISM electric red
  "#b91c1c", // Deep crimson
  "#0a0a0a", // Ink black
];

const CHARACTER_PATH =
  "M230.809 115.385V249.411C230.809 269.923 214.985 287.282 194.495 288.411C184.544 288.949 175.364 285.718 168.26 280C159.746 273.154 147.769 273.461 139.178 280.23C132.638 285.384 124.381 288.462 115.379 288.462C106.377 288.462 98.1451 285.384 91.6055 280.23C82.912 273.385 70.9353 273.385 62.2415 280.23C55.7532 285.334 47.598 288.411 38.7246 288.462C17.4132 288.615 0 270.667 0 249.359V115.385C0 51.6667 51.6756 0 115.404 0C179.134 0 230.809 51.6667 230.809 115.385Z";

export interface MeshGradientSVGProps {
  colors?: string[];
  compact?: boolean;
  className?: string;
}

export function MeshGradientSVG({
  colors = DYNAMISM_SHADER_COLORS,
  compact = false,
  className,
}: MeshGradientSVGProps) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const reducedMotion = useReducedMotion();
  const svgRef = useRef<SVGSVGElement>(null);
  const [mounted, setMounted] = useState(false);
  const [mousePosition, setMousePosition] = useState({ x: 0, y: 0 });
  const [eyeOffset, setEyeOffset] = useState({ x: 0, y: 0 });

  useEffect(() => {
    setMounted(true);
    const handleMouseMove = (e: MouseEvent) => {
      setMousePosition({ x: e.clientX, y: e.clientY });
    };

    window.addEventListener("mousemove", handleMouseMove);
    return () => window.removeEventListener("mousemove", handleMouseMove);
  }, []);

  useEffect(() => {
    if (reducedMotion) return;
    const rect = svgRef.current?.getBoundingClientRect();
    if (rect && rect.width > 0) {
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;

      const deltaX = (mousePosition.x - centerX) * 0.08;
      const deltaY = (mousePosition.y - centerY) * 0.08;

      const maxOffset = 8;
      setEyeOffset({
        x: Math.max(-maxOffset, Math.min(maxOffset, deltaX)),
        y: Math.max(-maxOffset, Math.min(maxOffset, deltaY)),
      });
    }
  }, [mousePosition, reducedMotion]);

  const wrapperClass = compact
    ? `relative select-none ${className ?? "w-14"}`
    : `relative mx-auto w-full max-w-sm rounded-lg p-8 select-none ${className ?? ""}`;

  return (
    <motion.div
      className={wrapperClass}
      animate={
        reducedMotion
          ? undefined
          : {
              y: [0, compact ? -5 : -8, 0],
              scaleY: [1, 1.07, 1],
            }
      }
      transition={{
        duration: 2.8,
        repeat: Number.POSITIVE_INFINITY,
        ease: "easeInOut",
      }}
      style={{ transformOrigin: "top center" }}
    >
      <svg
        ref={svgRef}
        xmlns="http://www.w3.org/2000/svg"
        width="231"
        height="289"
        viewBox="-4 -4 239 297"
        className="h-auto w-full drop-shadow-[0_10px_18px_rgba(10,10,10,0.22)]"
        aria-hidden="true"
      >
        <defs>
          <clipPath id={`${uid}-shapeClip`}>
            <path d={CHARACTER_PATH} />
          </clipPath>
          <radialGradient id={`${uid}-fallback`} cx="45%" cy="32%" r="70%">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="48%" stopColor="#fecaca" />
            <stop offset="78%" stopColor="#fb0000" />
            <stop offset="100%" stopColor="#0a0a0a" />
          </radialGradient>
        </defs>

        <g clipPath={`url(#${uid}-shapeClip)`}>
          <rect x="0" y="0" width="231" height="289" fill={`url(#${uid}-fallback)`} />
          {mounted ? (
            <foreignObject width="231" height="289">
              <div className="h-full w-full">
                <MeshGradient colors={colors} className="h-full w-full" speed={1} />
              </div>
            </foreignObject>
          ) : null}
        </g>

        {/* Crisp DYNAMISM ink outline so white gradient areas stand out against light surfaces */}
        <path d={CHARACTER_PATH} fill="none" stroke="#0a0a0a" strokeWidth="5.5" strokeLinejoin="round" />

        {/* Expressive cursor-tracking blinking eyes in ink black with crisp white rim */}
        <motion.ellipse
          rx="19"
          ry="29"
          fill="#0a0a0a"
          stroke="#ffffff"
          strokeWidth="4"
          style={{ paintOrder: "stroke" }}
          animate={
            reducedMotion
              ? { cx: 80, cy: 120, ry: 29 }
              : {
                  cx: 80 + eyeOffset.x,
                  cy: 120 + eyeOffset.y,
                  ry: [29, 29, 3, 29],
                }
          }
          transition={{
            cx: { type: "spring", stiffness: 150, damping: 15 },
            cy: { type: "spring", stiffness: 150, damping: 15 },
            ry: { duration: 3, repeat: Number.POSITIVE_INFINITY, times: [0, 0.9, 0.95, 1], ease: "easeInOut" },
          }}
        />
        <motion.ellipse
          rx="19"
          ry="29"
          fill="#0a0a0a"
          stroke="#ffffff"
          strokeWidth="4"
          style={{ paintOrder: "stroke" }}
          animate={
            reducedMotion
              ? { cx: 150, cy: 120, ry: 29 }
              : {
                  cx: 150 + eyeOffset.x,
                  cy: 120 + eyeOffset.y,
                  ry: [29, 29, 3, 29],
                }
          }
          transition={{
            cx: { type: "spring", stiffness: 150, damping: 15 },
            cy: { type: "spring", stiffness: 150, damping: 15 },
            ry: { duration: 3, repeat: Number.POSITIVE_INFINITY, times: [0, 0.9, 0.95, 1], ease: "easeInOut" },
          }}
        />
      </svg>
    </motion.div>
  );
}
