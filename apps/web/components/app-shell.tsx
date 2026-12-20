"use client";

import gsap from "gsap";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { api, getSessionToken } from "@/lib/api";
import type { AccountRole } from "@/lib/types";

import { useOptionalAuth } from "./auth/auth-provider";
import { LanguageSwitcher } from "./i18n/language-provider";
import { BellIcon, ChevronIcon, LogOutIcon, PlusIcon, SettingsIcon } from "./icons";
import { OnboardingTour, ReplayTourButton } from "./onboarding/onboarding-tour";
import { AlertCueToggle } from "./toast";
import {
  KineticAmbientShapes,
  KineticToggleButton,
  ensureKineticEase,
} from "./ui/sterling-gate-kinetic-navigation";
import { UproarBurstMark } from "./ui/uproar-marketing-hero";
import { workspaceForPath, workspacesForRole, type WorkspaceNavItem } from "./workspace-nav";

function isChildActive(pathname: string, href: string): boolean {
  if (href.includes("?")) return false;
  if (href === "/dashboard") return pathname === "/dashboard" || pathname === "/";
  if (href === "/supervisor-portal") return pathname === "/supervisor-portal";
  if (href === "/tasks") return pathname === "/tasks" || pathname.startsWith("/tasks/");
  return pathname === href || pathname.startsWith(`${href}/`);
}

function isWorkspaceActive(pathname: string, workspace: WorkspaceNavItem, role?: AccountRole | null): boolean {
  return workspaceForPath(pathname, role)?.id === workspace.id;
}

function Brand({ compact = false, homeHref = "/dashboard" }: { compact?: boolean; homeHref?: string }) {
  return (
    <Link href={homeHref} className="flex items-center gap-2.5" aria-label="DYNAMISM home">
      <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#0a0a0a] bg-white p-1.5 text-[#fb0000] shadow-[2px_2px_0_#0a0a0a]">
        <UproarBurstMark className="h-full w-full" />
        <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-[#15803d]" />
      </span>
      {!compact ? (
        <span className="flex flex-col leading-tight">
          <span
            className="text-[17px] font-black uppercase tracking-[-0.03em] text-primary"
            style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "75%" }}
          >
            DYNAMISM<sup className="ml-0.5 text-[8.5px] font-semibold">®</sup>
          </span>
          <span className="font-mono text-[9px] font-medium uppercase tracking-[0.05em] text-tertiary">
            AI Transformation
          </span>
        </span>
      ) : null}
    </Link>
  );
}

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const auth = useOptionalAuth();
  const role = auth?.user?.role ?? null;
  const navWorkspaces = workspacesForRole(role);
  const activeWorkspace = workspaceForPath(pathname, role);
  const [expanded, setExpanded] = useState<string | null>(activeWorkspace?.id ?? null);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    setExpanded(workspaceForPath(pathname, role)?.id ?? null);
  }, [pathname, role]);

  useEffect(() => {
    const root = navRef.current;
    if (!root || !expanded) return;
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    const ctx = gsap.context(() => {
      const children = root.querySelectorAll(`[data-sidebar-children="${expanded}"] a`);
      if (children.length) {
        gsap.fromTo(
          children,
          { x: -8, opacity: 0 },
          { x: 0, opacity: 1, duration: 0.28, stagger: 0.03, ease: "power3.out", overwrite: "auto" },
        );
      }
    }, navRef);
    return () => ctx.revert();
  }, [expanded]);

  return (
    <nav ref={navRef} aria-label="Main navigation" className="relative z-10 mt-4 flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 pb-4">
      {navWorkspaces.map((workspace, idx) => {
        const active = isWorkspaceActive(pathname, workspace, role);
        const open = expanded === workspace.id;
        const Icon = workspace.icon;
        return (
          <div
            key={workspace.id}
            data-kinetic-item=""
            data-shape={((idx % 5) + 1).toString()}
            className="menu-list-item"
          >
            <div className="flex items-center gap-1">
              <Link
                href={workspace.href}
                data-active={active}
                className="sidebar-link min-w-0 flex-1 !py-2.5"
                aria-current={active ? "page" : undefined}
                onClick={onNavigate}
                title={workspace.description}
              >
                <Icon size={17} />
                <span className="truncate">{workspace.label}</span>
                <span
                  className={`ml-auto font-mono text-[10px] font-semibold tabular-nums ${
                    active ? "text-[#fb0000]" : "text-tertiary"
                  }`}
                >
                  {workspace.number}
                </span>
              </Link>
              <button
                type="button"
                onClick={() => setExpanded(open ? null : workspace.id)}
                aria-label={`${open ? "Collapse" : "Expand"} ${workspace.label} navigation`}
                aria-expanded={open}
                className={`flex h-8 w-7 shrink-0 items-center justify-center rounded-lg text-tertiary transition-colors hover:bg-[#f4f4f5] hover:text-primary ${
                  open ? "bg-[#f4f4f5] text-[#0a0a0a]" : ""
                }`}
              >
                <ChevronIcon size={13} className={`transition-transform ${open ? "rotate-90" : ""}`} />
              </button>
            </div>
            {open ? (
              <div
                data-sidebar-children={workspace.id}
                className="mb-1 ml-[22px] mt-0.5 flex flex-col gap-0.5 border-l border-[#e4e4e7] pl-3"
              >
                {workspace.children.map((child) => {
                  const childActive = isChildActive(pathname, child.href);
                  return (
                    <Link
                      key={child.href}
                      href={child.href}
                      onClick={onNavigate}
                      className={`rounded-md px-2 py-1.5 text-[12.5px] transition-colors ${
                        childActive
                          ? "bg-[#fff5f5] font-semibold text-[#fb0000]"
                          : "text-secondary hover:bg-[#f4f4f5] hover:text-primary"
                      }`}
                    >
                      {child.label}
                    </Link>
                  );
                })}
              </div>
            ) : null}
          </div>
        );
      })}
    </nav>
  );
}

