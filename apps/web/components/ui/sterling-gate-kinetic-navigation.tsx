"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import gsap from "gsap";
import { CustomEase } from "gsap/CustomEase";

// Register GSAP Plugins safely
if (typeof window !== "undefined") {
  gsap.registerPlugin(CustomEase);
}

export function ensureKineticEase(): string {
  try {
    if (!gsap.parseEase("main")) {
      CustomEase.create("main", "0.65, 0.01, 0.05, 0.99");
    }
    return "main";
  } catch {
    return "power3.out";
  }
}

const KINETIC_NAV_CSS = `
[data-kinetic-nav] .nav-overlay-wrapper {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: none;
}
[data-kinetic-nav] .overlay {
  position: fixed;
  inset: 0;
  background: rgba(10, 10, 10, 0.35);
  backdrop-filter: blur(2px);
}
[data-kinetic-nav] .menu-content {
  position: fixed;
  top: 0;
  bottom: 0;
  left: 0;
  width: min(440px, 100vw);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
[data-kinetic-nav] .menu-bg {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
[data-kinetic-nav] .backdrop-layer {
  position: absolute;
  inset: 0;
  background: #ffffff;
  border-right: 1.5px solid #0a0a0a;
}
[data-kinetic-nav] .backdrop-layer.first {
  background: #fb0000;
  border-right: none;
}
[data-kinetic-nav] .backdrop-layer.second {
  background: #0a0a0a;
  border-right: none;
}
[data-kinetic-nav] .ambient-background-shapes {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
}
[data-kinetic-nav] .bg-shape {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  transition: opacity 220ms ease;
}
[data-kinetic-nav] .bg-shape.active {
  opacity: 1;
}
[data-kinetic-nav] .menu-content-wrapper {
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow-y: auto;
}
[data-kinetic-nav] .menu-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
[data-kinetic-nav] .menu-list-item {
  overflow: hidden;
}
[data-kinetic-nav] .nav-link {
  position: relative;
  display: flex;
  align-items: center;
  text-decoration: none;
}
[data-kinetic-nav] .nav-close-btn,
.kinetic-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  cursor: pointer;
}
[data-kinetic-nav] .menu-button-text,
.kinetic-toggle-text {
  position: relative;
  height: 1.25em;
  overflow: hidden;
  line-height: 1.25em;
}
[data-kinetic-nav] .menu-button-text p,
.kinetic-toggle-text span {
  display: block;
  margin: 0;
  height: 1.25em;
  line-height: 1.25em;
}
[data-kinetic-nav] .icon-wrap,
.kinetic-toggle-icon-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 12px;
  height: 12px;
}
[data-kinetic-nav] .menu-button-icon,
.kinetic-toggle-icon {
  width: 100%;
  height: 100%;
}
`;

