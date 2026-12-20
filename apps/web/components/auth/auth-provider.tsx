"use client";

import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, setSessionToken } from "@/lib/api";
import type { AuthUser } from "@/lib/types";

const ADMIN_ONLY_PREFIXES = [
  "/supervisor",
  "/review",
  "/approvals",
  "/evaluations",
  "/security",
  "/audit",
  "/analytics",
  "/settings",
];

const REVIEWER_BLOCKED_PREFIXES = [
  "/supervisor",
  "/settings",
  "/security/policies",
  "/audit",
  "/analytics",
];

function isAdminOnlyPath(pathname: string): boolean {
  if (pathname === "/supervisor-portal" || pathname.startsWith("/supervisor-portal/")) {
    return false;
  }
  return ADMIN_ONLY_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

function isReviewerBlockedPath(pathname: string): boolean {
  if (pathname === "/supervisor-portal" || pathname.startsWith("/supervisor-portal/")) {
    return true;
  }
  return REVIEWER_BLOCKED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

function isAuthorRole(role?: string | null): boolean {
  return role === "supervisor" || role === "author";
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  refresh: () => Promise<AuthUser | null>;
  setUser: (user: AuthUser | null) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const res = await api.authMe();
      setUser(res.user);
      if (!res.authenticated) setSessionToken(null);
      return res.user;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    setSessionToken(null);
    setUser(null);
    router.replace("/login");
    await api.authLogout().catch(() => {
      setSessionToken(null);
    });
  }, [router]);

  // Route protection for unauthenticated visitors and Supervisor vs Admin RBAC isolation
  useEffect(() => {
    if (loading) return;
    if (pathname === "/login" || pathname === "/about" || pathname === "/help") {
      return;
    }
    if (!user) {
      router.replace("/login");
      return;
    }
    if (isAuthorRole(user.role)) {
      if (isAdminOnlyPath(pathname) || pathname === "/" || pathname === "/dashboard") {
        router.replace("/supervisor-portal");
        return;
      }
      if (pathname === "/transformations/new") {
        router.replace("/supervisor-portal/create");
        return;
      }
      if (pathname.startsWith("/transformations/")) {
        const parts = pathname.split("/").filter(Boolean);
        if (parts[1]) {
          router.replace(`/supervisor-portal/transformations/${parts[1]}`);
          return;
        }
      }
    } else if (user.role === "reviewer") {
      if (pathname === "/" || pathname === "/dashboard" || isReviewerBlockedPath(pathname)) {
        router.replace("/review");
        return;
      }
    } else if (user.role === "admin") {
      if (pathname === "/") {
        router.replace("/dashboard");
      }
    }
  }, [loading, pathname, router, user]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, loading, refresh, setUser, logout }),
    [user, loading, refresh, logout],
  );

  // Prevent flicker/leak of protected admin routes while redirecting unauthenticated, author/supervisor, or reviewer visitors
  const isProtected = pathname !== "/login" && pathname !== "/about" && pathname !== "/help";
  const blockedForSupervisor =
    isAuthorRole(user?.role) &&
    (isAdminOnlyPath(pathname) || pathname === "/dashboard" || pathname === "/transformations/new");
  const blockedForReviewer =
    user?.role === "reviewer" && (pathname === "/dashboard" || isReviewerBlockedPath(pathname));

  if (isProtected && !loading && (!user || blockedForSupervisor || blockedForReviewer)) {
    return (
      <AuthContext.Provider value={value}>
        <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] px-4">
          <p className="font-mono text-xs uppercase tracking-[0.14em] text-secondary">
            Redirecting to authorized portal…
          </p>
        </div>
      </AuthContext.Provider>
    );
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext);
}