function SidebarFooter() {
  const auth = useOptionalAuth();
  const user = auth?.user;
  const hasToken = typeof window !== "undefined" && Boolean(getSessionToken());
  return (
    <div className="relative z-10 mx-3 mb-3 space-y-2">
      {user ? (
        <div className="rounded-xl border border-[#0a0a0a] bg-white px-3 py-2.5 shadow-[2px_2px_0_#0a0a0a]">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <span
                className={`inline-block rounded px-1.5 py-0.5 font-mono text-[9.5px] font-semibold uppercase tracking-wider ${
                  user.role === "admin" ? "bg-[#0a0a0a] text-white" : "bg-[#fb0000] text-white"
                }`}
              >
                {user.role}
              </span>
              <p className="mt-1 truncate text-[12px] font-semibold text-primary">{user.name}</p>
              <p className="truncate font-mono text-[10px] text-tertiary">
                {user.emp_id} · @{user.user_id}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void auth.logout()}
              className="flex h-8 shrink-0 items-center gap-1 rounded-lg border border-[#e4e4e7] px-2 text-[11px] font-semibold text-primary transition-colors hover:border-[#fb0000] hover:bg-[#fff5f5] hover:text-[#fb0000]"
              aria-label="Log out"
              title="Log out"
            >
              <LogOutIcon size={14} />
              <span>Log out</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-[#e4e4e7] bg-white px-3 py-2">
          <span className="font-mono text-[10px] uppercase tracking-wider text-tertiary">
            {hasToken || auth?.loading ? "Session active" : "Signed out"}
          </span>
          {auth ? (
            <button
              type="button"
              onClick={() => void auth.logout()}
              className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4e7] px-2 py-1 text-[11px] font-semibold text-primary transition-colors hover:border-[#fb0000] hover:bg-[#fff5f5] hover:text-[#fb0000]"
              aria-label="Log out"
            >
              <LogOutIcon size={13} />
              <span>Log out</span>
            </button>
          ) : (
            <Link
              href="/login"
              className="inline-flex items-center gap-1 rounded-lg border border-[#0a0a0a] px-2 py-1 text-[11px] font-semibold text-primary hover:bg-[#0a0a0a] hover:text-white"
            >
              Sign in
            </Link>
          )}
        </div>
      )}
      <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2.5">
        <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.06em] text-[#0a0a0a]">Local and private</p>
        <p className="mt-0.5 text-[10.5px] leading-snug text-secondary">
          AI inference stays on this machine through the local Model Router.
        </p>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const auth = useOptionalAuth();
  const role = auth?.user?.role ?? null;
  const isSupervisor = role === "supervisor" || role === "author";
  const isReviewer = role === "reviewer";
  const homeHref = isReviewer ? "/review" : isSupervisor ? "/supervisor-portal" : "/dashboard";
  const createHref = isSupervisor ? "/supervisor-portal/create" : "/transformations/new";
  const [mounted, setMounted] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const asideRef = useRef<HTMLElement>(null);
  const overlayRef = useRef<HTMLButtonElement>(null);
  const firstRender = useRef(true);

  useEffect(() => {
    const isDesktop = window.matchMedia("(min-width: 1024px)").matches;
    setSidebarOpen(isDesktop);
    setMounted(true);
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && !window.matchMedia("(min-width: 1024px)").matches) {
      setSidebarOpen(false);
    }
  }, [pathname]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && sidebarOpen && !window.matchMedia("(min-width: 1024px)").matches) {
        setSidebarOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [sidebarOpen]);

  // Ambient hover shapes inside the left sidebar
  useEffect(() => {
    const aside = asideRef.current;
    if (!aside) return;
    ensureKineticEase();

    const cleanups: Array<() => void> = [];
    const ctx = gsap.context(() => {
      const items = aside.querySelectorAll(".menu-list-item[data-shape]");
      const shapesContainer = aside.querySelector(".ambient-background-shapes");

      items.forEach((item) => {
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
            { scale: 1, opacity: 1, rotation: 0, duration: 0.55, stagger: 0.06, ease: "back.out(1.7)", overwrite: "auto" },
          );
        };
        const onLeave = () => {
          gsap.to(shapeEls, {
            scale: 0.8,
            opacity: 0,
            duration: 0.25,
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
    }, asideRef);

    return () => {
      cleanups.forEach((fn) => fn());
      ctx.revert();
    };
  }, []);

  // Kinetic left-side open/close animation for the existing left sidebar
  useEffect(() => {
    if (!mounted) return;
    const aside = asideRef.current;
    if (!aside) return;

    const ease = ensureKineticEase();
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const layers = aside.querySelectorAll("[data-kinetic-layer]");
    const items = aside.querySelectorAll("[data-kinetic-item]");
    const overlay = overlayRef.current;

    if (firstRender.current) {
      firstRender.current = false;
      gsap.set(aside, {
        xPercent: sidebarOpen ? 0 : -105,
        autoAlpha: sidebarOpen ? 1 : 0,
        pointerEvents: sidebarOpen ? "auto" : "none",
      });
      gsap.set(layers, { xPercent: sidebarOpen ? 0 : -101 });
      if (overlay) {
        gsap.set(overlay, {
          autoAlpha: sidebarOpen && !window.matchMedia("(min-width: 1024px)").matches ? 1 : 0,
          pointerEvents: sidebarOpen && !window.matchMedia("(min-width: 1024px)").matches ? "auto" : "none",
        });
      }
      return;
    }

    const ctx = gsap.context(() => {
      const tl = gsap.timeline({ defaults: { ease, overwrite: "auto" } });

      if (sidebarOpen) {
        tl.set(aside, { autoAlpha: 1, xPercent: 0, pointerEvents: "auto" })
          .fromTo(
            layers,
            { xPercent: -101 },
            { xPercent: 0, stagger: reduced ? 0 : 0.085, duration: reduced ? 0.01 : 0.52 },
          )
          .fromTo(
            items,
            { yPercent: reduced ? 0 : 45, rotate: reduced ? 0 : 3, opacity: 0 },
            { yPercent: 0, rotate: 0, opacity: 1, stagger: reduced ? 0 : 0.03, duration: reduced ? 0.01 : 0.42 },
            "<+=0.18",
          );
        if (overlay && !window.matchMedia("(min-width: 1024px)").matches) {
          tl.to(overlay, { autoAlpha: 1, pointerEvents: "auto", duration: reduced ? 0.01 : 0.3 }, 0);
        }
      } else {
        tl.to(aside, {
          xPercent: -105,
          duration: reduced ? 0.01 : 0.42,
          onComplete: () => {
            gsap.set(aside, { autoAlpha: 0, pointerEvents: "none" });
          },
        });
        if (overlay) {
          tl.to(overlay, { autoAlpha: 0, pointerEvents: "none", duration: reduced ? 0.01 : 0.28 }, 0);
        }
      }
    }, asideRef);

    return () => ctx.revert();
  }, [mounted, sidebarOpen]);

  const isLogin = pathname === "/login";

  if (isLogin) {
    return <div className="min-h-screen bg-[var(--bg-canvas)]">{children}</div>;
  }

  return (
    <div className="app-canvas min-h-screen">
      {/* Mobile backdrop (sits below z-50 left sidebar, above header & dashboard) */}
      <button
        ref={overlayRef}
        type="button"
        aria-label="Close navigation"
        onClick={() => setSidebarOpen(false)}
        className="fixed inset-0 z-40 bg-[#0a0a0a]/35 opacity-0 backdrop-blur-[2px] pointer-events-none lg:hidden"
      />

      {/* Single existing left sidebar with smooth left kinetic animation */}
      <aside
        ref={asideRef}
        aria-label="Workspace sidebar"
        className={`fixed inset-y-0 left-0 z-50 flex w-[256px] flex-col overflow-hidden border-r border-[#e4e4e7] bg-white shadow-popover lg:shadow-none ${
          !mounted ? "max-lg:hidden" : ""
        }`}
      >
        {/* Three left-sliding Sterling Gate kinetic wipe layers in our exact theme */}
        <div className="pointer-events-none absolute inset-0 z-0 overflow-hidden" aria-hidden="true">
          <div data-kinetic-layer="" className="absolute inset-0 bg-[#fb0000]" />
          <div data-kinetic-layer="" className="absolute inset-0 bg-[#0a0a0a]" />
          <div data-kinetic-layer="" className="absolute inset-0 bg-white" />
          <KineticAmbientShapes />
        </div>

        <div className="relative z-10 px-4 pb-2 pt-4">
          <div className="flex items-center justify-between gap-2">
            <Brand homeHref={homeHref} />
            <KineticToggleButton open={sidebarOpen} onClick={() => setSidebarOpen(false)} />
          </div>
          <Link
            href={createHref}
            className="btn-primary mt-4 w-full !py-2.5"
            onClick={() => {
              if (!window.matchMedia("(min-width: 1024px)").matches) setSidebarOpen(false);
            }}
          >
            <PlusIcon size={16} />
            New transformation
          </Link>
        </div>

        <SidebarNav
          onNavigate={() => {
            if (!window.matchMedia("(min-width: 1024px)").matches) setSidebarOpen(false);
          }}
        />
        <SidebarFooter />
      </aside>

      <div
        className={`flex min-h-screen flex-col transition-[padding] duration-500 ease-[cubic-bezier(0.65,0.01,0.05,0.99)] ${
          sidebarOpen ? "lg:pl-[256px]" : "lg:pl-0"
        }`}
      >
        <header className="sticky top-0 z-30 border-b border-subtle bg-white/95 backdrop-blur">
          <div className="flex min-h-[60px] flex-wrap items-center gap-2 px-3 py-2 sm:gap-3 sm:px-6">
            {!sidebarOpen ? (
              <KineticToggleButton open={sidebarOpen} onClick={() => setSidebarOpen(true)} />
            ) : null}
            <div className="ml-auto flex flex-wrap items-center justify-end gap-1.5 sm:gap-2">
              <LanguageSwitcher compact />
              <AlertCueToggle />
              <ReplayTourButton compact />
              <Notifications isSupervisor={isSupervisor} isReviewer={isReviewer} />
              {!isSupervisor && !isReviewer ? (
                <Link
                  href="/settings"
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#d4d4d8] bg-white text-secondary transition-colors hover:border-[#0a0a0a] hover:bg-[#fafafa] hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#fb0000]"
                  aria-label="Settings"
                  title="Settings"
                >
                  <SettingsIcon size={17} />
                </Link>
              ) : null}
              {auth?.user ? (
                <div className="flex items-center gap-1.5 sm:gap-2">
                  <span className="hidden items-center gap-1.5 rounded-full border border-[#e4e4e7] bg-[#fafafa] px-2.5 py-1 font-mono text-[10.5px] font-semibold text-[#0a0a0a] sm:inline-flex">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        auth.user.role === "admin" ? "bg-[#0a0a0a]" : "bg-[#fb0000]"
                      }`}
                    />
                    {auth.user.role.toUpperCase()} · @{auth.user.user_id}
                  </span>
                  <button
                    type="button"
                    onClick={() => void auth.logout()}
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#0a0a0a] bg-white px-2.5 text-xs font-semibold text-[#0a0a0a] transition-colors hover:border-[#fb0000] hover:bg-[#fb0000] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#fb0000] sm:px-3.5"
                    aria-label="Sign out"
                    title="Log out"
                  >
                    <LogOutIcon size={14} />
                    <span className="hidden sm:inline">Log out</span>
                  </button>
                </div>
              ) : auth ? (
                <Link
                  href="/login"
                  className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#0a0a0a] bg-white px-3 text-xs font-semibold text-[#0a0a0a] transition-colors hover:bg-[#0a0a0a] hover:text-white"
                >
                  Sign in
                </Link>
              ) : null}
            </div>
          </div>
        </header>
        <main className="app-main min-w-0 flex-1 px-3 pb-24 pt-5 sm:px-6 lg:pb-28">{children}</main>
        <OnboardingTour />
      </div>
    </div>
  );
}

function Notifications({ isSupervisor = false, isReviewer = false }: { isSupervisor?: boolean; isReviewer?: boolean }) {
  const [pending, setPending] = useState(0);
  const [issues, setIssues] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        if (isSupervisor) {
          const [health, supReviews] = await Promise.all([
            api.health(),
            api.listSupervisorReviews({ status: "PENDING", limit: 50 }).catch(() => null),
          ]);
          if (!active) return;
          setIssues(Object.values(health.components).filter((component) => component.status !== "ok").length);
          setPending(supReviews ? supReviews.count : 0);
        } else if (isReviewer) {
          const [health, queue] = await Promise.all([
            api.health(),
            api.reviewQueue({ status: "AWAITING_HUMAN_REVIEW", limit: 50 }).catch(() => null),
          ]);
          if (!active) return;
          setIssues(Object.values(health.components).filter((component) => component.status !== "ok").length);
          setPending(queue ? queue.count : 0);
        } else {
          const [health, queue, supReviews] = await Promise.all([
            api.health(),
            api.reviewQueue({ status: "AWAITING_HUMAN_REVIEW", limit: 50 }).catch(() => null),
            api.listSupervisorReviews({ status: "PENDING", limit: 50 }).catch(() => null),
          ]);
          if (!active) return;
          setIssues(Object.values(health.components).filter((component) => component.status !== "ok").length);
          setPending((queue ? queue.count : 0) + (supReviews ? supReviews.count : 0));
        }
      } catch {
        if (active) setIssues(1);
      }
    };
    void load();
    const timer = window.setInterval(load, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isSupervisor, isReviewer]);

  const badge = pending > 0 ? pending : issues;
  const label =
    pending > 0
      ? `${pending} item${pending === 1 ? "" : "s"} awaiting review`
      : issues > 0
        ? `${issues} runtime issue${issues === 1 ? "" : "s"}`
        : "Nothing requires attention";
  const targetHref = isSupervisor
    ? "/supervisor-portal"
    : isReviewer
      ? "/review"
      : pending > 0
        ? "/supervisor"
        : "/settings/system";
  return (
    <Link
      href={targetHref}
      className="relative flex h-9 w-9 items-center justify-center rounded-full border border-[#d4d4d8] bg-white text-secondary transition-colors hover:border-[#0a0a0a] hover:bg-[#fafafa] hover:text-primary"
      aria-label={`Notifications: ${label}`}
      title={label}
    >
      <BellIcon size={17} />
      {badge > 0 ? (
        <span className="absolute -right-0.5 -top-0.5 flex h-[16px] min-w-[16px] items-center justify-center rounded-full bg-[#fb0000] px-1 text-[9px] font-bold text-white ring-2 ring-white">
          {badge}
        </span>
      ) : null}
    </Link>
  );
}