export function KineticAmbientShapes() {
  return (
    <div className="ambient-background-shapes pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      {/* Shape 1: Floating circles */}
      <svg className="bg-shape bg-shape-1 absolute inset-0 h-full w-full opacity-0 transition-opacity duration-200" viewBox="0 0 400 400" fill="none">
        <circle className="shape-element" cx="80" cy="120" r="40" fill="rgba(251,0,0,0.08)" />
        <circle className="shape-element" cx="300" cy="80" r="60" fill="rgba(10,10,10,0.05)" />
        <circle className="shape-element" cx="200" cy="300" r="80" fill="rgba(251,0,0,0.06)" />
        <circle className="shape-element" cx="350" cy="280" r="30" fill="rgba(10,10,10,0.06)" />
      </svg>

      {/* Shape 2: Wave pattern */}
      <svg className="bg-shape bg-shape-2 absolute inset-0 h-full w-full opacity-0 transition-opacity duration-200" viewBox="0 0 400 400" fill="none">
        <path className="shape-element" d="M0 200 Q100 100, 200 200 T 400 200" stroke="rgba(251,0,0,0.08)" strokeWidth="48" fill="none" />
        <path className="shape-element" d="M0 280 Q100 180, 200 280 T 400 280" stroke="rgba(10,10,10,0.05)" strokeWidth="32" fill="none" />
      </svg>

      {/* Shape 3: Grid dots */}
      <svg className="bg-shape bg-shape-3 absolute inset-0 h-full w-full opacity-0 transition-opacity duration-200" viewBox="0 0 400 400" fill="none">
        <circle className="shape-element" cx="50" cy="50" r="7" fill="rgba(251,0,0,0.14)" />
        <circle className="shape-element" cx="150" cy="50" r="7" fill="rgba(10,10,10,0.1)" />
        <circle className="shape-element" cx="250" cy="50" r="7" fill="rgba(251,0,0,0.14)" />
        <circle className="shape-element" cx="350" cy="50" r="7" fill="rgba(10,10,10,0.1)" />
        <circle className="shape-element" cx="100" cy="150" r="10" fill="rgba(10,10,10,0.08)" />
        <circle className="shape-element" cx="200" cy="150" r="10" fill="rgba(251,0,0,0.1)" />
        <circle className="shape-element" cx="300" cy="150" r="10" fill="rgba(10,10,10,0.08)" />
        <circle className="shape-element" cx="50" cy="250" r="9" fill="rgba(251,0,0,0.12)" />
        <circle className="shape-element" cx="150" cy="250" r="9" fill="rgba(10,10,10,0.09)" />
        <circle className="shape-element" cx="250" cy="250" r="9" fill="rgba(251,0,0,0.12)" />
        <circle className="shape-element" cx="350" cy="250" r="9" fill="rgba(10,10,10,0.09)" />
      </svg>

      {/* Shape 4: Organic blobs */}
      <svg className="bg-shape bg-shape-4 absolute inset-0 h-full w-full opacity-0 transition-opacity duration-200" viewBox="0 0 400 400" fill="none">
        <path
          className="shape-element"
          d="M100 100 Q150 50, 200 100 Q250 150, 200 200 Q150 250, 100 200 Q50 150, 100 100"
          fill="rgba(251,0,0,0.07)"
        />
        <path
          className="shape-element"
          d="M250 200 Q300 150, 350 200 Q400 250, 350 300 Q300 350, 250 300 Q200 250, 250 200"
          fill="rgba(10,10,10,0.05)"
        />
      </svg>

      {/* Shape 5: Diagonal lines */}
      <svg className="bg-shape bg-shape-5 absolute inset-0 h-full w-full opacity-0 transition-opacity duration-200" viewBox="0 0 400 400" fill="none">
        <line className="shape-element" x1="0" y1="100" x2="300" y2="400" stroke="rgba(251,0,0,0.08)" strokeWidth="28" />
        <line className="shape-element" x1="100" y1="0" x2="400" y2="300" stroke="rgba(10,10,10,0.05)" strokeWidth="22" />
        <line className="shape-element" x1="200" y1="0" x2="400" y2="200" stroke="rgba(251,0,0,0.06)" strokeWidth="18" />
      </svg>
    </div>
  );
}

export function KineticToggleButton({
  open,
  onClick,
  className = "",
}: {
  open: boolean;
  onClick: () => void;
  className?: string;
}) {
  const textRef = useRef<HTMLDivElement>(null);
  const iconRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const ease = ensureKineticEase();
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const dur = reduced ? 0.01 : 0.42;

    if (textRef.current) {
      const lines = textRef.current.querySelectorAll("span");
      gsap.to(lines, { yPercent: open ? -100 : 0, duration: dur, stagger: 0.08, ease, overwrite: "auto" });
    }
    if (iconRef.current) {
      gsap.to(iconRef.current, { rotate: open ? 315 : 0, duration: dur, ease, overwrite: "auto" });
    }
  }, [open]);

  return (
    <button
      type="button"
      onClick={onClick}
      aria-expanded={open}
      aria-label={open ? "Close navigation menu" : "Open navigation menu"}
      className={`kinetic-toggle-btn inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border border-[#0a0a0a] bg-white px-3 font-mono text-[10.5px] font-semibold uppercase tracking-[0.1em] text-[#0a0a0a] transition-colors hover:border-[#fb0000] hover:bg-[#fb0000] hover:text-white ${className}`}
    >
      <div ref={textRef} className="relative h-[1.25em] overflow-hidden leading-[1.25em]">
        <span className="block h-[1.25em] leading-[1.25em]">Menu</span>
        <span className="block h-[1.25em] leading-[1.25em]">Close</span>
      </div>
      <span className="flex h-3 w-3 items-center justify-center">
        <svg ref={iconRef} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" className="h-full w-full">
          <path d="M7.33333 16L7.33333 -3.2055e-07L8.66667 -3.78832e-07L8.66667 16L7.33333 16Z" fill="currentColor" />
          <path d="M16 8.66667L-2.62269e-07 8.66667L-3.78832e-07 7.33333L16 7.33333L16 8.66667Z" fill="currentColor" />
          <path d="M6 7.33333L7.33333 7.33333L7.33333 6C7.33333 6.73637 6.73638 7.33333 6 7.33333Z" fill="currentColor" />
          <path d="M10 7.33333L8.66667 7.33333L8.66667 6C8.66667 6.73638 9.26362 7.33333 10 7.33333Z" fill="currentColor" />
          <path d="M6 8.66667L7.33333 8.66667L7.33333 10C7.33333 9.26362 6.73638 8.66667 6 8.66667Z" fill="currentColor" />
          <path d="M10 8.66667L8.66667 8.66667L8.66667 10C8.66667 9.26362 9.26362 8.66667 10 8.66667Z" fill="currentColor" />
        </svg>
      </span>
    </button>
  );
}

export interface KineticNavLinkItem {
  id: string;
  number: string;
  label: string;
  description: string;
  href: string;
  active?: boolean;
}

export interface LeftKineticNavigationProps {
  items: KineticNavLinkItem[];
  brand?: React.ReactNode;
  headerAction?: React.ReactNode;
  footer?: React.ReactNode;
}

export function LeftKineticNavigation({ items, brand, headerAction, footer }: LeftKineticNavigationProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [isMenuOpen, setIsMenuOpen] = useState(false);

  useEffect(() => {
    const root = containerRef.current;
    if (!root) return;
    ensureKineticEase();

    const cleanups: Array<() => void> = [];
    const ctx = gsap.context(() => {
      const menuItems = root.querySelectorAll(".menu-list-item[data-shape]");
      const shapesContainer = root.querySelector(".ambient-background-shapes");

      menuItems.forEach((item) => {
        const shapeIndex = item.getAttribute("data-shape");
        const shape = shapesContainer ? shapesContainer.querySelector(`.bg-shape-${shapeIndex}`) : null;
        if (!shape) return;

        const shapeEls = shape.querySelectorAll(".shape-element");

        const onEnter = () => {
          shapesContainer?.querySelectorAll(".bg-shape").forEach((s) => s.classList.remove("active"));
          shape.classList.add("active");
          gsap.fromTo(
            shapeEls,
            { scale: 0.5, opacity: 0, rotation: -10 },
            { scale: 1, opacity: 1, rotation: 0, duration: 0.55, stagger: 0.07, ease: "back.out(1.7)", overwrite: "auto" },
          );
        };

        const onLeave = () => {
          gsap.to(shapeEls, {
            scale: 0.8,
            opacity: 0,
            duration: 0.28,
            ease: "power2.in",
            onComplete: () => shape.classList.remove("active"),
            overwrite: "auto",
          });
        };

        item.addEventListener("mouseenter", onEnter);
        item.addEventListener("mouseleave", onLeave);
        cleanups.push(() => {
          item.removeEventListener("mouseenter", onEnter);
          item.removeEventListener("mouseleave", onLeave);
        });
      });
    }, containerRef);

    return () => {
      cleanups.forEach((fn) => fn());
      ctx.revert();
    };
  }, []);

  useEffect(() => {
    const root = containerRef.current;
    if (!root) return;

    const ease = ensureKineticEase();
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    const ctx = gsap.context(() => {
      const navWrap = root.querySelector(".nav-overlay-wrapper");
      const menu = root.querySelector(".menu-content");
      const overlay = root.querySelector(".overlay");
      const bgPanels = root.querySelectorAll(".backdrop-layer");
      const menuLinks = root.querySelectorAll(".nav-link");
      const menuButton = root.querySelector(".nav-close-btn");
      const menuButtonTexts = menuButton?.querySelectorAll("p") ?? [];
      const menuButtonIcon = menuButton?.querySelector(".menu-button-icon") ?? null;

      const tl = gsap.timeline({ defaults: { ease, duration: reduced ? 0.01 : 0.65 } });

      if (isMenuOpen) {
        navWrap?.setAttribute("data-nav", "open");
        tl.set(navWrap, { display: "block" })
          .set(menu, { xPercent: 0 }, "<")
          .fromTo(menuButtonTexts, { yPercent: 0 }, { yPercent: -100, stagger: 0.14, duration: reduced ? 0.01 : 0.4 }, "<")
          .fromTo(menuButtonIcon, { rotate: 0 }, { rotate: 315, duration: reduced ? 0.01 : 0.45 }, "<")
          .fromTo(overlay, { autoAlpha: 0 }, { autoAlpha: 1, duration: reduced ? 0.01 : 0.35 }, "<")
          .fromTo(bgPanels, { xPercent: -101 }, { xPercent: 0, stagger: 0.1, duration: reduced ? 0.01 : 0.55 }, "<")
          .fromTo(
            menuLinks,
            { yPercent: reduced ? 0 : 120, rotate: reduced ? 0 : 6, opacity: 0 },
            { yPercent: 0, rotate: 0, opacity: 1, stagger: 0.04, duration: reduced ? 0.01 : 0.5 },
            "<+=0.22",
          );
      } else {
        navWrap?.setAttribute("data-nav", "closed");
        tl.to(overlay, { autoAlpha: 0, duration: reduced ? 0.01 : 0.3 })
          .to(menu, { xPercent: -110, duration: reduced ? 0.01 : 0.45 }, "<")
          .to(menuButtonTexts, { yPercent: 0, duration: reduced ? 0.01 : 0.35 }, "<")
          .to(menuButtonIcon, { rotate: 0, duration: reduced ? 0.01 : 0.4 }, "<")
          .set(navWrap, { display: "none" });
      }
    }, containerRef);

    return () => ctx.revert();
  }, [isMenuOpen]);

  return (
    <div ref={containerRef} data-kinetic-nav="">
      <style>{KINETIC_NAV_CSS}</style>
      <button
        type="button"
        className="nav-close-btn h-9 rounded-full border border-[#0a0a0a] bg-white px-3.5 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-[#0a0a0a] transition-colors hover:border-[#fb0000] hover:bg-[#fb0000] hover:text-white"
        onClick={() => setIsMenuOpen((p) => !p)}
      >
        <div className="menu-button-text">
          <p>Menu</p>
          <p>Close</p>
        </div>
        <div className="icon-wrap">
          <svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 16 16" fill="none" className="menu-button-icon">
            <path d="M7.33333 16L7.33333 -3.2055e-07L8.66667 -3.78832e-07L8.66667 16L7.33333 16Z" fill="currentColor" />
            <path d="M16 8.66667L-2.62269e-07 8.66667L-3.78832e-07 7.33333L16 7.33333L16 8.66667Z" fill="currentColor" />
          </svg>
        </div>
      </button>
      <div data-nav="closed" className="nav-overlay-wrapper">
        <div className="overlay" onClick={() => setIsMenuOpen(false)} />
        <nav className="menu-content">
          <div className="menu-bg">
            <div className="backdrop-layer first" />
            <div className="backdrop-layer second" />
            <div className="backdrop-layer" />
            <KineticAmbientShapes />
          </div>
          <div className="menu-content-wrapper px-6 py-6">
            <div className="flex items-center justify-between gap-3 border-b border-[#e4e4e7] pb-4">{brand}</div>
            {headerAction ? <div className="mt-4">{headerAction}</div> : null}
            <ul className="menu-list mt-5 flex-1 divide-y divide-[#e4e4e7]">
              {items.map((item, idx) => (
                <li key={item.id} className="menu-list-item" data-shape={((idx % 5) + 1).toString()}>
                  <Link href={item.href} onClick={() => setIsMenuOpen(false)} className="nav-link px-2 py-3 text-[#0a0a0a]">
                    <span className="font-black uppercase">{item.label}</span>
                  </Link>
                </li>
              ))}
            </ul>
            {footer ? <div className="mt-5">{footer}</div> : null}
          </div>
        </nav>
      </div>
    </div>
  );
}

export function Component() {
  return (
    <LeftKineticNavigation
      items={[
        { id: "home", number: "01", label: "Home", description: "Workspace overview and next actions", href: "/dashboard" },
        { id: "create", number: "02", label: "Create", description: "Start a transformation or convert a file", href: "/transformations/new" },
        { id: "workspace", number: "03", label: "Workspace", description: "Run, inspect and finish active work", href: "/tasks" },
        { id: "projects", number: "04", label: "Projects", description: "Long-term work, documents and knowledge", href: "/projects" },
        { id: "control", number: "05", label: "Control Center", description: "Review, trust, quality and settings", href: "/review" },
      ]}
    />
  );
}

export default Component;
